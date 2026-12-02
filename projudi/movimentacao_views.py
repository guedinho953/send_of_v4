"""Views de Movimentações — Dashboard, listagem, sincronização e execução.

Segue o mesmo padrão de mandado_views.py e oficio_views.py.
"""

from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views import View
from django.views.generic import ListView, DetailView, TemplateView
from django.contrib import messages
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt

from .models import MovimentacaoRecord, MovimentacaoLog, ProjudiSession
from .movimentacao_service import MovimentacaoService
from .services import ProjudiService


class MovimentacaoDashboardView(LoginRequiredMixin, TemplateView):
    template_name = 'projudi/movimentacao_dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        # Certidões ficam exclusivamente no módulo de Certidões.
        qs = MovimentacaoRecord.objects.filter(user=user).exclude(
            categoria='certidao'
        )

        from django.db.models import Count, Q

        # Uma consulta para os contadores do topo, em vez de um count()
        # por status. A lista continua sendo paginada/limitada abaixo.
        stats = qs.aggregate(
            total=Count('id'),
            pendentes=Count('id', filter=Q(status='pendente')),
            processando=Count('id', filter=Q(status='processando')),
            cumpridos=Count('id', filter=Q(status='cumprido')),
            falhas=Count('id', filter=Q(status='falha')),
            dispensados=Count('id', filter=Q(status='dispensado')),
        )
        context.update(stats)

        context['categorias'] = {}
        rotulos = dict(MovimentacaoRecord.CATEGORIA_CHOICES)
        categorias = (
            qs.values('categoria')
            .annotate(count=Count('id'))
            .order_by('categoria')
        )
        for item in categorias:
            cat = item['categoria']
            if item['count']:
                context['categorias'][cat] = {
                    'label': rotulos.get(cat, cat),
                    'count': item['count'],
                }

        filtro_status = self.request.GET.get('status', '')
        if filtro_status and filtro_status in dict(MovimentacaoRecord.STATUS_CHOICES):
            qs = qs.filter(status=filtro_status)

        filtro_cat = self.request.GET.get('categoria', '')
        if filtro_cat and filtro_cat in dict(MovimentacaoRecord.CATEGORIA_CHOICES):
            qs = qs.filter(categoria=filtro_cat)

        from datetime import date
        filtro_data = self.request.GET.get('data', '')
        if filtro_data == 'hoje':
            qs = qs.filter(data_movimentacao=date.today())

        context['movimentacoes'] = qs.order_by('-created_at')[:50]
        context['data_atual'] = filtro_data
        context['pendentes_hoje'] = qs.filter(
            status__in=['pendente', 'falha'],
            data_movimentacao=date.today(),
        ).count()
        context['session_active'] = self._session_ativa(user)
        return context

    def _session_ativa(self, user):
        # Verificação rápida no banco. Não abre Selenium/Firefox a cada
        # carregamento de página; a sessão real é validada na execução.
        try:
            return ProjudiSession.objects.filter(
                user=user, status='active').exists()
        except Exception:
            return False


class MovimentacaoFilaView(LoginRequiredMixin, TemplateView):
    """Fila de movimentações pendentes, análoga à Fila de Petições."""

    template_name = 'projudi/movimentacao_fila.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from datetime import date

        user = self.request.user
        # Fila operacional: inclui todos os pendentes, inclusive certidões.
        # A separação por origem continua nos dashboards de Certidões e
        # Movimentações.
        qs = MovimentacaoRecord.objects.filter(
            user=user,
            status__in=['pendente', 'falha'],
        ).select_related('rag_example')

        filtro_hoje = self.request.GET.get('data') == 'hoje'
        if filtro_hoje:
            qs = qs.filter(data_movimentacao=date.today())

        context.update({
            'movimentacoes': qs.order_by(
                'data_movimentacao', 'created_at'
            ),
            'filtro_hoje': filtro_hoje,
            'total_pendentes': qs.count(),
            'total_hoje': (
                MovimentacaoRecord.objects
                .filter(
                    user=user,
                    status__in=['pendente', 'falha'],
                    data_movimentacao=date.today(),
                )
                .count()
            ),
            'session_active': self._session_ativa(user),
        })
        return context

    def _session_ativa(self, user):
        # Verificação rápida no banco; não abre Selenium/Firefox.
        try:
            return ProjudiSession.objects.filter(
                user=user, status='active').exists()
        except Exception:
            return False


