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
        })

    def post(self, request):
        from base.utils import normalize_process_number
        from processes.models import Process

        atos = _atos_do_post(request)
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
            'recurso': request.POST.get('recurso') == '1',
            'embargos': request.POST.get('embargos') == '1',
            'execucao': request.POST.get('execucao') == '1',
            'recurso_embargos': request.POST.get('recurso_embargos') == '1',
            'tipo_embargos': request.POST.get('tipo_embargos') or 'judicial',
            'resultado_embargos': request.POST.get('resultado_embargos') or '',
        }
        acao = (request.POST.get('acao') or 'calcular').strip()

        if acao == 'analisar' and contexto['processo']:
            numero = normalize_process_number(contexto['processo'])
            processo = (
                Process.objects.filter(number_normalized=numero).first()
                or Process.objects.filter(number__iexact=contexto['processo']).first()
            )
            if processo is None:
                messages.warning(
                    request,
                    'Processo não encontrado no banco local. Informe os '
                    'dados manualmente.',
                )
            else:
                detectado = detectar_fases_processo(processo)
                atos_detectados = detectado.get('atos') or {}
                contexto.update({
                    'valor_causa': (
                        str(detectado['valor_causa'])
                        if detectado['valor_causa'] else contexto['valor_causa']
                    ),
                    'recurso': detectado['recurso'],
                    'embargos': detectado['embargos'],
                    'execucao': detectado['execucao'],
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
                messages.info(request, 'Dados sugeridos pelas movimentações locais.')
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
