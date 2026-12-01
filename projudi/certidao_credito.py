"""Dados do processo para a Certidão de Crédito.

A certidão de crédito é emitida quando a execução é arquivada, para
garantir o direito do credor. Este módulo monta o contexto a partir do
``Process`` e das ``Party`` já cadastradas, sem consultar o Projudi.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation


def _fmt_data(valor):
    if isinstance(valor, datetime):
        valor = valor.date()
    if isinstance(valor, date):
        return valor.strftime('%d/%m/%Y')
    texto = str(valor or '').strip()
    if not texto:
        return ''
    for formato in ('%Y-%m-%d', '%d/%m/%Y', '%d/%m/%y'):
        try:
            return datetime.strptime(texto[:10], formato).strftime(
                '%d/%m/%Y')
        except ValueError:
            continue
    return texto


def _fmt_moeda(valor):
    if valor in (None, ''):
        return ''
    texto = str(valor).replace('R$', '').strip()
    if ',' in texto and '.' in texto:
        texto = texto.replace('.', '').replace(',', '.')
    elif ',' in texto:
        texto = texto.replace(',', '.')
    try:
        numero = Decimal(texto)
    except (InvalidOperation, TypeError, ValueError):
        return str(valor)
    formatado = f'{numero:,.2f}'
    return 'R$ ' + formatado.replace(',', 'X').replace(
        '.', ',').replace('X', '.')


def _juntar(partes, atributo):
    valores = []
    for parte in partes:
        valor = str(getattr(parte, atributo, '') or '').strip()
        if valor:
            valores.append(valor)
    return ' / '.join(valores)


def extrair_valores_texto(texto):
    """Extrai valores de um evento, inclusive resultado de contadoria.

    Serve para a Certidão de Crédito e pode ser reutilizado por outros
    fluxos que leiam cálculos/decisões no Projudi.
    """
    bruto = str(texto or '')
    valores = re.findall(r'R\$\s*([\d.]+,\d{2})', bruto)
    if not valores:
        return {}

    def apos(rotulos):
        for rotulo in rotulos:
            achado = re.search(
                rf'{rotulo}[^\d]{{0,120}}R\$\s*([\d.]+,\d{{2}})',
                bruto, re.IGNORECASE | re.DOTALL,
            )
            if achado:
                return achado.group(1)
        return ''

    total = apos((
        'total\\s+do\\s+débito', 'débito\\s+total',
        'valor\\s+total', 'total\\s+a\\s+pagar',
        'valor\\s+devido', 'total\\s+geral', 'total',
    ))
    principal = apos(('principal',))
    honorarios = apos(('honorários', 'honorarios'))
    juros = apos(('juros',))
    correcao = apos(('correção\\s+monetária', 'correcao\\s+monetaria'))
    custas = apos(('custas',))

    if not total and valores:
        # Sem rótulo: usa o maior valor monetário encontrado.
        def _chave(valor):
            return Decimal(valor.replace('.', '').replace(',', '.'))
        total = max(valores, key=_chave)
    return {
        'total': total,
        'valor_total': total,
        'valor_principal': principal,
        'honorarios': honorarios,
        'juros': juros,
        'correcao_monetaria': correcao,
        'custas': custas,
        'valores_encontrados': valores,
    }


def _oab_do_advogado(texto):
    """Extrai o número da OAB quando o nome do advogado já a contém."""
    achado = re.search(
        r'OAB\s*(?:/|-)?\s*([A-Z]{2})?\s*(\d+)',
        str(texto or ''), re.IGNORECASE,
    )
    if not achado:
        return '', ''
    return achado.group(1) or '', achado.group(2)


def _grupo(partes):
    return {
        'nome': _juntar(partes, 'name'),
        'cpf_cnpj': _juntar(partes, 'cpf_cnpj'),
        'endereco': _juntar(partes, 'address'),
        'advogado': _juntar(partes, 'lawyer_name'),
        'oab': ' / '.join(
            filter(None, (_oab_do_advogado(p.lawyer_name)[1]
                          for p in partes))),
    }


def contexto_certidao_credito(
        process, *, servidor='', servidor_cargo='',
        data_emissao=None, valor_total='', valor_principal='',
        honorarios='', usar_contadoria=False,
        incluir_transito=False, evento_transito='',
        evento_contadoria=''):
    """Monta o contexto da certidão de crédito a partir do processo."""
    partes = list(process.parties.all())
    exequentes = [
        p for p in partes if p.role in ('exequente', 'autor')
    ]
    executados = [
        p for p in partes if p.role in ('executado', 'reu')
    ]
    # Em execução, o cadastro pode estar como autor/réu. Se não houver
    # papel explícito de exequente/executado, usa o primeiro de cada lado.
    if not exequentes:
        exequentes = [p for p in partes if p.role == 'autor']
    if not executados:
        executados = [p for p in partes if p.role == 'reu']

    vara = getattr(process, 'vara', None)
    court = getattr(vara, 'court', None) if vara else None
    vara_nome = (
        getattr(vara, 'name', '')
        or '2ª Vara do Sistema dos Juizados Especiais'
    )
    comarca = getattr(vara, 'comarca', '') or 'Paulo Afonso'
    uf = getattr(court, 'state', '') or 'BA'

    texto_classificacao = ' '.join((
        str(getattr(process, 'class_processual', '') or ''),
        str(getattr(process, 'subject', '') or ''),
    )).upper()
    cumprimento_sentenca = 'CUMPRIMENTO DE SENTENÇA' in texto_classificacao
    execucao_extrajudicial = (
        not cumprimento_sentenca
        and ('EXECUÇÃO' in texto_classificacao
             or 'EXECUCAO' in texto_classificacao)
    )

    exequente = _grupo(exequentes)
    executado = _grupo(executados)

    if usar_contadoria:
        if valor_total or valor_principal or honorarios:
            observacao_valor = 'Cálculo conforme contadoria do juízo'
            if str(evento_contadoria or '').strip().isdigit():
                observacao_valor += (
                    f', evento {str(evento_contadoria).strip()}')
            observacao_valor += '.'
        else:
            observacao_valor = (
                'Valor total a ser apurado pela contadoria do juízo.')
    else:
        observacao_valor = ''

    return {
        'processo': process.number,
        'vara_nome': vara_nome,
        'comarca': comarca,
        'uf': uf,
        'tipo_execucao_extrajudicial': execucao_extrajudicial,
        'tipo_execucao_cumprimento_sentenca': cumprimento_sentenca,
        'exequente_nome': exequente['nome'],
        'exequente_cpf_cnpj': exequente['cpf_cnpj'],
        'exequente_endereco': exequente['endereco'],
        'exequente_advogado': exequente['advogado'],
        'exequente_oab': exequente['oab'],
        'executado_nome': executado['nome'],
        'executado_cpf_cnpj': executado['cpf_cnpj'],
        'executado_endereco': executado['endereco'],
        'executado_advogado': executado['advogado'],
        'executado_oab': executado['oab'],
        'data_distribuicao': _fmt_data(
            getattr(process, 'distribution_date', None)),
        'valor_total': _fmt_moeda(
            valor_total or getattr(process, 'value', None)),
        'valor_principal': _fmt_moeda(valor_principal),
        'honorarios': _fmt_moeda(honorarios),
        'observacao_valor': observacao_valor,
        'evento_contadoria': str(evento_contadoria or '').strip(),
        'incluir_transito': bool(incluir_transito),
        'evento_transito': str(evento_transito or '848').strip(),
        'data': _fmt_data(data_emissao or date.today()),
        'servidor': servidor,
        'servidor_cargo': servidor_cargo,
        'partes': partes,
    }