class MovimentacaoListView(LoginRequiredMixin, ListView):
    template_name = 'projudi/movimentacao_list.html'
    context_object_name = 'movimentacoes'
    paginate_by = 28

    def get_queryset(self):
        qs = MovimentacaoRecord.objects.filter(
            user=self.request.user
        ).exclude(categoria='certidao').select_related('rag_example')
        status = self.request.GET.get('status', '')
        cat = self.request.GET.get('categoria', '')
        if status and status in dict(MovimentacaoRecord.STATUS_CHOICES):
            qs = qs.filter(status=status)
        if cat and cat in dict(MovimentacaoRecord.CATEGORIA_CHOICES):
            qs = qs.filter(categoria=cat)
        if self.request.GET.get('data') == 'hoje':
            from datetime import date
            qs = qs.filter(data_movimentacao=date.today())
        return qs.order_by('-created_at')


class MovimentacaoDetailView(LoginRequiredMixin, DetailView):
    template_name = 'projudi/movimentacao_detail.html'
    model = MovimentacaoRecord
    context_object_name = 'movimentacao'
    pk_url_kwarg = 'pk'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        service = MovimentacaoService(self.request.user)
        context['logs'] = service.logs_humanizados(self.object)
        return context


@method_decorator(csrf_exempt, name='dispatch')
class MovimentacaoSyncView(LoginRequiredMixin, View):
    """POST — Busca movimentações no Projudi, RAG match, importa."""

    def post(self, request):
        from projudi_client import ProjudiClient
        from bs4 import BeautifulSoup
        from .movimentacao_utils import (
            filtrar_hoje, ordenar_por_data_recente, parse_data_mov,
        )

        service = MovimentacaoService(request.user)
        from django.core.cache import cache
        chave_versao = f'projudi:movs:ver:{request.user.pk}'
        cache.set(
            chave_versao, int(cache.get(chave_versao, 0) or 0) + 1, None)
        somente_hoje = request.POST.get('hoje') == '1'
        try:
            result = service.projudi_service._get_session_from_cookies()
            if not result:
                messages.error(request, 'Sessão do Projudi não disponível.')
                return HttpResponseRedirect(reverse('projudi:movimentacao_dashboard'))

            session, cookies_dict = result
            client = ProjudiClient()
            client.session = session
            client.cookies = cookies_dict

            # Sincroniza só as 3 últimas páginas para não sobrecarregar o
            # Projudi. A listagem tem o botão "Carregar todas" quando o
            # usuário realmente precisa ver todo o histórico.
            import random
            import time
            pages = client.obter_paginas_finais_movimentacoes(quantidade=3)
            movs = []
            for p in pages:
                data = {'pagina': str(p), 'loginJuiz': ''}
                rp = session.post(client.URL_MOVIMENTACOES, data=data, timeout=15)
                if len(rp.text) > 1000:
                    sp = BeautifulSoup(rp.text, 'html.parser')
                    movs.extend(client.extrair_links_movimentacoes(sp))
                time.sleep(random.uniform(0.8, 2.0))

            # Evita duplicatas quando a paginação repete linhas.
            vistos = set()
            unicos = []
            for mov in movs:
                chave = (
                    mov.get('processo'),
                    mov.get('tipo'),
                    mov.get('data'),
                    mov.get('link_documento'),
                    mov.get('movimentar'),
                )
                if chave in vistos:
                    continue
                vistos.add(chave)
                unicos.append(mov)
            movs = ordenar_por_data_recente(unicos)

            if somente_hoje:
                movs = filtrar_hoje(movs)

            if not movs:
                messages.info(request, 'Nenhuma movimentação encontrada.')
                return HttpResponseRedirect(reverse('projudi:movimentacao_dashboard'))

            # Processa cada mov com CommandAnalyzer
            from projudi_command_analyzer_new import CommandAnalyzer
            from processes.models import Process

            importados = 0
            for mov in movs:
                # Evita rajada de downloads de PDF e bloqueio do Projudi.
                time.sleep(random.uniform(1.2, 3.0))
                proc_num = mov.get('processo', '')
                doc_url = mov.get('link_documento', '')
                if not proc_num or not doc_url:
                    continue

                try:
                    r_doc = session.get(doc_url, timeout=30)
                    if r_doc.status_code != 200:
                        continue
                    texto = BeautifulSoup(r_doc.text, 'html.parser').get_text(' ', strip=True)
                    if len(texto) < 50:
                        continue

                    # Analisa comando
                    analyzer = CommandAnalyzer()
                    item = {'processo': proc_num, 'tipo': mov.get('tipo', '')}
                    comandos = analyzer.processar_texto(texto, item=item)

                    # Verifica se algum comando é movimentação
                    for cmd in comandos:
                        tipo_cmd = self._classificar_tipo_cumprimento(cmd)
                        if tipo_cmd != 'movimentacao':
                            continue

                        # Cria MovimentacaoRecord
                        record = service.importar(
                            processo_numero=proc_num,
                            act_verb=cmd['ato'],
                            observacao=cmd['trecho'][:500],
                            categoria=self._mapear_categoria(cmd['ato']),
                            data_movimentacao=parse_data_mov(mov.get('data')),
                            processo_cnj=proc_num,
                            url_processo=mov.get('link_processo', ''),
                        )
                        importados += 1

                except Exception:
                    continue

            sufixo_hoje = ' de hoje' if somente_hoje else ''
            msg = (
                f'Sincronizado{sufixo_hoje}! '
                f'{importados} movimentação(ões) identificada(s).'
            )
            if importados == 0:
                msg += ' Nenhuma movimentação interna pendente.'
            messages.success(request, msg)

        except Exception as e:
            messages.error(request, f'Erro: {str(e)[:200]}')

        return HttpResponseRedirect(reverse('projudi:movimentacao_dashboard'))

    def _classificar_tipo_cumprimento(self, cmd: dict) -> str:
        """Classifica o tipo de cumprimento baseado no ato + destinatário."""
        ato = (cmd.get('ato') or '').lower().strip()
        tem_dest = bool(cmd.get('destinatario')) and cmd['destinatario'] != 'partes'

        if ato in ('publique-se', 'registre-se', 'anote-se'):
            return 'movimentacao'
        if ato in ('arquive-se', 'certifique-se'):
            return 'movimentacao' if not tem_dest else 'intimacao'
        return 'outro'

    def _mapear_categoria(self, act_verb: str) -> str:
        mapping = {
            'certifique-se': 'certidao',
            'arquive-se': 'arquivamento',
            'publique-se': 'publicacao',
            'registre-se': 'registro',
            'anote-se': 'registro',
        }
        return mapping.get(act_verb.lower().strip(), 'outro')


