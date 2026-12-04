"""Calculadora de custas do Recurso Inominado (Juizados/TJBA)."""
import re
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import render
from django.views import View

from .custas_service import (
    ANO_TABELA, VIGENCIA_TABELA, calcular_preparo_recurso_inominado,
    ATOS_DESPESAS, detectar_fases_processo, formatar_brl,
    simular_custas_fases,
)


def _lista_atos(quantidades=None, grupo=None):
    quantidades = quantidades or {}
    return [
        {
            'chave': chave,
            'nome': ato['nome'],
            'valor_fmt': formatar_brl(ato['valor']),
            'codigo': ato['codigo'],
            'grupo': ato.get('grupo', 'outros'),
            'observacao': ato.get('observacao', ''),
            'quantidade': quantidades.get(chave, ''),
        }
        for chave, ato in ATOS_DESPESAS.items()
        if grupo is None or ato.get('grupo', 'outros') == grupo
    ]


def _fases_selecionadas(contexto):
    fases = []
    if contexto.get('custas_processo'):
        fases.append('Custas do processo (item I)')
    if contexto.get('recurso'):
        fases.append('Recurso Inominado')
    if contexto.get('embargos'):
        tipo = 'título extrajudicial' if (
            contexto.get('tipo_embargos') == 'extrajudicial'
        ) else 'título judicial'
        resultado = contexto.get('resultado_embargos') or 'não julgados'
        fases.append(f'Embargos à execução ({tipo}; {resultado})')
    if contexto.get('recurso_embargos'):
        fases.append('Recurso contra a decisão dos embargos')
    if contexto.get('execucao'):
        fases.append('Execução/cumprimento após o recurso')
    if contexto.get('ausencia_autor'):
        fases.append(
            'Extinção por ausência injustificada do autor à audiência'
        )
    return fases


def _atos_do_post(request):
    """A quantidade informada é o que define a cobrança do ato."""
    return {
        chave: (request.POST.get(f'ato_{chave}') or '').strip()
        for chave in ATOS_DESPESAS
    }


def _atos_para_calculo(atos):
    selecionados = {}
    for chave, quantidade in atos.items():
        try:
            quantidade = int(quantidade or 0)
        except (TypeError, ValueError):
            quantidade = 0
        if quantidade > 0:
            selecionados[chave] = quantidade
    return selecionados


def _parse_valor(texto):
    bruto = re.sub(r'[^\d,.]', '', (texto or ''))
    if not bruto:
        raise ValueError('Informe o valor da causa.')
    if ',' in bruto:
        bruto = bruto.replace('.', '').replace(',', '.')
    try:
        return Decimal(bruto)
    except InvalidOperation as exc:
        raise ValueError('Valor da causa inválido.') from exc


def _valor_causa_do_html(html):
    try:
        from bs4 import BeautifulSoup
        texto = BeautifulSoup(html or '', 'html.parser').get_text(' ', strip=True)
    except Exception:
        texto = html or ''
    texto = re.sub(r'\s+', ' ', texto)
    match = re.search(
        r'Valor\s+da\s+Causa\s*:?\s*R?\$?\s*([\d.]+,\d{2})',
        texto,
        re.I,
    )
    if not match:
        return None
    try:
        return Decimal(match.group(1).replace('.', '').replace(',', '.'))
    except InvalidOperation:
        return None


def _importar_processo_do_projudi(user, numero):
    """Localiza no Projudi, cadastra o processo e importa movimentações."""
    from base.utils import normalize_process_number
    from bs4 import BeautifulSoup
    from processes.models import Movement, Process

    from .processo_lookup import localizar_processo
    from .services import ProjudiService
    from .transito_julgado_service import TransitoJulgadoService

    digitos = normalize_process_number(numero).zfill(20)
    tenant = getattr(user, 'tenant', None)
    if not tenant:
        return None, 'Usuário sem unidade/tenant configurada.'

    localizado = localizar_processo(user, digitos)
    if not localizado:
        return None, (
            'Processo não localizado no Projudi. Confira o número e '
            'sincronize a sessão do Projudi.'
        )

    processo = (
        Process.objects.filter(number_normalized=digitos).first()
        or Process.objects.filter(number=localizado['numero']).first()
    )
    if processo is None:
        processo = Process.objects.create(
            number=localizado['numero'],
            number_normalized=normalize_process_number(localizado['numero']),
            tenant=tenant,
            status='analyzing',
            projudi_url=localizado['url'],
        )
    else:
        processo.number = localizado['numero']
        processo.number_normalized = normalize_process_number(localizado['numero'])
        processo.projudi_url = localizado['url']
        processo.tenant = tenant
        processo.save(update_fields=[
            'number', 'number_normalized', 'projudi_url', 'tenant',
        ])

    resultado = ProjudiService(user)._get_session_from_cookies()
    if not resultado:
        return processo, (
            'Processo cadastrado, mas a sessão do Projudi não está '
            'disponível para importar as movimentações.'
        )
    session = resultado[0]

    try:
        resposta = session.get(localizado['url'], timeout=30)
    except Exception as exc:
        return processo, f'Erro ao abrir o processo no Projudi: {exc}'
    if resposta.status_code != 200:
        return processo, (
            'Processo cadastrado, mas não foi possível abrir a página '
            f'no Projudi (HTTP {resposta.status_code}).'
        )

    soup = BeautifulSoup(resposta.text, 'html.parser')
    valor = _valor_causa_do_html(resposta.text)
    if valor is not None:
        processo.value = valor
        processo.save(update_fields=['value'])

    try:
        movimentos = TransitoJulgadoService(user)._movimentacoes(soup)
    except Exception:
        movimentos = []

    for mov in movimentos:
        texto = (mov.get('texto') or '').strip()
        if not texto:
            continue
        upper = texto.upper()
        meio = ''
        if (
            'AVISO DE RECEBIMENTO' in upper
            or 'JUNTADA DE AR' in upper
            or re.search(r'\bAR\b', upper)
        ):
            meio = 'ar'
        elif 'MANDADO' in upper:
            meio = 'mandado'
        links = mov.get('links') or []
        Movement.objects.update_or_create(
            process=processo,
            event_number=str(mov.get('evento') or '')[:20],
            defaults={
                'tenant': tenant,
                'act_description': texto,
                'act_normalized': texto,
                'act_date': mov.get('data'),
                'communication_means': meio,
                'document_url': (links[0] if links else '')[:500],
            },
        )

    return processo, ''


