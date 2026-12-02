from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse, HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.views import View
from django.views.generic import ListView, TemplateView
from django.contrib import messages

from .models import ProjudiSession
from .services import ProjudiService

MOVS_CACHE_TTL = 300
MOVS_CACHE_EMPTY_TTL = 30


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

    def get_queryset(self):
        import time
        from django.core.cache import cache

        busca = (self.request.GET.get('q') or '').strip()
        chave = f'projudi:movs_list:{self.request.user.pk}:{busca.lower()}'
        if self.request.GET.get('refresh') == '1':
            cache.delete(chave)
        inicio = time.perf_counter()
        dados = cache.get(chave)
        cache_hit = dados is not None
        if dados is None:
            service = ProjudiService(self.request.user)
            try:
                movimentacoes = service.list_movimentacoes()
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
            if busca:
                alvo = busca.lower()
                movimentacoes = [
                    m for m in movimentacoes
                    if alvo in str(m.get('processo', '')).lower()
                    or alvo in str(m.get('tipo', '')).lower()
                ]
            ttl = MOVS_CACHE_TTL if movimentacoes else MOVS_CACHE_EMPTY_TTL
            dados = {
                'movs': movimentacoes,
                'carregado_em': time.time(),
                'ttl': ttl,
            }
            cache.set(chave, dados, ttl)
        self._cache_info = {
            'hit': cache_hit,
            'tempo': time.perf_counter() - inicio,
            'ttl': dados.get('ttl') or MOVS_CACHE_TTL,
            'erro': False,
        }
        self._movs_carregado_em = dados.get('carregado_em')
        return dados['movs']
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from .assinantes import ASSINANTE_PADRAO, ASSINANTES
        from .peticao_service import MEIO_LABEL, TIPOS_MOVIMENTACAO

        context['session_active'] = ProjudiSession.objects.filter(
            user=self.request.user, 
            status='active'
        ).exists()
        context['tipos'] = TIPOS_MOVIMENTACAO
        context['meios'] = MEIO_LABEL
        context['assinante_padrao'] = ASSINANTE_PADRAO
        context['assinantes'] = [
            {'chave': chave, 'nome': dados[0], 'cargo': dados[1]}
            for chave, dados in ASSINANTES.items()
        ]
        from processes.models import RAGExample
        from processes.rag_movimentacao import rag_movimentacao_simples
        context['rags_movimentacao'] = [
            rag for rag in (
                RAGExample.objects.filter(active=True)
                .select_related('process')
                .order_by('-created_at')[:300]
            )
            if rag_movimentacao_simples(rag, incluir_intimacao=True)
        ][:100]
        context['rags_certidao'] = list(
            RAGExample.objects.filter(
                active=True,
            ).exclude(tipo_certidao='').select_related('process')
            .order_by('-created_at')[:100]
        )

        # Mostra imediatamente sugestões já analisadas, sem nova consulta.
        from .certidao_sugestao import sugestao_em_cache
        movs = []
        for mov in context.get('movimentacoes', []):
            item = dict(mov)
            item['sugestao_cache'] = sugestao_em_cache(
                self.request.user,
                item.get('processo', ''),
                item.get('link_documento', ''),
            )
            movs.append(item)
        ordem = (self.request.GET.get('ordem') or 'rag-desc').strip().lower()
        if ordem == 'rag-desc':
            def _chave_rag(item):
                sugestao = item.get('sugestao_cache') or {}
                try:
                    similaridade = int(
                        sugestao.get('similaridade_pct') or 0)
                except (TypeError, ValueError):
                    similaridade = 0
                return (
                    1 if sugestao.get('rag_id') else 0,
                    similaridade,
                    1 if sugestao.get('bloqueado') else 0,
                )
            movs.sort(key=_chave_rag, reverse=True)
        elif ordem == 'processo-asc':
            movs.sort(key=lambda item: str(item.get('processo') or '').lower())
        elif ordem == 'tipo-asc':
            movs.sort(key=lambda item: str(item.get('tipo') or '').lower())
        if movs:
            context['movimentacoes'] = movs
        context['ordem_atual'] = ordem

        cache_info = getattr(self, '_cache_info', {}) or {}
        context['movs_cache'] = bool(cache_info.get('hit'))
        context['movs_cache_ttl'] = cache_info.get('ttl') or 0
        context['movs_cache_erro'] = bool(cache_info.get('erro'))
        try:
            context['movs_tempo'] = f"{cache_info.get('tempo', 0):.1f}"
        except (TypeError, ValueError):
            context['movs_tempo'] = '0.0'
        carregado_em = getattr(self, '_movs_carregado_em', None)
        if carregado_em:
            from datetime import datetime as _datetime
            try:
                context['movs_carregado_em'] = _datetime.fromtimestamp(
                    carregado_em
                ).strftime('%d/%m/%Y %H:%M')
            except (TypeError, ValueError, OSError):
                context['movs_carregado_em'] = ''
        else:
            context['movs_carregado_em'] = ''
        context['view_tabela'] = (
            (self.request.GET.get('view') or '').strip().lower() == 'tabela'
        )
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