class MovimentacaoExecutarView(LoginRequiredMixin, View):
    """POST — Executa a movimentação no Projudi."""

    FLUXOS_OBSERVACAO = {
        'observacao',
        'intimar',
        'conclusao',
        'intimar_conclusao',
    }

    def post(self, request, pk):
        record = get_object_or_404(MovimentacaoRecord, pk=pk, user=request.user)
        service = MovimentacaoService(request.user)
        try:
            if record.permite_fluxo_observacao:
                sucesso = self._executar_fluxo_observacao(
                    request, record, service)
            else:
                sucesso = service.executar(record)
            if sucesso:
                messages.success(
                    request,
                    f'✅ Movimentação "{record.act_verb}" cumprida!')
            else:
                messages.error(
                    request,
                    f'❌ Falha ao executar movimentação "{record.act_verb}".')
        except Exception as e:
            messages.error(request, f'Erro: {str(e)[:200]}')
        return HttpResponseRedirect(
            reverse('projudi:movimentacao_detail', kwargs={'pk': pk}))

    def _executar_fluxo_observacao(self, request, record, service):
        """Executa a 11383 de previsão com o fluxo escolhido.

        Fluxos:
          - observacao: somente a observação;
          - intimar: observação + intimação das partes eletrônicas;
          - conclusao: observação + conclusão (18/Martinho);
          - intimar_conclusao: observação + intimação + conclusão.
        """
        fluxo = (request.POST.get('fluxo') or '').strip()
        if fluxo not in self.FLUXOS_OBSERVACAO:
            messages.error(
                request,
                'Escolha o fluxo da movimentação: somente observação, '
                'observação + intimação, observação + conclusão, ou '
                'observação + intimação + conclusão.')
            return False

        kwargs = {}
        if fluxo in ('intimar', 'intimar_conclusao'):
            from .transito_julgado_service import TransitoJulgadoService

            numero = (
                record.numero_processo_cnj or record.processo or '')
            resultado = TransitoJulgadoService(
                request.user).analisar(numero)
            if resultado.get('erro'):
                messages.error(
                    request,
                    'Não foi possível identificar as partes para a '
                    f'intimação: {resultado["erro"]}')
                return False
            partes = resultado.get('partes') or []
            eletronicas = [
                p['nome'] for p in partes
                if p.get('eletronico') and p.get('nome')
            ]
            if not eletronicas:
                messages.error(
                    request,
                    'Nenhuma parte possui intimação eletrônica. '
                    'Escolha o fluxo somente observação.')
                return False
            kwargs.update({
                'intimar': True,
                'partes_intimar': eletronicas,
                'polo_intimacao': 'todos',
            })

        if fluxo in ('conclusao', 'intimar_conclusao'):
            kwargs.update({
                'conclusao': '18',
                'login_conclusao_pessoal': '41201',
            })

        return service.executar_requests(record, **kwargs)


