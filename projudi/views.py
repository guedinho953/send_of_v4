from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse, HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.views import View
from django.views.generic import ListView, TemplateView
from django.contrib import messages

from .models import ProjudiSession
from .services import ProjudiService

# Cache curto da fila do Projudi. O botão "Atualizar" usa ?refresh=1.
MOVS_CACHE_TTL = 300
MOVS_CACHE_EMPTY_TTL = 30
# O Projudi lista 28 processos por página. Mantemos o mesmo tamanho na
# visualização local para não renderizar centenas de formulários de uma vez.
PROJUDI_PAGE_SIZE = 28


class SyncSessionView(LoginRequiredMixin, View):
    """
    Captura os cookies do Firefox (ou do JSON já capturado) e sincroniza
    a sessão do Projudi no banco do Django.

    Aceita GET (link antigo) e POST (botão com CSRF).
    """
    def get(self, request):
        return self._sincronizar(request)

    def post(self, request):
        return self._sincronizar(request)

    def _sincronizar(self, request):
        service = ProjudiService(request.user)
        try:
            # Lê o cookies.json, tenta o PowerShell/Firefox e valida a
            # sessão no Projudi. O método já atualiza o ProjudiSession.
            resultado = service._get_session_from_cookies()

            if not resultado:
                messages.error(
                    request,
                    "Nao foi possivel capturar a sessao. Abra o Firefox, "
                    "faca login no Projudi e clique em Sincronizar novamente."
                )
                return HttpResponseRedirect(reverse('projudi:sync_session'))

            sessao, cookies = resultado
            ProjudiSession.objects.update_or_create(
                user=request.user,
                defaults={
                    'cookies': cookies,
                    'status': 'active',
                    'tenant': getattr(request.user, 'tenant', None),
                }
            )

            messages.success(
                request,
                "Sessao do Projudi sincronizada com sucesso! "
                f"{len(cookies)} cookies capturados."
            )

        except Exception as e:
            messages.error(request, f"Erro ao sincronizar: {str(e)}")

        return HttpResponseRedirect(reverse('projudi:sync_session'))


class SessionStatusView(LoginRequiredMixin, View):
    def get(self, request):
        try:
            session = ProjudiSession.objects.filter(
                user=request.user, 
                status='active'
            ).first()
            
            if session:
                # Testa se ainda funciona
                service = ProjudiService(request.user)
                is_active = service.check_session()
                
                if not is_active:
                    session.status = 'expired'
                    session.save()
                
                return JsonResponse({
                    'status': 'active' if is_active else 'expired',
                    'message': 'Sessao ativa' if is_active else 'Sessao expirada - sincronize novamente',
                    'last_activity': session.last_activity.isoformat(),
                })
            
            return JsonResponse({
                'status': 'inactive',
                'message': 'Nenhuma sessao encontrada. Faca login no Firefox e sincronize.',
            })
            
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


