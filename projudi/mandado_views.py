"""
Views de Mandados - Dashboard, listagem, detalhe, sincronização e expedição.
Similar ao fluxo de ofícios (oficio_views.py).
"""

from datetime import datetime
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse, HttpResponseRedirect
from django.shortcuts import render, get_object_or_404
from django.urls import reverse
from django.views import View
from django.views.generic import ListView, DetailView, TemplateView
from django.contrib import messages
from django.conf import settings
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt

from .models import MandadoRecord, MandadoLog, ProjudiSession
from .mandado_service import MandadoService
from .services import ProjudiService
from .assinantes import ASSINANTE_PADRAO, ASSINANTES
from base.utils import format_process_number, normalize_process_number


def _numero_processo_exibicao(numero):
    """Formata o CNJ quando o usuário informar só os dígitos.

    O Projudi mostra o processo interno de 14 dígitos em algumas URLs,
    mas a carta deve usar o CNJ. Para 17 ou 20 dígitos, completa os
    zeros e formata; para os demais, mantém como veio.
    """
    digitos = normalize_process_number(numero)
    if len(digitos) in (17, 20):
        return format_process_number(digitos.zfill(20))
    return numero


class MandadoDashboardView(LoginRequiredMixin, TemplateView):
    """
    Dashboard de Mandados: cards de estatísticas + lista dos últimos.
    """
    template_name = 'projudi/mandado_dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        qs = MandadoRecord.objects.filter(user=user)
        context['total'] = qs.count()
        context['pendentes'] = qs.filter(status='pendente').count()
        context['expedidos'] = qs.filter(status__in=['expedido', 'juntado']).count()
        context['juntados'] = qs.filter(status='juntado').count()
        context['falhas'] = qs.filter(status='falha').count()
        context['dispensados'] = qs.filter(status='dispensado').count()

        status_filter = self.request.GET.get('status', '')
        if status_filter:
            if status_filter == 'expedido':
                qs = qs.filter(status__in=['expedido', 'juntado'])
            elif status_filter in dict(MandadoRecord.STATUS_CHOICES):
                qs = qs.filter(status=status_filter)

        context['mandados'] = qs.order_by('-created_at')[:50]
        context['session_active'] = self._session_ativa(user)
        return context

    def _session_ativa(self, user):
        try:
            sessao = ProjudiSession.objects.filter(user=user, status='active').first()
            if sessao:
                return ProjudiService(user).check_session()
        except Exception:
            pass
        return False