class MovimentacaoIntimarView(LoginRequiredMixin, View):
    """POST — Confirma e executa a intimação 581 de uma observação."""

    def post(self, request, pk):
        record = get_object_or_404(MovimentacaoRecord, pk=pk, user=request.user)
        if (record.codigo_movimentacao or '') != '581':
            messages.error(
                request,
                'Esta movimentação não é uma intimação (581).')
            return HttpResponseRedirect(
                reverse('projudi:movimentacao_detail',
                        kwargs={'pk': pk}))
        service = MovimentacaoService(request.user)
        try:
            sucesso = service.executar_com_intimacao(
                processo_numero=record.processo,
                observacao=record.observacao,
                codigo_mov='581',
                descricao_mov=(
                    record.descricao_movimentacao or 'Intimação'),
                proc_projudi=(
                    record.numero_processo_cnj or record.processo),
                prazo_intimacao='',
            )
            if sucesso:
                record.status = 'cumprido'
                record.save(update_fields=['status'])
                messages.success(
                    request,
                    '✅ Intimação 581 executada com a observação.')
            else:
                record.status = 'falha'
                record.save(update_fields=['status'])
                messages.error(
                    request,
                    '❌ Falha ao executar a intimação 581. '
                    'Confira os logs.')
        except Exception as exc:
            record.status = 'falha'
            record.save(update_fields=['status'])
            messages.error(request, f'Erro ao intimar: {str(exc)[:200]}')
        return HttpResponseRedirect(
            reverse('projudi:movimentacao_detail', kwargs={'pk': pk}))


class MovimentacaoBatchView(LoginRequiredMixin, View):
    """POST — Executa todas as movimentações pendentes."""

    def post(self, request):
        service = MovimentacaoService(request.user)
        pendentes = MovimentacaoRecord.objects.filter(
            user=request.user, status__in=['pendente', 'falha']
        )
        if request.POST.get('incluir_certidoes') != '1':
            pendentes = pendentes.exclude(categoria='certidao')
        if request.POST.get('hoje') == '1':
            from datetime import date
            pendentes = pendentes.filter(
                data_movimentacao=date.today()
            )
        try:
            resultado = service.processar_fila(list(pendentes))
            msg = (
                f'Lote processado: {resultado["cumpridos"]} cumprida(s), '
                f'{resultado["falhas"]} falha(s).')
            if resultado.get('ignorados'):
                msg += (
                    f' {resultado["ignorados"]} 11383 de previsão '
                    'aguardando escolha do fluxo no detalhe.')
            messages.success(request, msg)
        except Exception as e:
            messages.error(request, f'Erro: {str(e)[:200]}')
        return HttpResponseRedirect(reverse('projudi:movimentacao_dashboard'))


class MovimentacaoDispensarView(LoginRequiredMixin, View):
    """POST — Dispensa a movimentação."""

    def post(self, request, pk):
        record = get_object_or_404(MovimentacaoRecord, pk=pk, user=request.user)
        service = MovimentacaoService(request.user)
        try:
            service.dispensar(record)
            messages.success(request,
                             f'Movimentação "{record.act_verb}" dispensada.')
        except Exception as e:
            messages.error(request, f'Erro: {str(e)[:200]}')
        return HttpResponseRedirect(reverse('projudi:movimentacao_dashboard'))


class MovimentacaoLogsJsonView(LoginRequiredMixin, View):
    """GET — Retorna logs em JSON."""

    def get(self, request, pk):
        record = get_object_or_404(MovimentacaoRecord, pk=pk, user=request.user)
        service = MovimentacaoService(request.user)
        logs = service.logs_humanizados(record)
        return JsonResponse({'logs': logs})