class CustasRecursoInominadoView(LoginRequiredMixin, View):
    template_name = 'projudi/custas_recurso_inominado.html'

    def get(self, request):
        return render(request, self.template_name, {
            'ano_tabela': ANO_TABELA,
            'vigencia': VIGENCIA_TABELA,
        })

    def post(self, request):
        action = (request.POST.get('acao') or 'calcular').strip()
        contexto = {
            'ano_tabela': ANO_TABELA,
            'vigencia': VIGENCIA_TABELA,
            'valor_causa': (request.POST.get('valor_causa') or '').strip(),
            'gratuidade': request.POST.get('gratuidade') == '1',
        }
        try:
            valor = _parse_valor(contexto['valor_causa'])
            resultado = calcular_preparo_recurso_inominado(
                valor, gratuidade=contexto['gratuidade'])
        except ValueError as exc:
            messages.error(request, str(exc))
            return render(request, self.template_name, contexto)

        contexto['resultado'] = {
            **resultado,
            'valor_causa_fmt': formatar_brl(resultado['valor_causa']),
            'custas_processo_fmt': formatar_brl(resultado['custas_processo']),
            'recurso_fmt': formatar_brl(resultado['recurso']),
            'custas_processo_num': f'{resultado["custas_processo"]:.2f}',
            'recurso_num': f'{resultado["recurso"]:.2f}',
            'total_fmt': formatar_brl(resultado['total']),
        }
        if action == 'relatorio':
            contexto.update({
                'modo': 'recurso',
                'modo_titulo': 'Recurso Inominado — Juizados Especiais',
            })
            return render(request, 'projudi/custas_relatorio.html', contexto)
        return render(request, self.template_name, contexto)


