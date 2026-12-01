"""Geração e registro da Certidão de Crédito."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.template import Context, Template

from processes.models import DocumentTemplate
from projudi.arquivo_texto import escrever_certidao
from projudi.certidao_credito import contexto_certidao_credito
from projudi.models import PrazoDjenRecord

NOME_MODELO = 'Certidão de Crédito — Execução Arquivada'


def gerar_certidao_credito(
        process, *, user=None, servidor='', servidor_cargo='',
        data_emissao='', valor_total='', valor_principal='',
        honorarios='', usar_contadoria=False, incluir_transito=False,
        evento_transito='848', evento_valor='', valores_encontrados=None,
        evento_contadoria='', calculo_contadoria=None, proximo='detalhe'):
    """Gera o HTML e o registro da certidão de crédito."""
    modelo = DocumentTemplate.objects.filter(
        name=NOME_MODELO,
        template_type='certidao',
        active=True,
    ).first()
    if modelo is None:
        raise ValueError(
            f'Modelo "{NOME_MODELO}" não encontrado ou inativo.')

    if not servidor:
        servidor = (
            (getattr(user, 'get_full_name', lambda: '')() if user else '')
            or getattr(user, 'email', '')
        )
    ctx = contexto_certidao_credito(
        process,
        servidor=servidor,
        servidor_cargo=servidor_cargo,
        data_emissao=data_emissao,
        valor_total=valor_total,
        valor_principal=valor_principal,
        honorarios=honorarios,
        usar_contadoria=usar_contadoria,
        incluir_transito=incluir_transito,
        evento_transito=evento_transito,
        evento_contadoria=evento_contadoria,
    )
    html = Template(modelo.html_template).render(Context(ctx))

    pasta = Path(settings.BASE_DIR) / 'var'
    pasta.mkdir(parents=True, exist_ok=True)
    digitos = ''.join(c for c in process.number if c.isdigit())
    saida = pasta / (
        f'certidao_credito_{digitos}_'
        f'{datetime.now().strftime("%Y%m%d_%H%M%S")}.html')
    escrever_certidao(saida, html)

    resumo = (
        'Certidão de Crédito — execução arquivada. '
        f'Exequente: {ctx.get("exequente_nome") or "não informado"}. '
        f'Valor: {ctx.get("valor_total") or "a apurar"}.'
    )
    acoes = ['juntar', 'intimar']
    if usar_contadoria:
        acoes.append('contadoria')
    record = PrazoDjenRecord.objects.create(
        processo=process.number,
        processo_url=process.projudi_url,
        parte=ctx.get('exequente_nome') or '',
        origem='movimentacao',
        tipo_prazo='certidao_credito',
        prazo_dias=5,
        texto_certidao=resumo,
        certidao_path=str(saida),
        servidor=servidor,
        acoes_fluxo=acoes,
        motivo=(
            f'{resumo} Evento do valor: {evento_valor or "não informado"}. '
            f'Trânsito: {evento_transito if incluir_transito else "não incluído"}. '
            f'Contadoria: {"sim" if usar_contadoria else "não"}.'
        ),
        prazo_info={
            'evento_valor': evento_valor,
            'valores_encontrados': valores_encontrados or [],
            'incluir_transito': incluir_transito,
            'evento_transito': evento_transito,
            'usar_contadoria': usar_contadoria,
            'evento_contadoria': evento_contadoria,
            'calculo_contadoria': calculo_contadoria or {},
            'proximo': proximo,
        },
    )
    return record, ctx, saida