class MovimentacoesListView(LoginRequiredMixin, ListView):
    template_name = 'projudi/movimentacoes_list.html'
    context_object_name = 'movimentacoes'

    def get_paginate_by(self, queryset):
        # Numa página normal do Projudi, mostra exatamente a quantidade que
        # veio (28 ou menos). No modo "todas", pagina de 28 em 28.
        total = len(queryset)
        if self.request.GET.get('todas') == '1':
            return PROJUDI_PAGE_SIZE
        return min(PROJUDI_PAGE_SIZE, max(1, total))

    def get_queryset(self):
        import time

        from django.core.cache import cache

        todas = self.request.GET.get('todas') == '1'
        pagina = (self.request.GET.get('pagina') or 'ultima').strip()
        # A versão invalida de uma vez todas as páginas após uma
        # sincronização, sem precisar caçar chaves com prefixo.
        versao = cache.get(
            f'projudi:movs:ver:{self.request.user.pk}', 0)
        chave = (
            f'projudi:movs:{self.request.user.pk}:{versao}:'
            f'{int(todas)}:{pagina}')
        if self.request.GET.get('refresh') == '1':
            cache.delete(chave)
        dados = cache.get(chave)
        cache_hit = dados is not None
        inicio = time.perf_counter()
        if dados is None:
            service = ProjudiService(self.request.user)
            try:
                movs = service.list_movimentacoes(
                    todas_paginas=todas, pagina=pagina)
            except Exception as e:
                messages.error(
                    self.request, f"Erro ao buscar movimentacoes: {e}")
                self._cache_info = {
                    'hit': False,
                    'tempo': time.perf_counter() - inicio,
                    'ttl': 0,
                    'erro': True,
                }
                return []
            erro_listagem = getattr(service, 'erro_listagem', '')
            self._erro_listagem = erro_listagem
            if erro_listagem:
                messages.warning(self.request, erro_listagem)
            dados = {
                'movs': movs,
                'pagina_atual': getattr(service, 'pagina_atual', 1),
                'ultima_pagina': getattr(service, 'ultima_pagina', 1),
                'carregado_em': time.time(),
            }
            # Cache curto: acelera recarregamentos sem deixar a fila
            # muito desatualizada. Fila vazia também fica em cache por
            # pouco tempo para não repetir a consulta a cada F5.
            # Erro de sessão/bloqueio NÃO entra no cache: o usuário
            # precisa poder tentar de novo imediatamente.
            ttl = MOVS_CACHE_TTL if movs else MOVS_CACHE_EMPTY_TTL
            if not erro_listagem:
                cache.set(chave, dados, ttl)
            dados['ttl'] = ttl
        self._cache_info = {
            'hit': cache_hit,
            'tempo': time.perf_counter() - inicio,
            'ttl': dados.get('ttl') or (MOVS_CACHE_TTL if dados.get('movs')
                                          else MOVS_CACHE_EMPTY_TTL),
            'erro': False,
        }
        self._pagina_info = dados
        return dados['movs']
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from .assinantes_certidao import ASSINANTE_PADRAO, ASSINANTES, CARGOS
        from .peticoes_inominado import TIPOS_CERTIDAO
        from processes.rag_movimentacao import rags_movimentacao_simples

        tipos_movimentacao = {
            'cumprimento_sentenca',
            'pagamento_impugnacao_penhora',
            'decurso_pagamento',
            'decurso_manifestacao_adjudicacao',
            'decurso_cumprimento_liminar',
            'impugnacao_embargos_execucao',
            'transito_julgado',
        }
        context['tipos_certidao'] = [
            tipo for tipo in TIPOS_CERTIDAO
            if tipo['valor'] in tipos_movimentacao
        ]
        context['assinantes'] = [
            {'chave': chave, 'nome': dados[0], 'cargo': dados[1]}
            for chave, dados in ASSINANTES.items()
        ]
        context['assinante_padrao'] = ASSINANTE_PADRAO
        context['cargos'] = CARGOS
        context['rags_movimentacao'] = rags_movimentacao_simples(
            incluir_intimacao=True)[:50]
        from processes.models import RAGExample
        context['rags_certidao'] = list(
            RAGExample.objects.filter(active=True)
            .exclude(tipo_certidao='')
            .select_related('process')
            .order_by('-created_at')[:100]
        )
        context['session_active'] = ProjudiSession.objects.filter(
            user=self.request.user, 
            status='active'
        ).exists()
        context['todas_paginas'] = self.request.GET.get('todas') == '1'
        info = getattr(self, '_pagina_info', {}) or {}
        context['pagina_atual'] = info.get('pagina_atual', 1)
        context['ultima_pagina'] = info.get('ultima_pagina', 1)

        cache_info = getattr(self, '_cache_info', {}) or {}
        context['movs_cache'] = bool(cache_info.get('hit'))
        context['movs_cache_ttl'] = cache_info.get('ttl') or 0
        context['movs_cache_erro'] = bool(cache_info.get('erro'))
        try:
            context['movs_tempo'] = f"{cache_info.get('tempo', 0):.1f}"
        except (TypeError, ValueError):
            context['movs_tempo'] = '0.0'
        carregado_em = info.get('carregado_em')
        if carregado_em:
            from datetime import datetime as _datetime

            try:
                context['movs_carregado_em'] = _datetime.fromtimestamp(
                    carregado_em).strftime('%d/%m/%Y %H:%M')
            except (TypeError, ValueError, OSError):
                context['movs_carregado_em'] = ''
        else:
            context['movs_carregado_em'] = ''

        # Mostra imediatamente as sugestões que já estão em cache (de uma
        # análise anterior), sem consultar o Projudi de novo.
        from projudi.certidao_sugestao import sugestao_em_cache

        movs_com_cache = []
        for mov in context.get('movimentacoes', []):
            item = dict(mov)
            item['sugestao_cache'] = sugestao_em_cache(
                self.request.user,
                item.get('processo'),
                item.get('link_documento', ''),
            )
            movs_com_cache.append(item)
        context['movimentacoes'] = movs_com_cache
        return context


class OficiosListView(LoginRequiredMixin, ListView):
    template_name = 'projudi/oficios_list.html'
    context_object_name = 'oficios'

    def get_queryset(self):
        service = ProjudiService(self.request.user)
        try:
            return service.list_oficios()
        except Exception as e:
            messages.error(self.request, f"Erro ao buscar oficios: {e}")
            return []


class SyncSessionTemplateView(LoginRequiredMixin, TemplateView):
    template_name = 'projudi/sync_session.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['session'] = ProjudiSession.objects.filter(
            user=self.request.user
        ).first()
        return context

class MandadoExpedirView(LoginRequiredMixin, View):
    """GET /projudi/mandados/expedir/ - Abre listagem de mandados no Projudi"""
    def get(self, request):
        from projudi.services import ProjudiService
        service = ProjudiService(request.user)
        try:
            # Usa a sessão para acessar a listagem de mandados
            result = service._get_session_from_cookies()
            if result is None:
                from django.contrib import messages
                messages.error(request, "Sessao do Projudi nao disponivel. Sincronize primeiro.")
                return HttpResponseRedirect(reverse('projudi:sync_session'))
            session, cookies = result
            from bs4 import BeautifulSoup
            url = 'https://projudi.tjba.jus.br/projudi/listagens/CumprimentoCartorio?tipo=mandado&acao=expedir'
            resp = session.get(url, timeout=15)
            if resp.status_code == 200 and 'login' not in resp.url.lower():
                soup = BeautifulSoup(resp.text, 'html.parser')
                texto = soup.get_text(" ", strip=True)[:500]
                from django.contrib import messages
                messages.success(request, f"Mandados carregados ({len(resp.text)} bytes). Implementacao em andamento.")
            else:
                from django.contrib import messages
                messages.error(request, "Nao foi possivel acessar a listagem de mandados. Sessao expirou?")
        except Exception as e:
            from django.contrib import messages
            messages.error(request, f"Erro: {str(e)[:100]}")
        finally:
            try:
                service.fechar()
            except Exception:
                pass
        return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))
