"""Resultado único das certidões.

A ideia é calcular a situação (tempestivo/intempestivo/decurso etc.) antes
de renderizar o modelo. O modelo só decide como mostrar; as ações de
juntar/intimar/conclusão usam o mesmo resultado.
"""

from __future__ import annotations

import re
from datetime import date, datetime


def _fmt_data(valor) -> str:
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


def destinatario_recorrente(texto: str) -> str:
    """Nome específico quando houver um; plural quando houver vários.

    Fallback B/A: quando não há preparo individual por recorrente, o texto
    com vários nomes usa "o(s) recorrente(s)"; com um nome, usa o nome.
    """
    if isinstance(texto, (list, tuple)):
        return destinatario_recorrentes(texto)
    nome = re.sub(
        r'^\s*recorrente\s*:\s*', '', str(texto or ''), flags=re.I)
    nomes = [
        parte.strip()
        for parte in re.split(r'\s*(?:;|/|\||\n)\s*', nome)
        if parte.strip()
    ]
    if len(nomes) > 1:
        return 'o(s) recorrente(s)'
    if len(nomes) == 1:
        return f'o(a) recorrente {nomes[0]}'
    return 'o(a) recorrente'


def destinatario_recorrentes(nomes) -> str:
    """Destinatário com os nomes informados (só os irregulares, na opção C)."""
    nomes = [str(nome).strip() for nome in (nomes or []) if str(nome).strip()]
    if not nomes:
        return 'o(a) recorrente'
    if len(nomes) == 1:
        return f'o(a) recorrente {nomes[0]}'
    return 'os recorrentes ' + ', '.join(nomes[:-1]) + f' e {nomes[-1]}'


PREPARO_IRREGULAR = ('incompleto', 'nao_pago')


def _normalizar_recorrentes(recorrentes) -> list[dict]:
    """Normaliza a lista de recorrentes com preparo individual (opção C)."""
    itens = []
    for item in recorrentes or []:
        if isinstance(item, dict):
            nome = (
                item.get('nome')
                or item.get('parte')
                or item.get('recorrente')
                or ''
            )
            preparo = (
                item.get('preparo')
                or item.get('preparo_status')
                or ''
            )
            polo = item.get('polo') or ''
        elif isinstance(item, (list, tuple)):
            if len(item) < 2:
                continue
            nome, preparo = item[0], item[1]
            polo = item[2] if len(item) > 2 else ''
        else:
            continue
        nome = str(nome or '').strip()
        preparo = str(preparo or '').strip().lower()
        if preparo == 'insuficiente':
            preparo = 'incompleto'
        if not nome:
            continue
        itens.append({
            'nome': nome,
            'preparo': preparo,
            'polo': str(polo or '').strip().lower(),
        })
    return itens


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


def texto_observacao_embargos(
        *,
        tempestivo,
        seguranca_juizo: str = '',
        evento_impugnacao: str = '',
        data_protocolo=None,
        data_publicacao=None,
        data_inicio=None,
        data_decurso=None,
        prazo_dias: int = 15,
        meio_label: str = 'Intimação eletrônica (DJEN)',
        com_intimacao: bool | None = None,
) -> str:
    """Observação pública curta, no formato usado na juntada/intimação."""
    conclusao = 'TEMPESTIVIDADE' if tempestivo else 'INTEMPESTIVIDADE'
    texto = (
        f'Certifico a {conclusao} dos Embargos/Impugnação à Execução'
    )
    evento = str(evento_impugnacao or '').strip()
    if evento.isdigit():
        texto += f' (evento {evento})'
    protocolo = _fmt_data(data_protocolo)
    if protocolo:
        texto += f' em {protocolo}'

    if tempestivo:
        seguranca = (seguranca_juizo or '').strip().lower()
        if seguranca == 'integral':
            texto += ' e a SEGURANÇA INTEGRAL DO JUÍZO'
        elif seguranca == 'parcial':
            texto += (
                ' e que HOUVE DEPÓSITO PARCIAL, MAS NÃO HOUVE SEGURANÇA '
                'INTEGRAL DO JUÍZO'
            )
        elif seguranca == 'nenhuma':
            texto += ' e que NÃO HOUVE SEGURANÇA DO JUÍZO'

    if com_intimacao is None:
        com_intimacao = bool(tempestivo)
    if com_intimacao:
        texto += f' - {meio_label} - prazo de {prazo_dias} dias.'
    else:
        texto += ' - sem intimação.'

    publicacao = _fmt_data(data_publicacao)
    inicio = _fmt_data(data_inicio)
    decurso = _fmt_data(data_decurso)
    if publicacao or inicio or decurso:
        detalhes = []
        if publicacao:
            detalhes.append(f'Publicação - {publicacao}')
        if inicio:
            detalhes.append(f'início - {inicio}')
        if decurso:
            detalhes.append(f'DECURSO - {decurso}')
        texto += ' ' + '; '.join(detalhes) + '.'
    return texto


