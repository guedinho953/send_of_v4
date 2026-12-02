"""Contexto comum de recursos para modelos de certidão.

A ideia é que todos os modelos recebam o mesmo conjunto de recursos e
usem apenas os campos que fizerem sentido naquela situação. Campos extras
não atrapalham modelos antigos.
"""

from __future__ import annotations

from .certidao_credito import contexto_certidao_credito


def contexto_certidao(process, **kwargs):
    """Recursos do processo + partes + valores para qualquer certidão."""
    ctx = contexto_certidao_credito(process, **kwargs)

    # Aliases para modelos que usam autor/réu em vez de exequente/executado.
    for origem, destino in (
        ('exequente', 'autor'),
        ('executado', 'reu'),
    ):
        for campo in ('nome', 'cpf_cnpj', 'endereco', 'advogado', 'oab'):
            ctx.setdefault(
                f'{destino}_{campo}',
                ctx.get(f'{origem}_{campo}', ''),
            )

    ctx.setdefault('valor_causa', ctx.get('valor_total', ''))
    ctx.setdefault('numero_processo', ctx.get('processo', ''))
    return ctx


def aliases_maiusculos(contexto):
    """Cria aliases em caixa alta para placeholders de modelos.

    Ex.: ``processo`` também fica disponível como ``PROCESSO``.
    """
    for chave, valor in list((contexto or {}).items()):
        if isinstance(chave, str):
            contexto.setdefault(chave.upper(), valor)
    return contexto


def texto_seguranca_juizo(valor):
    """Texto pronto para a segurança do juízo nos modelos de embargos."""
    return {
        'integral': 'SEGURANÇA INTEGRAL DO JUÍZO',
        'parcial': (
            'HOUVE DEPÓSITO PARCIAL, MAS NÃO HOUVE SEGURANÇA INTEGRAL '
            'DO JUÍZO'
        ),
        'nenhuma': 'NÃO HOUVE A SEGURANÇA DO JUÍZO',
    }.get(
        str(valor or '').strip().lower(),
        'SEGURANÇA DO JUÍZO NÃO INFORMADA',
    )


def contexto_certidao_por_numero(numero, **kwargs):
    """Atalho para montar o contexto a partir do número CNJ local."""
    from base.utils import normalize_process_number
    from processes.models import Process

    normalizado = normalize_process_number(numero)
    if not normalizado:
        return {}
    process = (
        Process.objects
        .filter(number_normalized=normalizado)
        .order_by('id')
        .first()
    )
    if process is None:
        return {}
    return contexto_certidao(process, **kwargs)