class MandadoListView(LoginRequiredMixin, ListView):
    template_name = 'projudi/mandado_list.html'
    context_object_name = 'mandados'
    paginate_by = 20

    def get_queryset(self):
        return MandadoRecord.objects.filter(user=self.request.user).order_by('-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['session_active'] = self._session_ativa()
        return context

    def _session_ativa(self):
        try:
            sessao = ProjudiSession.objects.filter(user=self.request.user, status='active').first()
            if sessao:
                return ProjudiService(self.request.user).check_session()
        except Exception:
            pass
        return False


class CartaAdjudicacaoNovaView(LoginRequiredMixin, View):
    """Formulário assistido para montar uma carta de adjudicação."""

    template_name = 'projudi/carta_adjudicacao_form.html'

    def _contexto_base(self, request):
        from datetime import date

        nome_usuario = (
            getattr(request.user, 'full_name', '')
            or getattr(request.user, 'get_full_name', lambda: '')()
            or ''
        ).strip()
        chave_assinante = next(
            (
                chave for chave, (nome, _cargo) in ASSINANTES.items()
                if nome_usuario and nome.lower() == nome_usuario.lower()
            ),
            ASSINANTE_PADRAO,
        )
        nome_padrao, cargo_padrao = ASSINANTES[chave_assinante]

        return {
            'processo_numero': '',
            'evento_numero': '',
            'pagina': 1,
            'exequente': '',
            'executado': '',
            'destinatario': '',
            'endereco': '',
            'bens_texto': '',
            'bens_auto': False,
            'bens_origem': '',
            'total_documento': '',
            'valor_total': '',
            'valor_extenso': '',
            'cidade': 'Paulo Afonso',
            'data': date.today().strftime('%d/%m/%Y'),
            'juiz': 'MARTINHO FERRAZ DA NÓBREGA JUNIOR',
            'vara': (
                '2ª VARA DO SISTEMA DOS JUIZADOS ESPECIAIS DA COMARCA '
                'DE PAULO AFONSO-BA'
            ),
            'comarca': 'PAULO AFONSO-BA',
            'assinante': chave_assinante,
            'assinantes': [
                {
                    'chave': chave,
                    'nome': dados[0],
                    'cargo': dados[1],
                }
                for chave, dados in ASSINANTES.items()
            ],
            'servidor_nome': nome_padrao,
            'servidor_cargo': cargo_padrao,
            'evento': None,
            'evento_data': '',
            'evento_ato': '',
            'evento_documento': '',
            'erro_evento': '',
            'erro_bens': '',
            'carta_html': '',
            'mandado_entrega_html': '',
            'documento_salvo_id': None,
            'documento_salvo_numero': '',
            'mandado_salvo_id': None,
            'mandado_salvo_numero': '',
            'erro_salvar': '',
        }

    def get(self, request):
        from django.shortcuts import render

        ctx = self._contexto_base(request)
        numero = (request.GET.get('processo') or '').strip()
        numero = _numero_processo_exibicao(numero)
        evento = (request.GET.get('evento') or '').strip()
        try:
            pagina = max(1, int(request.GET.get('pagina') or 1))
        except (TypeError, ValueError):
            pagina = 1

        ctx.update({
            'processo_numero': numero,
            'evento_numero': evento,
            'pagina': pagina,
        })

        if numero:
            from .carta_adjudicacao_service import (
                CartaAdjudicacaoService,
            )

            service = CartaAdjudicacaoService(request.user)
            try:
                dados = service.preparar(numero, evento=evento, pagina=pagina)
                proc = dados['processo']
                ev = dados.get('evento') or {}
                ctx.update({
                    'exequente': proc.get('exequente') or '',
                    'executado': proc.get('executado') or '',
                    'destinatario': proc.get('destinatario') or '',
                    'endereco': proc.get('endereco') or '',
                    'bens_texto': dados.get('bens_texto') or '',
                    'bens_auto': bool(dados.get('bens_auto')),
                    'bens_origem': dados.get('bens_origem') or '',
                    'total_documento': (
                        dados.get('total_documento') or ''),
                    'valor_total': dados.get('valor_total') or '',
                    'valor_extenso': (
                        dados.get('valor_extenso') or ''),
                    'evento': dados.get('evento'),
                    'evento_data': ev.get('data_evento') or '',
                    'evento_ato': ev.get('ato') or '',
                    'evento_documento': ev.get('documento') or '',
                    'erro_evento': dados.get('erro_evento') or '',
                })
            except Exception as exc:
                ctx['erro_evento'] = str(exc)

        return render(request, self.template_name, ctx)

    def post(self, request):
        from django.shortcuts import render
        from django.template.loader import render_to_string

        from .carta_adjudicacao_service import (
            _fmt_valor,
            parse_bens,
        )

        acao = request.POST.get('acao') or 'gerar'
        ctx = self._contexto_base(request)
        bens_texto = request.POST.get('bens_texto') or ''
        bens = parse_bens(bens_texto)
        total_calculado = sum(b['valor'] for b in bens)
        total_informado = (request.POST.get('valor_total') or '').strip()
        total = total_informado or _fmt_valor(total_calculado)

        ctx.update({
            'processo_numero': _numero_processo_exibicao(
                (request.POST.get('processo') or '').strip()),
            'evento_numero': (request.POST.get('evento') or '').strip(),
            'pagina': request.POST.get('pagina') or 1,
            'exequente': (request.POST.get('exequente') or '').strip(),
            'executado': (request.POST.get('executado') or '').strip(),
            'destinatario': (
                request.POST.get('destinatario') or '').strip(),
            'endereco': (request.POST.get('endereco') or '').strip(),
            'bens_texto': bens_texto,
            'valor_total': total,
            'valor_extenso': (
                request.POST.get('valor_extenso') or '').strip(),
            'cidade': (
                request.POST.get('cidade') or 'Paulo Afonso').strip(),
            'data': (request.POST.get('data') or '').strip(),
            'juiz': (request.POST.get('juiz') or '').strip(),
            'vara': (
                request.POST.get('vara') or
                '2ª VARA DO SISTEMA DOS JUIZADOS ESPECIAIS DA COMARCA '
                'DE PAULO AFONSO-BA'
            ).strip(),
            'comarca': (
                request.POST.get('comarca') or 'PAULO AFONSO-BA').strip(),
            'evento_data': (
                request.POST.get('evento_data') or '').strip(),
            'evento_ato': (
                request.POST.get('evento_ato') or '').strip(),
            'evento_documento': (
                request.POST.get('evento_documento') or '').strip(),
        })

        assinante = (
            request.POST.get('assinante') or ASSINANTE_PADRAO).strip()
        if assinante == 'outro':
            servidor_nome = (
                request.POST.get('servidor_nome') or '').strip()
            servidor_cargo = (
                request.POST.get('servidor_cargo') or '').strip()
        else:
            if assinante not in ASSINANTES:
                assinante = ASSINANTE_PADRAO
            servidor_nome, servidor_cargo = ASSINANTES[assinante]
        ctx.update({
            'assinante': assinante,
            'servidor_nome': servidor_nome,
            'servidor_cargo': servidor_cargo,
        })

        if acao == 'importar_bens':
            from .models import BensEventoAdjudicacao

            numero = ctx.get('processo_numero') or ''
            digitos = normalize_process_number(numero).lstrip('0')
            cache = None
            if digitos:
                candidatos = []
                for candidato in BensEventoAdjudicacao.objects.all():
                    if not (candidato.bens_texto or '').strip():
                        continue
                    cand_digitos = normalize_process_number(
                        candidato.processo).lstrip('0')
                    if cand_digitos != digitos:
                        continue
                    itens = parse_bens(candidato.bens_texto)
                    candidatos.append((
                        len(itens),
                        sum(i.get('valor') or 0 for i in itens),
                        candidato.updated_at,
                        candidato,
                    ))
                if candidatos:
                    # Prefere a transcrição mais completa. Pode haver
                    # mais de um cadastro do mesmo processo (CNJ x
                    # número interno); o cache com menos bens não pode
                    # esconder a lista boa.
                    candidatos.sort(
                        key=lambda item: (item[0], item[1], item[2]),
                        reverse=True,
                    )
                    cache = candidatos[0][3]
            if cache is not None:
                ctx.update({
                    'bens_texto': cache.bens_texto,
                    'valor_total': cache.valor_total,
                    'valor_extenso': cache.valor_extenso,
                    'evento_numero': cache.evento or ctx['evento_numero'],
                    'pagina': cache.pagina or ctx['pagina'],
                    'bens_auto': True,
                    'bens_origem': 'cache',
                })
                messages.info(
                    request,
                    'Bens importados da última carta salva para este '
                    'processo. Confira e clique em '
                    '“Gerar mandado de entrega”.'
                )
            else:
                ctx['erro_bens'] = (
                    'Não encontrei bens salvos para este processo. '
                    'Preencha os bens manualmente.'
                )
            return render(request, self.template_name, ctx)

        if not ctx['destinatario']:
            ctx['destinatario'] = ctx['executado']

        if bens_texto.strip() and not bens:
            ctx['erro_bens'] = (
                'Não consegui interpretar nenhum bem no texto informado. '
                'Use preferencialmente o formato '
                '"quantidade; descrição; valor", por exemplo: '
                '"02; Ar Condicionado; 2.800,00".'
            )

        # Guarda a transcrição confirmada/editada para o próximo acesso
        # (essencial para PDF digitalizado/manuscrito).
        if ctx['processo_numero'] and ctx['evento_numero']:
            try:
                from .models import BensEventoAdjudicacao

                digitos_proc = normalize_process_number(
                    ctx['processo_numero']).lstrip('0')
                existentes = []
                for candidato in BensEventoAdjudicacao.objects.filter(
                        evento=str(ctx['evento_numero']),
                        pagina=int(ctx['pagina'] or 1)):
                    if (normalize_process_number(candidato.processo)
                            .lstrip('0') == digitos_proc):
                        existentes.append(candidato)
                if existentes:
                    existentes.sort(
                        key=lambda item: (
                            len(parse_bens(item.bens_texto or '')),
                            item.updated_at,
                        ),
                        reverse=True,
                    )
                    alvo = existentes[0]
                    alvo.bens_texto = bens_texto
                    alvo.valor_total = ctx['valor_total']
                    alvo.valor_extenso = ctx['valor_extenso']
                    alvo.user = request.user
                    alvo.save(update_fields=[
                        'bens_texto', 'valor_total', 'valor_extenso',
                        'user', 'updated_at',
                    ])
                else:
                    BensEventoAdjudicacao.objects.create(
                        processo=ctx['processo_numero'],
                        evento=str(ctx['evento_numero']),
                        pagina=int(ctx['pagina'] or 1),
                        bens_texto=bens_texto,
                        valor_total=ctx['valor_total'],
                        valor_extenso=ctx['valor_extenso'],
                        user=request.user,
                    )
            except Exception:
                pass

        from .documento_logo import logo_data_uri
        from processes.models import GeneratedDocument

        carta_doc = None
        carta_id = (request.POST.get('carta_documento_id') or '').strip()
        if carta_id.isdigit():
            carta_doc = GeneratedDocument.objects.filter(
                pk=int(carta_id)).first()
        if carta_doc is None and ctx['processo_numero']:
            digitos_proc = normalize_process_number(
                ctx['processo_numero']).zfill(20)
            carta_doc = (
                GeneratedDocument.objects
                .filter(
                    template__name__icontains='Carta de Adjudicação',
                )
                .filter(process__number_normalized__in=[
                    digitos_proc, digitos_proc.lstrip('0'),
                ])
                .order_by('-id')
                .first()
            )
        carta_numero = (
            f'{carta_doc.sequential_number:03d}/{carta_doc.year}'
            if carta_doc else ''
        )

        contexto_doc = {
            'processo': ctx['processo_numero'],
            'carta_numero': carta_numero,
            'carta_documento_id': carta_doc.id if carta_doc else '',
            'exequente': ctx['exequente'],
            'executado': ctx['executado'],
            'logo_data_uri': logo_data_uri(),
            'bens': bens,
            'valor_total': ctx['valor_total'],
            'valor_extenso': ctx['valor_extenso'],
            'cidade': ctx['cidade'],
            'data': ctx['data'],
            'juiz': ctx['juiz'],
            'vara': ctx['vara'],
            'comarca': ctx['comarca'],
            'evento_numero': ctx['evento_numero'],
            'evento_data': ctx['evento_data'],
            'evento_ato': ctx['evento_ato'],
            'evento_documento': ctx['evento_documento'],
            'servidor_nome': ctx['servidor_nome'],
            'servidor_cargo': ctx['servidor_cargo'],
            'destinatario': ctx['destinatario'],
            'endereco': ctx['endereco'],
        }

        from processes.models import DocumentTemplate

        template_carta = (
            DocumentTemplate.objects.filter(
                name=(
                    'Carta de Adjudicação — modelo local '
                    '(evento e bens)'
                ),
                template_type='mandado',
                active=True,
            ).first()
            or DocumentTemplate.objects.filter(
                template_type='mandado',
                active=True,
                name__icontains='Carta de Adjudicação',
            ).order_by('-id').first()
        )
        template_entrega = DocumentTemplate.objects.filter(
            template_type='mandado',
            active=True,
            name__icontains='Mandado de Entrega',
        ).order_by('-id').first()

        gerar_entrega = acao in ('mandado_entrega', 'salvar_mandado')
        if not gerar_entrega:
            if template_carta:
                ctx['carta_html'] = template_carta.render(contexto_doc)
            else:
                ctx['carta_html'] = render_to_string(
                    'projudi/carta_adjudicacao_documento.html',
                    contexto_doc,
                    request=request,
                )
        if gerar_entrega:
            if template_entrega:
                ctx['mandado_entrega_html'] = template_entrega.render(
                    contexto_doc)
            else:
                ctx['mandado_entrega_html'] = render_to_string(
                    'projudi/mandado_entrega_documento.html',
                    contexto_doc,
                    request=request,
                )

        if acao in ('salvar', 'salvar_mandado'):
            try:
                from datetime import date

                from processes.models import GeneratedDocument, Process

                numero = ctx['processo_numero']
                if not numero:
                    raise Exception('Informe o processo para salvar.')
                tenant = getattr(request.user, 'tenant', None)
                proc, _ = Process.objects.get_or_create(
                    number=numero,
                    defaults={
                        'number_normalized': normalize_process_number(
                            numero),
                        'tenant': tenant,
                    },
                )
                if not proc.number_normalized:
                    proc.number_normalized = normalize_process_number(numero)
                    proc.save(update_fields=['number_normalized'])

                template_salvar = (
                    template_entrega
                    if acao == 'salvar_mandado'
                    else template_carta
                )
                html_salvar = (
                    ctx['mandado_entrega_html']
                    if acao == 'salvar_mandado'
                    else ctx['carta_html']
                )
                if template_salvar:
                    ano = date.today().year
                    seq = GeneratedDocument.proximo_numero(
                        template_salvar, ano)
                    doc = GeneratedDocument.objects.create(
                        tenant=tenant,
                        process=proc,
                        template=template_salvar,
                        sequential_number=seq,
                        year=ano,
                        recipient_name=ctx['destinatario'],
                        recipient_email='',
                        html_content=html_salvar,
                        exported_to_projudi=False,
                    )
                    if acao == 'salvar_mandado':
                        ctx['mandado_salvo_id'] = doc.id
                        ctx['mandado_salvo_numero'] = f'{seq:03d}/{ano}'
                    else:
                        ctx['documento_salvo_id'] = doc.id
                        ctx['documento_salvo_numero'] = f'{seq:03d}/{ano}'
            except Exception as exc:
                ctx['erro_salvar'] = str(exc)

        return render(request, self.template_name, ctx)



class CartaAdjudicacaoExpedirView(LoginRequiredMixin, View):
    """POST — envia a carta salva ao editor do Projudi.

    Com ``simular=1`` (padrão da tela), apenas abre o editor e cola o
    HTML; não clica em Submeter/Registrar, portanto nada é gerado.
    """

    def post(self, request):
        from .carta_adjudicacao_service import CartaAdjudicacaoService

        documento_id = (request.POST.get('documento_id') or '').strip()
        cod = (request.POST.get('cod') or '').strip()
        processo = (request.POST.get('processo') or '').strip()
        tipo = (request.POST.get('tipo') or 'cartaAdju').strip()
        if tipo not in ('cartaAdju', 'mandado'):
            tipo = 'cartaAdju'
        simular = request.POST.get('simular') == '1'
        template_nome = (
            'Mandado de Entrega'
            if tipo == 'mandado'
            else 'Carta de Adjudicação'
        )

        try:
            resultado = CartaAdjudicacaoService(
                request.user).expedir(
                    cod_cumprimento=cod or None,
                    documento_id=(
                        int(documento_id)
                        if documento_id.isdigit() else None),
                    tipo=tipo,
                    template_nome=template_nome,
                    processo_numero=processo,
                    simular=simular,
                )
            if resultado.get('simulado'):
                messages.warning(
                    request,
                    '🧪 Simulação concluída: o HTML foi colado no editor '
                    'do Projudi, mas Submeter/Registrar não foram clicados. '
                    'Nada foi gerado.'
                )
            else:
                messages.success(
                    request,
                    '✅ Documento expedido e registrado no Projudi.'
                )
        except Exception as exc:
            messages.error(
                request, f'Falha ao expedir: {str(exc)[:300]}')

        url = reverse('projudi:carta_adjudicacao_nova')
        if processo:
            from urllib.parse import urlencode
            url += '?' + urlencode({'processo': processo})
        return HttpResponseRedirect(url)


class MandadoExpedicaoView(LoginRequiredMixin, TemplateView):
    """Fila real de mandados no CumprimentoCartorio do Projudi."""

    template_name = 'projudi/mandado_expedicao.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        try:
            pagina = max(1, int(self.request.GET.get('pagina') or 1))
        except (TypeError, ValueError):
            pagina = 1

        service = MandadoService(self.request.user)
        mandados = []
        erro = ''
        try:
            mandados = service.listar_pendentes_projudi(
                pagina=pagina, tipo='mandado')
        except Exception as exc:
            erro = str(exc)
        finally:
            try:
                service.fechar()
            except Exception:
                pass

        context.update({
            'mandados': mandados,
            'total': len(mandados),
            'pagina': pagina,
            'erro': erro,
            'tipo': 'mandado',
            'tipo_label': 'Mandados',
        })
        return context


class MandadoPreviewView(LoginRequiredMixin, TemplateView):
    """Prévia do mandado montado a partir do último despacho do processo."""

    template_name = 'projudi/mandado_preview.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        cod = (self.request.GET.get('cod') or '').strip()
        service = MandadoService(self.request.user)
        dados = None
        item = None
        erro = ''
        try:
            itens = service.listar_pendentes_projudi(tipo='mandado')
            item = next(
                (i for i in itens
                 if str(i.get('cod_cumprimento')) == cod),
                None,
            )
            if item is None:
                raise Exception(
                    'Mandado não encontrado na fila atual do Projudi.')
            dados = service.montar_mandado_da_fila(
                item, self.request.user)
        except Exception as exc:
            erro = str(exc)
        finally:
            try:
                service.fechar()
            except Exception:
                pass

        context.update({
            'dados': dados,
            'item': item,
            'erro': erro,
            'tipo': 'mandado',
            'tipo_label': 'Mandados',
        })
        return context


class MandadoDetailView(LoginRequiredMixin, DetailView):
    template_name = 'projudi/mandado_detail.html'
    model = MandadoRecord
    context_object_name = 'mandado'
    pk_url_kwarg = 'pk'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        service = MandadoService(self.request.user)
        context['logs'] = service.logs_humanizados(self.object)
        return context


@method_decorator(csrf_exempt, name='dispatch')
class MandadoSyncView(LoginRequiredMixin, View):
    """
    POST /projudi/mandados/sync/
    Busca mandados no Projudi e importa para o banco.
    """
    def post(self, request):
        service = MandadoService(request.user)
        try:
            pendentes = service.buscar_mandados_pendentes(quantidade=3)
            importados = 0
            for dados in pendentes:
                dados_completos = service.extrair_mandado(dados)
                if dados_completos:
                    service.importar_mandado(dados_completos)
                    importados += 1

            msg = f"Sincronizado! {importados} mandados importados do Projudi."
            if importados == 0:
                msg += " Nenhum mandado pendente encontrado."
            messages.success(request, msg)

        except Exception as e:
            erro_str = str(e)
            if 'expirada' in erro_str.lower() or 'sessao' in erro_str.lower():
                messages.error(
                    request,
                    f"{erro_str} <a href='{reverse('projudi:sync_session')}'>Clique aqui para sincronizar</a>"
                )
            else:
                messages.error(request, f"Erro ao sincronizar: {e}")
        finally:
            try:
                service.fechar()
            except Exception:
                pass
        return HttpResponseRedirect(reverse('projudi:mandado_dashboard'))


class MandadoExpedirActionView(LoginRequiredMixin, View):
    """
    POST /projudi/mandados/<pk>/expedir/
    Marca mandado como expedido.
    """
    def post(self, request, pk):
        record = get_object_or_404(MandadoRecord, pk=pk, user=request.user)
        service = MandadoService(request.user)
        try:
            resultado = service.expedir_mandado(record)
            if resultado.get('expedido'):
                messages.success(request, f"Mandado {record.numero_mandado} expedido com sucesso!")
            else:
                messages.error(request, f"Falha ao expedir mandado.")
        except Exception as e:
            messages.error(request, f"Erro: {str(e)[:100]}")
        finally:
            try:
                service.fechar()
            except Exception:
                pass
        return HttpResponseRedirect(reverse('projudi:mandado_detail', kwargs={'pk': pk}))


class MandadoSolicitarExpedicaoView(LoginRequiredMixin, View):
    """
    POST /projudi/mandados/<pk>/solicitar-expedicao/
    Faz SOMENTE o Mov 581 (Solicitar Expedição de Mandado) via Playwright,
    SEM confeccionar o documento.
    """
    def post(self, request, pk):
        record = get_object_or_404(MandadoRecord, pk=pk, user=request.user)
        service = MandadoService(request.user)
        try:
            resultado = service.solicitar_expedicao(record)
            if resultado.get('expedido'):
                messages.success(
                    request,
                    f"✅ Solicitação de expedição registrada (Mov 581) para mandado {record.numero_mandado}!"
                )
            else:
                messages.error(
                    request,
                    f"Falha ao solicitar expedição: {resultado.get('erro', 'Erro desconhecido')}"
                )
        except Exception as e:
            messages.error(request, f"Erro: {str(e)[:200]}")
        finally:
            try:
                service.fechar()
            except Exception:
                pass
        return HttpResponseRedirect(reverse('projudi:mandado_detail', kwargs={'pk': pk}))


class MandadoDispensarView(LoginRequiredMixin, View):
    """
    POST /projudi/mandados/<pk>/dispensar/
    Marca mandado como dispensado.
    """
    def post(self, request, pk):
        record = get_object_or_404(MandadoRecord, pk=pk, user=request.user)
        service = MandadoService(request.user)
        try:
            service.dispensar_mandado(record)
            messages.success(request, f"Mandado {record.numero_mandado} dispensado.")
        except Exception as e:
            messages.error(request, f"Erro: {str(e)[:100]}")
        finally:
            try:
                service.fechar()
            except Exception:
                pass
        return HttpResponseRedirect(reverse('projudi:mandado_dashboard'))


class MandadoLogsJsonView(LoginRequiredMixin, View):
    """
    GET /projudi/mandados/<pk>/logs/json/
    Retorna logs em JSON.
    """
    def get(self, request, pk):
        record = get_object_or_404(MandadoRecord, pk=pk, user=request.user)
        service = MandadoService(request.user)
        logs = service.logs_humanizados(record)
        return JsonResponse({'logs': logs})


class MandadoAbrirProjudiView(LoginRequiredMixin, View):
    """
    GET /projudi/mandados/<pk>/abrir-projudi/
    Abre o mandado no Projudi (redirect).
    """
    def get(self, request, pk):
        record = get_object_or_404(MandadoRecord, pk=pk, user=request.user)
        if record.url_mandado:
            return HttpResponseRedirect(record.url_mandado)
        messages.warning(request, "URL do mandado não disponível.")
        return HttpResponseRedirect(reverse('projudi:mandado_detail', kwargs={'pk': pk}))


class MandadoRastrearView(LoginRequiredMixin, View):
    """
    POST /projudi/mandados/rastrear/
    Varre movimentações, match RAG e expede mandado via Playwright.
    Mesmo fluxo do OficioRastrearCiapView, mas para mandados.
    """
    def post(self, request):
        import subprocess, os, sys

        script_path = os.path.join(settings.BASE_DIR, 'expedir_rapido.py')
        env = {**os.environ, 'DJANGO_ALLOW_ASYNC_UNSAFE': 'true'}

        try:
            result = subprocess.run(
                [sys.executable or 'python3', script_path, '--mandados-only'],
                cwd=settings.BASE_DIR, env=env,
                capture_output=True, text=True,
                timeout=600,
            )

            output = (result.stdout or '') + (result.stderr or '')
            linhas_uteis = [
                l.strip() for l in output.split('\n')
                if l.strip()
            ]

            if result.returncode == 0:
                messages.success(request, '🔍 Rastreamento de mandados concluído! Verifique o resultado.')
            else:
                messages.warning(request, f'⚠️ Código {result.returncode}. Verifique o log.')

            for linha in linhas_uteis[-20:]:
                if any(kw in linha.lower() for kw in ['mandado', '✅', '❌', '🔍', 'match', 'exped', 'erro', 'sucess', '>>', 'rag', 'template', 'processo', 'playwright', 'mov', 'fckeditor', 'registrar']):
                    messages.info(request, linha[:300])

        except subprocess.TimeoutExpired:
            messages.error(request, '⏱️ Rastreamento excedeu 10 minutos. Tente novamente.')
        except Exception as e:
            messages.error(request, f'❌ Erro: {str(e)[:200]}')

        return HttpResponseRedirect(reverse('projudi:mandado_dashboard'))


@method_decorator(csrf_exempt, name='dispatch')
class RastrearExpedirView(LoginRequiredMixin, View):
    """
    POST /projudi/rastrear-expedir/
    Varre movimentações, match RAG e expede mandados E ofícios.
    """
    def post(self, request):
        return self._executar_script(request, [])

    def _executar_script(self, request, args_extra=None):
        import subprocess, os, sys
        from django.conf import settings

        script_path = os.path.join(settings.BASE_DIR, 'expedir_rapido.py')
        env = {**os.environ, 'DJANGO_ALLOW_ASYNC_UNSAFE': 'true'}
        cmd = [sys.executable or 'python3', script_path]
        if args_extra:
            cmd.extend(args_extra)

        try:
            result = subprocess.run(
                cmd, cwd=settings.BASE_DIR, env=env,
                capture_output=True, text=True,
                timeout=600,
            )

            output = (result.stdout or '') + (result.stderr or '')
            linhas_uteis = [l.strip() for l in output.split('\n') if l.strip()]

            if result.returncode == 0:
                messages.success(request, '🔍 Rastreamento concluído! Verifique o resultado.')
            else:
                messages.warning(request, f'⚠️ Código {result.returncode}. Verifique o log.')

            for linha in linhas_uteis[-30:]:
                if any(kw in linha.lower() for kw in ['✅', '❌', '🔍', 'match', 'exped', 'erro', '>>', 'rag', 'template', 'processo', 'playwright', 'mov', 'fckeditor', 'registrar', 'mandado', 'oficio']):
                    messages.info(request, linha[:300])

        except subprocess.TimeoutExpired:
            messages.error(request, '⏱️ Rastreamento excedeu 10 minutos.')
        except Exception as e:
            messages.error(request, f'❌ Erro: {str(e)[:200]}')

        return HttpResponseRedirect(reverse('projudi:cumprimento_dashboard'))


@method_decorator(csrf_exempt, name='dispatch')
class RastrearMovimentacoesView(LoginRequiredMixin, View):
    """
    POST /projudi/rastrear-movimentacoes/
    Varre movimentações e expede SÓ atos de movimentação (intimações, certidões, etc).
    """
    def post(self, request):
        return RastrearExpedirView._executar_script(self, request, ['--mov-only'])


class OficioRastrearView(LoginRequiredMixin, View):
    """
    POST /projudi/oficios/rastrear/
    Varre movimentações, match RAG e expede ofícios (CIAP, RPV, etc).
    """
    def post(self, request):
        import subprocess, os, sys
        from django.conf import settings

        script_path = os.path.join(settings.BASE_DIR, 'expedir_rapido.py')
        env = {**os.environ, 'DJANGO_ALLOW_ASYNC_UNSAFE': 'true'}

        try:
            result = subprocess.run(
                [sys.executable or 'python3', script_path, '--oficios-only'],
                cwd=settings.BASE_DIR, env=env,
                capture_output=True, text=True,
                timeout=600,
            )

            output = (result.stdout or '') + (result.stderr or '')
            linhas_uteis = [l.strip() for l in output.split('\n') if l.strip()]

            if result.returncode == 0:
                messages.success(request, '🔍 Rastreamento de ofícios concluído!')
            else:
                messages.warning(request, f'⚠️ Código {result.returncode}. Verifique o log.')

            for linha in linhas_uteis[-30:]:
                if any(kw in linha.lower() for kw in ['✅', '❌', '🔍', 'match', 'exped', 'erro', 'rag', 'template', 'oficio', 'rpv', 'ciap']):
                    messages.info(request, linha[:300])

        except subprocess.TimeoutExpired:
            messages.error(request, '⏱️ Rastreamento excedeu 10 minutos.')
        except Exception as e:
            messages.error(request, f'❌ Erro: {str(e)[:200]}')

        return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))


@method_decorator(csrf_exempt, name='dispatch')
class AutoRastrearToggleView(LoginRequiredMixin, View):
    """
    POST /projudi/auto-rastrear/toggle/
    Liga/desliga o loop de auto-rastreamento (a cada 5min).
    """
    def post(self, request):
        import subprocess, os, sys
        from django.conf import settings
        script = os.path.join(settings.BASE_DIR, 'auto_rastrear.py')
        pid_file = '/tmp/auto_rastrear.pid'

        if os.path.exists(pid_file):
            try:
                subprocess.run([sys.executable, script, '--stop'], capture_output=True, timeout=10)
                messages.success(request, '⏹️ Auto-rastrear desligado')
            except Exception as e:
                messages.error(request, f'Erro ao desligar: {e}')
        else:
            try:
                subprocess.Popen(
                    [sys.executable, script],
                    cwd=settings.BASE_DIR,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                messages.success(request, '▶️ Auto-rastrear ligado (a cada 5 minutos)')
            except Exception as e:
                messages.error(request, f'Erro ao ligar: {e}')

        return HttpResponseRedirect(reverse('projudi:cumprimento_dashboard'))