class CustasFasesView(LoginRequiredMixin, View):
    """Prévia de custas por fases (recurso, embargos, execução)."""

    template_name = 'projudi/custas_fases.html'

    def get(self, request):
        return render(request, self.template_name, {
            'ano_tabela': ANO_TABELA,
            'vigencia': VIGENCIA_TABELA,
            'atos_juizado': _lista_atos({}, 'juizado'),
            'atos_outros': _lista_atos({}, 'outros'),
            'atos': {},
            'custas_processo': True,
            'ausencia_autor': False,
            'eventos_sem_ar': [],
            'ar_sem_retorno': 0,
        })

    def post(self, request):
        from base.utils import normalize_process_number
        from processes.models import Process

        atos = _atos_do_post(request)
        eventos_sem_ar = [
            item.strip()
            for item in (request.POST.get('eventos_sem_ar') or '').split(',')
            if item.strip()
        ]
        try:
            ar_sem_retorno = int(request.POST.get('ar_sem_retorno') or 0)
        except (TypeError, ValueError):
            ar_sem_retorno = len(eventos_sem_ar)
        contexto = {
            'ano_tabela': ANO_TABELA,
            'vigencia': VIGENCIA_TABELA,
            'atos_juizado': _lista_atos(atos, 'juizado'),
            'atos_outros': _lista_atos(atos, 'outros'),
            'atos': atos,
            'outras_despesas': (
                request.POST.get('outras_despesas') or ''
            ).strip(),
            'processo': (request.POST.get('processo') or '').strip(),
            'valor_causa': (request.POST.get('valor_causa') or '').strip(),
            'gratuidade': request.POST.get('gratuidade') == '1',
            'custas_processo': (
                request.POST.get('custas_processo') == '1'
                if 'custas_processo' in request.POST else True
            ),
            'ausencia_autor': request.POST.get('ausencia_autor') == '1',
            'eventos_sem_ar': eventos_sem_ar,
            'ar_sem_retorno': ar_sem_retorno,
            'recurso': request.POST.get('recurso') == '1',
            'embargos': request.POST.get('embargos') == '1',
            'execucao': request.POST.get('execucao') == '1',
            'recurso_embargos': request.POST.get('recurso_embargos') == '1',
            'tipo_embargos': request.POST.get('tipo_embargos') or 'judicial',
            'resultado_embargos': request.POST.get('resultado_embargos') or '',
        }
        acao = (request.POST.get('acao') or 'calcular').strip()

        if acao == 'analisar' and contexto['processo']:
            numero = normalize_process_number(contexto['processo']).zfill(20)
            processo = (
                Process.objects.filter(number_normalized=numero).first()
                or Process.objects.filter(number__iexact=contexto['processo']).first()
            )

            if (
                processo is None
                or not processo.movements.exists()
                or processo.value is None
            ):
                importado, erro = _importar_processo_do_projudi(
                    request.user, contexto['processo'])
                if importado is not None:
                    processo = importado
                    if erro:
                        messages.warning(request, erro)
                    else:
                        messages.success(
                            request,
                            f'Processo {processo.number} localizado no '
                            f'Projudi e importado com '
                            f'{processo.movements.count()} movimentação(ões).',
                        )
                elif erro:
                    messages.warning(request, erro)

            if processo is None:
                messages.warning(
                    request,
                    'Processo não encontrado no banco local nem no Projudi. '
                    'Confira o número, sincronize a sessão e tente novamente.',
                )
            else:
                if not processo.movements.exists():
                    messages.warning(
                        request,
                        'O processo foi cadastrado, mas não há movimentações '
                        'locais para a detecção automática. Ajuste os campos '
                        'manualmente.',
                    )
                detectado = detectar_fases_processo(processo)
                atos_detectados = detectado.get('atos') or {}
                contexto.update({
                    'processo': processo.number,
                    'valor_causa': (
                        str(detectado['valor_causa'])
                        if detectado['valor_causa'] else contexto['valor_causa']
                    ),
                    'recurso': detectado['recurso'],
                    'embargos': detectado['embargos'],
                    'execucao': detectado['execucao'],
                    'ausencia_autor': detectado.get('ausencia_autor', False),
                    'eventos_sem_ar': detectado.get('eventos_sem_ar') or [],
                    'ar_sem_retorno': detectado.get('ar_sem_retorno', 0),
                    'resultado_embargos': detectado['resultado_embargos'],
                    'recurso_embargos': detectado['recurso_embargos'],
                    'gratuidade': detectado['gratuidade'],
                    'atos': {
                        chave: (valor or '')
                        for chave, valor in atos_detectados.items()
                    },
                    'atos_juizado': _lista_atos(atos_detectados, 'juizado'),
                    'atos_outros': _lista_atos(atos_detectados, 'outros'),
                    'detectado': detectado,
                })
                if processo.movements.exists():
                    messages.info(
                        request,
                        'Dados sugeridos pelas movimentações locais.',
                    )
            return render(request, self.template_name, contexto)

        try:
            valor = _parse_valor(contexto['valor_causa'])
            outras = (
                _parse_valor(contexto['outras_despesas'])
                if contexto['outras_despesas'] else Decimal('0.00')
            )
            resultado = simular_custas_fases(
                valor,
                recurso=contexto['recurso'],
                embargos=contexto['embargos'],
                tipo_embargos=contexto['tipo_embargos'],
                resultado_embargos=contexto['resultado_embargos'],
                recurso_embargos=contexto['recurso_embargos'],
                execucao=contexto['execucao'],
                gratuidade=contexto['gratuidade'],
                custas_processo=contexto['custas_processo'],
                ausencia_autor=contexto['ausencia_autor'],
                atos=_atos_para_calculo(contexto['atos']),
                outras_despesas=outras,
            )
        except ValueError as exc:
            messages.error(request, str(exc))
            return render(request, self.template_name, contexto)

        contexto['resultado'] = {
            **resultado,
            'valor_causa_fmt': formatar_brl(resultado['valor_causa']),
            'total_fmt': formatar_brl(resultado['total']),
            'componentes': [
                {
                    **c,
                    'valor_fmt': formatar_brl(c['valor']),
                    'valor_num': f'{c["valor"]:.2f}',
                }
                for c in resultado['componentes']
            ],
        }
        contexto['fases_selecionadas'] = _fases_selecionadas(contexto)
        if acao == 'relatorio':
            contexto.update({
                'modo': 'fases',
                'modo_titulo': 'Custas por fases — Juizados Especiais',
            })
            return render(request, 'projudi/custas_relatorio.html', contexto)
        return render(request, self.template_name, contexto)