def classificar_recurso_inominado(
        *,
        situacao_recurso: str,
        preparo_status: str = '',
        data_protocolo: date | None = None,
        ultimo_dia: date | None = None,
        polo_recorrente: str = '',
        recorrente: str = '',
        recorrentes=None,
) -> dict:
    """Contrato inicial para recurso inominado (Fase 1).

    A integração completa no fluxo de recurso pode usar este dicionário sem
    alterar os modelos existentes.

    Fallback do destinatário da intimação por preparo:
      1. ``recorrentes`` com preparo individual (opção C): intima somente
         quem está irregular;
      2. sem preparo individual e vários nomes (opção B): usa
         "o(s) recorrente(s)";
      3. um único nome (opção A): usa o nome específico.
    """
    situacao = (situacao_recurso or '').strip().lower()
    itens_recorrentes = _normalizar_recorrentes(recorrentes)
    irregulares = [
        item for item in itens_recorrentes
        if item['preparo'] in PREPARO_IRREGULAR
    ]
    tempestivo = None
    if data_protocolo is not None and ultimo_dia is not None:
        tempestivo = data_protocolo <= ultimo_dia
    if tempestivo is False:
        situacao = 'intempestivo'
    elif itens_recorrentes:
        # A situação global é derivada do preparo individual quando
        # informado; assim uma lista com um só irregular já ativa a
        # intimação do recorrente para complementar em 48h.
        if irregulares:
            situacao = 'preparo'
        elif all(item['preparo'] == 'gratuidade'
                 for item in itens_recorrentes):
            situacao = 'gratuidade'
        elif all(item['preparo'] in ('completo', 'gratuidade')
                 for item in itens_recorrentes):
            situacao = 'preparo'
    elif situacao not in ('preparo', 'gratuidade', 'intempestivo'):
        situacao = 'preparo' if preparo_status == 'completo' else ''

    partes_intimar = []
    if situacao == 'intempestivo':
        tempestividade = 'INTEMPESTIVIDADE'
        resultado = 'INTEMPESTIVO'
        # Intempestividade não gera intimação automática.
        polo = ''
        prazo = ''
        acoes = ['juntar']
        observacao_intimacao = ''
    elif situacao in ('preparo', 'gratuidade'):
        tempestividade = 'TEMPESTIVIDADE'
        resultado = 'TEMPESTIVO'
        preparo_irregular = bool(irregulares) or (
            preparo_status in PREPARO_IRREGULAR)
        if preparo_irregular:
            # A parte que recorreu é quem precisa realizar/complementar o
            # preparo, independentemente de intimação.
            if irregulares:
                # Opção C: só os recorrentes irregulares. Se houver um,
                # mantém o nome específico (opção A).
                nomes = [item['nome'] for item in irregulares]
                destinatario = destinatario_recorrentes(nomes)
                partes_intimar = nomes
                polos = {
                    item['polo'] for item in irregulares if item['polo']
                }
                polo = (
                    next(iter(polos)) if len(polos) == 1 else ''
                ) or polo_recorrente or 'autores'
            else:
                # Opção B/A: sem preparo individual, usa os nomes
                # informados (plural se houver mais de um).
                destinatario = destinatario_recorrente(recorrente)
                polo = polo_recorrente or 'autores'
            prazo = '2'
            observacao_intimacao = (
                f'Intime-se {destinatario}, para que, querendo, '
                'REALIZE/COMPLEMENTE O PREPARO RECURSAL em até 48 '
                '(quarenta e oito) horas, conforme o art. 42, § 1º, da '
                'Lei nº 9.099/95: o recorrente deve fazê-lo, '
                'independentemente de intimação, nas 48 horas seguintes à '
                'interposição, sob pena de deserção.'
            )
        else:
            polo = {'autores': 'res', 'res': 'autores'}.get(
                polo_recorrente, 'res')
            prazo = '10'
            observacao_intimacao = (
                'Intime(m)-se o(s) recorrido(s) para que, querendo, '
                'apresente(m) contrarrazões ao Recurso Inominado, no prazo '
                'de 10 dias úteis.'
            )
        acoes = ['juntar', 'intimar']
    else:
        tempestividade = ''
        resultado = ''
        polo = ''
        prazo = ''
        acoes = ['juntar']
        observacao_intimacao = ''

    return {
        'categoria': 'recurso',
        'tipo': 'inominado',
        'situacao': situacao,
        'tempestivo': tempestivo,
        'tempestividade': tempestividade,
        'resultado_tempestividade': resultado,
        'pode_intimar': bool(polo),
        'polo_intimacao': polo,
        'prazo_intimacao': prazo,
        'observacao_intimacao': observacao_intimacao,
        'acoes_fluxo': acoes,
        'preparo_status': preparo_status,
        'preparo_por_recorrente': itens_recorrentes,
        'recorrentes_irregulares': [
            item['nome'] for item in irregulares
        ],
        'partes_intimar': partes_intimar,
    }
