"""Resultado único das certidões.

A ideia é calcular a situação (tempestivo/intempestivo/decurso etc.) antes
de renderizar o modelo. O modelo só decide como mostrar; as ações de
juntar/intimar/conclusão usam o mesmo resultado.
"""

from __future__ import annotations

from datetime import date


def texto_seguranca_juizo(codigo: str) -> str:
    """Texto público da segurança do juízo (FONAJE 117)."""
    return {
        'integral': 'a SEGURANÇA INTEGRAL DO JUÍZO',
        'parcial': (
            'que houve depósito PARCIAL, NÃO HAVENDO SEGURANÇA '
            'INTEGRAL DO JUÍZO'
        ),
        'nenhuma': 'que NÃO HOUVE SEGURANÇA DO JUÍZO',
    }.get((codigo or '').strip().lower(), 'segurança do juízo não informada')


def classificar_embargos(
        *,
        data_protocolo: date | None,
        ultimo_dia: date | None,
        seguranca_juizo: str = '',
        evento_impugnacao: str = '',
        evento_intimacao: str = '',
        evento_despacho: str = '',
        prazo_dias: int = 15,
) -> dict:
    """Resultado da certidão de embargos à execução.

    O mesmo contrato serve para tempestivo e intempestivo. A segurança do
    juízo só é considerada quando os embargos são tempestivos.
    """
    tempestivo = None
    if data_protocolo is not None and ultimo_dia is not None:
        tempestivo = data_protocolo <= ultimo_dia

    situacao = (
        'tempestivo' if tempestivo is True
        else 'intempestivo' if tempestivo is False
        else 'sem_protocolo'
    )
    seguranca = (seguranca_juizo or '').strip().lower()
    seguranca_texto = (
        texto_seguranca_juizo(seguranca) if tempestivo else ''
    )
    pode_intimar = tempestivo is True
    evento = str(evento_impugnacao or '').strip()
    evento_txt = f' (evento {evento})' if evento.isdigit() else ''
    observacao_intimacao = ''
    if pode_intimar:
        observacao_intimacao = (
            'Intime-se o(a) embargado(a) para, querendo, no prazo de '
            f'{prazo_dias} ({prazo_dias} dias úteis), apresentar '
            'impugnação/manifestação/contrarrazões aos embargos à execução'
            f'{evento_txt}, conforme certidão em anexo.'
        )

    return {
        'categoria': 'execucao',
        'tipo': 'impugnacao_embargos_execucao',
        'situacao': situacao,
        'tempestivo': tempestivo,
        'tempestividade': (
            'TEMPESTIVIDADE' if tempestivo
            else 'INTEMPESTIVIDADE' if tempestivo is False else ''
        ),
        'resultado_tempestividade': (
            'TEMPESTIVO' if tempestivo
            else 'INTEMPESTIVO' if tempestivo is False else ''
        ),
        'situacao_embargos': (
            'TEMPESTIVO' if tempestivo
            else 'INTEMPESTIVO' if tempestivo is False else ''
        ),
        'seguranca_juizo': seguranca if tempestivo else '',
        'seguranca_juizo_texto': seguranca_texto,
        'pode_intimar': pode_intimar,
        'polo_intimacao': 'autores' if pode_intimar else '',
        'prazo_intimacao': str(prazo_dias) if pode_intimar else '',
        'observacao_intimacao': observacao_intimacao,
        'acoes_fluxo': (
            ['juntar', 'intimar'] if pode_intimar else ['juntar']
        ),
        'evento_impugnacao': evento,
        'evento_intimacao': str(evento_intimacao or '').strip(),
        'evento_despacho': str(evento_despacho or '').strip(),
        'prazo_dias': prazo_dias,
    }


def classificar_recurso_inominado(
        *,
        situacao_recurso: str,
        preparo_status: str = '',
        data_protocolo: date | None = None,
        ultimo_dia: date | None = None,
) -> dict:
    """Contrato inicial para recurso inominado (Fase 1).

    A integração completa no fluxo de recurso pode usar este dicionário sem
    alterar os modelos existentes.
    """
    situacao = (situacao_recurso or '').strip().lower()
    tempestivo = None
    if data_protocolo is not None and ultimo_dia is not None:
        tempestivo = data_protocolo <= ultimo_dia
    if tempestivo is False:
        situacao = 'intempestivo'
    elif situacao not in ('preparo', 'gratuidade', 'intempestivo'):
        situacao = 'preparo' if preparo_status == 'completo' else ''

    if situacao == 'intempestivo':
        tempestividade = 'INTEMPESTIVIDADE'
        resultado = 'INTEMPESTIVO'
        polo = 'autores'
        prazo = '5'
        acoes = ['juntar', 'intimar']
    elif situacao in ('preparo', 'gratuidade'):
        tempestividade = 'TEMPESTIVIDADE'
        resultado = 'TEMPESTIVO'
        polo = 'res'
        prazo = '10'
        acoes = ['juntar', 'intimar']
    else:
        tempestividade = ''
        resultado = ''
        polo = ''
        prazo = ''
        acoes = ['juntar']

    return {
        'categoria': 'recurso',
        'tipo': 'inominado',
        'situacao': situacao,
        'tempestivo': tempestivo,
        'tempestividade': tempestividade,
        'resultado_tempestividade': resultado,
        'polo_intimacao': polo,
        'prazo_intimacao': prazo,
        'acoes_fluxo': acoes,
        'preparo_status': preparo_status,
    }
