"""Cálculo do preparo de Recurso Inominado — TJBA/Juizados (2026).

Fonte:
- Tabela de Custas TJBA 2026 (Decreto Judiciário nº 1075/2025), item I e
  item VI, "c" (Recurso Inominado, código 40013).
- Lei Estadual nº 12.373/2011, alterada pela Lei Estadual nº 14.806/2024.
- Orientação COFIS/TJBA: no Recurso Inominado são devidos dois DAJEs:
  um do recurso (item VI "c") e outro das custas do processo (item I,
  calculadas sobre o valor da causa).

Regra da nota I-12: as taxas devidas por cada recorrente são as do item
VI "c" e as do item I, ressalvada a gratuidade da Justiça.
"""
import re
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

CENTAVO = Decimal('0.01')


@dataclass(frozen=True)
class FaixaCustas:
    limite_inferior: Decimal
    limite_superior: Decimal | None
    valor: Decimal
    codigo: str

    def contem(self, valor: Decimal) -> bool:
        if valor < self.limite_inferior:
            return False
        return self.limite_superior is None or valor <= self.limite_superior


FAIXAS_ITEM_I = (
    FaixaCustas(Decimal('0'), Decimal('1500.00'), Decimal('211.02'), '32069'),
    FaixaCustas(Decimal('1500.01'), Decimal('2500.00'), Decimal('363.98'), '32077'),
    FaixaCustas(Decimal('2500.01'), Decimal('4000.00'), Decimal('567.78'), '32085'),
    FaixaCustas(Decimal('4000.01'), Decimal('6000.00'), Decimal('844.40'), '32090'),
    FaixaCustas(Decimal('6000.01'), Decimal('8000.00'), Decimal('1091.94'), '32093'),
    FaixaCustas(Decimal('8000.01'), Decimal('11000.00'), Decimal('1310.32'), '32100'),
    FaixaCustas(Decimal('11000.01'), Decimal('15000.00'), Decimal('1601.54'), '32107'),
    FaixaCustas(Decimal('15000.01'), Decimal('19000.00'), Decimal('1892.70'), '32110'),
    FaixaCustas(Decimal('19000.01'), Decimal('23000.00'), Decimal('2183.88'), '32115'),
    FaixaCustas(Decimal('23000.01'), Decimal('28000.00'), Decimal('2475.06'), '32120'),
    FaixaCustas(Decimal('28000.01'), Decimal('35000.00'), Decimal('2728.22'), '32123'),
    FaixaCustas(Decimal('35000.01'), Decimal('45000.00'), Decimal('3288.56'), '32127'),
    FaixaCustas(Decimal('45000.01'), Decimal('60000.00'), Decimal('3737.94'), '32131'),
    FaixaCustas(Decimal('60000.01'), Decimal('70000.00'), Decimal('4393.16'), '32136'),
    FaixaCustas(Decimal('70000.01'), Decimal('90000.00'), Decimal('5583.30'), '32140'),
    FaixaCustas(Decimal('90000.01'), Decimal('120000.00'), Decimal('6784.46'), '32148'),
    FaixaCustas(Decimal('120000.01'), Decimal('160000.00'), Decimal('8296.52'), '32158'),
    FaixaCustas(Decimal('160000.01'), Decimal('210000.00'), Decimal('9227.06'), '32162'),
    FaixaCustas(Decimal('210000.01'), Decimal('260000.00'), Decimal('10555.62'), '32166'),
    FaixaCustas(Decimal('260000.01'), Decimal('350000.00'), Decimal('13558.50'), '32170'),
    FaixaCustas(Decimal('350000.01'), Decimal('450000.00'), Decimal('16378.34'), '32180'),
    FaixaCustas(Decimal('450000.01'), Decimal('550000.00'), Decimal('17361.06'), '32185'),
    FaixaCustas(Decimal('550000.01'), Decimal('650000.00'), Decimal('18402.72'), '32230'),
    FaixaCustas(Decimal('650000.01'), None, Decimal('19506.88'), '32222'),
)

RECURSO_INOMINADO = Decimal('616.30')
CODIGO_RECURSO_INOMINADO = '40013'
ANO_TABELA = 2026
VIGENCIA_TABELA = '01/01/2026'


def _moeda(valor: Decimal) -> Decimal:
    return valor.quantize(CENTAVO, rounding=ROUND_HALF_UP)


def faixa_por_valor_causa(valor_causa: Decimal) -> FaixaCustas:
    for faixa in FAIXAS_ITEM_I:
        if faixa.contem(valor_causa):
            return faixa
    raise ValueError('Valor da causa fora das faixas da Tabela I.')


def _descricao_faixa(faixa: FaixaCustas) -> str:
    if faixa.limite_superior is None:
        return f'A partir de {formatar_brl(faixa.limite_inferior)}'
    if faixa.limite_inferior == 0:
        return f'Até {formatar_brl(faixa.limite_superior)}'
    return (
        f'De {formatar_brl(faixa.limite_inferior)} '
        f'a {formatar_brl(faixa.limite_superior)}'
    )


def calcular_preparo_recurso_inominado(
        valor_causa: Decimal, gratuidade: bool = False) -> dict:
    """Calcula os dois DAJEs do preparo do Recurso Inominado.

    Retorna valores em Decimal e também formatados para exibição.
    """
    valor_causa = _moeda(Decimal(valor_causa))
    if valor_causa <= 0:
        raise ValueError('O valor da causa deve ser maior que zero.')

    if gratuidade:
        return {
            'valor_causa': valor_causa,
            'gratuidade': True,
            'custas_processo': Decimal('0.00'),
            'codigo_custas': '',
            'faixa': 'Gratuidade da Justiça',
            'recurso': Decimal('0.00'),
            'codigo_recurso': '',
            'total': Decimal('0.00'),
            'dois_dajes': False,
            'observacao': (
                'Beneficiário da gratuidade da Justiça: não há preparo '
                'a recolher, ressalvada a revogação do benefício.'
            ),
        }

    faixa = faixa_por_valor_causa(valor_causa)
    custas = _moeda(faixa.valor)
    recurso = _moeda(RECURSO_INOMINADO)
    total = _moeda(custas + recurso)
    return {
        'valor_causa': valor_causa,
        'gratuidade': False,
        'custas_processo': custas,
        'codigo_custas': faixa.codigo,
        'faixa': _descricao_faixa(faixa),
        'recurso': recurso,
        'codigo_recurso': CODIGO_RECURSO_INOMINADO,
        'total': total,
        'dois_dajes': True,
        'observacao': (
            'Emitir dois DAJEs: um do Recurso Inominado (item VI "c") '
            'e outro das custas do processo (item I), calculadas sobre '
            'o valor da causa.'
        ),
    }


def formatar_brl(valor: Decimal) -> str:
    valor = _moeda(Decimal(valor))
    return f'R$ {valor:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


ITEM_V_INCIDENTES = Decimal('421.22')
CODIGO_ITEM_V = '49050'



ATOS_DESPESAS = {
    # Mais comuns nos Juizados Especiais.
    'mandado': {
        'nome': 'Mandado/citação/intimação/notificação/entrega de ofício — por oficial de justiça',
        'valor': Decimal('158.06'), 'codigo': '41018', 'grupo': 'juizado',
        'observacao': (
            'Conta uma vez por mandado assinado. Solicitação, expedição '
            'e devolução são etapas do mesmo mandado.'
        ),
    },
    'ar': {
        'nome': 'Citação/intimação por via postal (AR)',
        'valor': Decimal('19.84'), 'codigo': '91135', 'grupo': 'juizado',
        'observacao': (
            'Conta uma vez por AR expedido, somente para citação/intimação '
            'por via postal. Eletrônica/DJEN ou entrega interna não conta.'
        ),
    },
    'penhora': {
        'nome': 'Auto de penhora (incluída a avaliação)',
        'valor': Decimal('357.56'), 'codigo': '43015', 'grupo': 'juizado',
        'observacao': (
            'Auto de penhora por mandado. Penhora/bloqueio online '
            '(SISBAJUD etc.) não é cobrado aqui.'
        ),
    },
    'avaliacao': {
        'nome': 'Avaliação judicial por mandado',
        'valor': Decimal('238.38'), 'codigo': '39060', 'grupo': 'juizado',
    },
    'calculo': {
        'nome': 'Cálculo judicial',
        'valor': Decimal('468.06'), 'codigo': '91145', 'grupo': 'juizado',
    },
    'pesquisa': {
        'nome': 'Pesquisa/restrição (SISBAJUD, RENAJUD, INFOJUD etc.)',
        'valor': Decimal('32.86'), 'codigo': '91100', 'grupo': 'juizado',
        'observacao': (
            'Item XIII: R$ 32,86 por consulta em cada sistema. Inclui '
            'cancelamento e reiterações automáticas. Não é auto de penhora.'
        ),
    },
    'desarquivamento': {
        'nome': 'Desarquivamento de processo',
        'valor': Decimal('66.12'), 'codigo': '40050', 'grupo': 'juizado',
    },
    'carta_precatoria': {
        'nome': 'Carta precatória/de ordem/rogatória',
        'valor': Decimal('233.98'), 'codigo': '37015', 'grupo': 'juizado',
    },
    'alvara': {
        'nome': 'Alvará/carta de sentença/arrematação/adjudicação',
        'valor': Decimal('47.72'), 'codigo': '91130', 'grupo': 'juizado',
    },
    'edital': {
        'nome': 'Publicação de edital no Diário da Justiça',
        'valor': Decimal('48.12'), 'codigo': '91140', 'grupo': 'juizado',
    },
    'restauracao': {
        'nome': 'Restauração de autos',
        'valor': Decimal('273.04'), 'codigo': '39049', 'grupo': 'juizado',
    },
    # Demais hipóteses da Tabela I.
    'arresto': {
        'nome': 'Arresto/sequestro/despejo/busca e apreensão etc. por mandado',
        'valor': Decimal('238.38'), 'codigo': '42015', 'grupo': 'outros',
    },
    'copia_audiencia': {
        'nome': 'Cópia digital de audiência/sessão',
        'valor': Decimal('46.72'), 'codigo': '91110', 'grupo': 'outros',
    },
    'transcricao': {
        'nome': 'Transcrição de declaração de audiência',
        'valor': Decimal('46.72'), 'codigo': '91115', 'grupo': 'outros',
    },
    'copia_digital': {
        'nome': 'Cópia digital de processo eletrônico',
        'valor': Decimal('15.56'), 'codigo': '91120', 'grupo': 'outros',
    },
    'copia_reprografica': {
        'nome': 'Cópia reprográfica/digital de processo físico (por página)',
        'valor': Decimal('6.18'), 'codigo': '91125', 'grupo': 'outros',
    },
    'cejusc': {
        'nome': 'Audiência de conciliação/mediação no CEJUSC',
        'valor': Decimal('156.68'), 'codigo': '91150', 'grupo': 'outros',
    },
    'registro_cessao': {
        'nome': 'Registro de cessão de crédito em precatório',
        'valor': Decimal('421.22'), 'codigo': '91155', 'grupo': 'outros',
    },
    'cvld': {
        'nome': 'Certidão de valor líquido disponível em precatório (CVLD)',
        'valor': Decimal('118.78'), 'codigo': '47030', 'grupo': 'outros',
    },
    'certidao_objeto_pe': {
        'nome': 'Certidão de objeto e pé / teor de decisão',
        'valor': Decimal('23.82'), 'codigo': '47040', 'grupo': 'outros',
        'observacao': (
            'Rara em recurso; costuma aparecer no início de ações criminais.'
        ),
    },
    'acao_penal': {
        'nome': 'Ação penal',
        'valor': Decimal('421.22'), 'codigo': '39012', 'grupo': 'outros',
    },
    'litisconsorcio': {
        'nome': 'Litisconsórcio ativo voluntário (parte excedente)',
        'valor': Decimal('36.68'), 'codigo': '49033', 'grupo': 'outros',
    },
    'incidentes': {
        'nome': 'Incidente processual/impugnação em geral',
        'valor': Decimal('421.22'), 'codigo': '49050', 'grupo': 'outros',
    },
}





def calcular_despesas_atos(quantidades=None, outras=Decimal('0.00')):
    """Calcula despesas por atos processuais, uma linha por ato."""
    quantidades = quantidades or {}
    componentes = []
    for chave, ato in ATOS_DESPESAS.items():
        try:
            qtd = int(quantidades.get(chave) or 0)
        except (TypeError, ValueError):
            qtd = 0
        if qtd <= 0:
            continue
        componentes.append(_componente(
            f'{ato["nome"]} (x{qtd})',
            f'{qtd} x {formatar_brl(ato["valor"])}',
            ato['valor'] * qtd,
            ato['codigo'],
        ))
    if outras and Decimal(outras) > 0:
        componentes.append(_componente(
            'Porte de remessa e retorno / outras despesas do recurso',
            'Valor informado — processo físico/Correios',
            Decimal(outras),
            '',
            'Este campo é típico de recurso em processo físico; '
            'confira as tarifas dos Correios.',
        ))
    return componentes


def _componente(nome, base, valor, codigo, observacao=''):
    return {
        'nome': nome,
        'base': base,
        'valor': _moeda(valor),
        'codigo': codigo,
        'observacao': observacao,
    }


def _componentes_recurso_inominado(faixa, rotulo='Recurso Inominado'):
    """Separa os dois DAJEs para permitir conferência individual."""
    return [
        _componente(
            f'{rotulo} — custas do processo',
            f'Item I ({_descricao_faixa(faixa)})',
            faixa.valor,
            faixa.codigo,
            'Custas do processo calculadas sobre o valor da causa.',
        ),
        _componente(
            f'{rotulo} — taxa do recurso',
            'Item VI "c" — taxa fixa',
            RECURSO_INOMINADO,
            CODIGO_RECURSO_INOMINADO,
            'Taxa do Recurso Inominado, além das custas do processo.',
        ),
    ]


def simular_custas_fases(
        valor_causa: Decimal, *,
        recurso: bool = False,
        embargos: bool = False,
        tipo_embargos: str = 'judicial',
        resultado_embargos: str = '',
        recurso_embargos: bool = False,
        execucao: bool = False,
        gratuidade: bool = False,
        custas_processo: bool = False,
        ausencia_autor: bool = False,
        atos=None,
        outras_despesas=Decimal('0.00')) -> dict:
    """Simula custas por fases processuais dos Juizados.

    A base legal é a Tabela I/2026 e as notas I-12 a I-15.
    """
    valor_causa = _moeda(Decimal(valor_causa))
    if valor_causa <= 0:
        raise ValueError('O valor da causa deve ser maior que zero.')

    componentes = []
    if gratuidade:
        return {
            'valor_causa': valor_causa,
            'gratuidade': True,
            'componentes': [],
            'total': Decimal('0.00'),
            'observacao': 'Gratuidade da Justiça: sem preparo a recolher.',
        }

    faixa = faixa_por_valor_causa(valor_causa)
    item_i_adicionado = False
    nota_ausencia = (
        'Nota I-15: extinção pela ausência injustificada do autor a '
        'audiência — devidas todas as taxas do processo, ressalvada a '
        'gratuidade da Justiça ou dispensa das custas.'
    )

    if recurso:
        componentes.extend(_componentes_recurso_inominado(faixa))
        item_i_adicionado = True


    if embargos:
        if resultado_embargos == 'improcedente':
            if tipo_embargos == 'extrajudicial':
                componentes.append(_componente(
                    'Embargos à execução — improcedentes',
                    f'Item I ({_descricao_faixa(faixa)})',
                    faixa.valor,
                    faixa.codigo,
                    'Embargos à execução de título extrajudicial: '
                    'custas calculadas pelo item I.',
                ))
                item_i_adicionado = True
            else:
                componentes.append(_componente(
                    'Embargos à execução — improcedentes',
                    'Item V — incidentes processuais',
                    ITEM_V_INCIDENTES,
                    CODIGO_ITEM_V,
                    'Nota I-13: julgados improcedentes, item V.',
                ))
        elif resultado_embargos == 'parcial':
            componentes.append(_componente(
                'Embargos à execução — parcialmente procedentes',
                'Item V — incidentes processuais',
                ITEM_V_INCIDENTES,
                CODIGO_ITEM_V,
                'Conferir no caso concreto a fração de improcedência.',
            ))
        else:
            componentes.append(_componente(
                'Embargos à execução',
                'Sem taxa própria',
                Decimal('0.00'),
                '',
                'Nota I-13: não são devidas taxas dos embargos do '
                'executado quando não julgados improcedentes.',
            ))

    if recurso_embargos:
        componentes.extend(_componentes_recurso_inominado(
            faixa, 'Recurso contra a decisão dos embargos'))
        componentes[-2]['observacao'] = (
            'Nota I-14: além das taxas dos embargos, cabem as do recurso.'
        )
        componentes[-1]['observacao'] = (
            'Nota I-14: além das taxas dos embargos, cabem as do recurso.'
        )
        item_i_adicionado = True

    if (custas_processo or ausencia_autor) and not item_i_adicionado:
        componentes.append(_componente(
            'Custas do processo (item I)',
            f'Item I ({_descricao_faixa(faixa)})',
            faixa.valor,
            faixa.codigo,
            'Custas iniciais calculadas sobre o valor da causa.',
        ))

    if ausencia_autor:
        for componente in componentes:
            if componente['codigo'] == faixa.codigo:
                observacao = componente.get('observacao') or ''
                if nota_ausencia not in observacao:
                    componente['observacao'] = (
                        f'{observacao} {nota_ausencia}'.strip()
                    )

    if execucao:
        componentes.append(_componente(
            'Execução/cumprimento após o recurso',
            'Sem nova taxa inicial automática',
            Decimal('0.00'),
            '',
            'Atos específicos de execução (penhora, avaliação etc.) são '
            'cobrados conforme a Tabela I, se praticados.',
        ))

    componentes.extend(calcular_despesas_atos(atos, outras_despesas))

    total = _moeda(sum((c['valor'] for c in componentes), Decimal('0.00')))
    return {
        'valor_causa': valor_causa,
        'gratuidade': False,
        'componentes': componentes,
        'total': total,
        'observacao': (
            'Prévia calculada pelos itens I, V e VI "c" da Tabela 2026. '
            'Confira a situação processual e a gratuidade antes de emitir '
            'os DAJEs.'
        ),
    }


def _eventos_sem_ar(expedidos, ars):
    """Relaciona cada AR à expedição anterior mais próxima.

    Sobram como pendentes as citações/intimações expedidas sem AR
    correspondente. Elas não são cobradas automaticamente; servem apenas
    de alerta para conferência manual.
    """
    def _numero(valor):
        try:
            return int(str(valor))
        except (TypeError, ValueError):
            return None

    pendentes = sorted(
        n for n in (_numero(e) for e in expedidos) if n is not None
    )
    ars_ordenados = sorted(
        n for n in (_numero(a) for a in ars) if n is not None
    )
    for ar in ars_ordenados:
        anteriores = [e for e in pendentes if e < ar]
        if anteriores:
            pendentes.remove(max(anteriores))
    return [str(n) for n in pendentes]


def detectar_fases_processo(process):
    """Sugere fases de custas a partir das movimentações locais do processo."""
    movimentos = list(process.movements.all())
    textos = [
        ' '.join(filter(None, [
            m.act_description or '', m.act_normalized or '',
            m.observation or '',
        ])).upper()
        for m in movimentos
    ]
    texto = ' '.join(textos)
    recurso = any(
        'RECURSO INOMINADO' in t
        and 'INTIMA' not in t
        and 'DISPONIBILIZ' not in t
        for t in textos
    )
    embargos = any(
        'EMBARGOS' in t and 'DECLARA' not in t for t in textos
    )
    execucao = any(
        'EXECUCAO' in t or 'CUMPRIMENTO DE SENTENCA' in t for t in textos
    )
    ausencia_autor = any(
        ('AUSENCIA' in t or 'AUSÊNCIA' in t)
        and ('AUDIENCIA' in t or 'AUDIÊNCIA' in t)
        and ('AUTOR' in t or 'PROMOVENTE' in t)
        for t in textos
    )
    atos = {
        'mandado': 0,
        'ar': 0,
        'penhora': 0,
        'avaliacao': 0,
        'calculo': 0,
        'pesquisa': 0,
        'desarquivamento': 0,
        'carta_precatoria': 0,
        'alvara': 0,
        'edital': 0,
        'restauracao': 0,
        'arresto': 0,
        'cejusc': 0,
        'registro_cessao': 0,
        'cvld': 0,
    }
    ar_juntado = 0
    ar_expedido = 0
    penhora_online_ordenada = 0
    penhora_online_realizada = 0
    eventos_ar = []
    eventos_expedidos = []
    eventos_recurso = []
    eventos_decisao_embargos = []
    for mov in movimentos:
        t = ' '.join(filter(None, [
            mov.act_description or '', mov.act_normalized or '',
            mov.observation or '',
        ])).upper()
        # AR: conta uma vez por aviso efetivamente juntado/expedido.
        # Não conta "remetidos os autos para verificar retorno de AR",
        # nem a expedição e o recebimento como dois atos.
        if 'JUNTADA DE AR' in t:
            if (
                'VERIFICAR RETORNO' not in t
                and 'REMETIDOS OS AUTOS' not in t
            ):
                ar_juntado += 1
                eventos_ar.append(mov.event_number)
        elif 'AR EXPEDIDO' in t or 'AVISO DE RECEBIMENTO EXPEDIDO' in t:
            ar_expedido += 1
            eventos_ar.append(mov.event_number)

        # Expedições de citação/intimação. As que não tiverem AR
        # correspondente viram apenas alerta de conferência manual.
        if (
            (
                'CITAÇÃO' in t or 'CITACAO' in t
                or 'INTIMAÇÃO' in t or 'INTIMACAO' in t
            )
            and ('EXPEDIDO' in t or 'EXPEDIDA' in t)
            and not re.match(r'^\s*\d*\s*JUNTADA', t)
        ):
            eventos_expedidos.append(mov.event_number)

        if (
            'RECURSO INOMINADO' in t
            and 'INTIMA' not in t
            and 'DISPONIBILIZ' not in t
        ):
            eventos_recurso.append(mov.event_number)

        if (
            'EMBARGOS' in t and 'DECLARA' not in t
            and any(chave in t for chave in (
                'JULGAD', 'PROCEDENTE', 'IMPROCEDENTE',
                'ACOLHID', 'REJEITAD', 'HOMOLOG',
            ))
        ):
            eventos_decisao_embargos.append(mov.event_number)

        # Mandado: conta somente o mandado assinado. Solicitação,
        # expedição pendente, entrega à central e devolução são etapas
        # do mesmo mandado e não geram cobrança separada.
        if 'MANDADO ASSINADO' in t:
            atos['mandado'] += 1
        # Penhora online não é auto de penhora por mandado: entra como
        # pesquisa/restrição no item XIII. Ordenada + realizada do mesmo
        # bloqueio contam uma única consulta.
        if 'PENHORA ONLINE' in t or 'BLOQUEIO ONLINE' in t:
            if 'ORDENADA' in t:
                penhora_online_ordenada += 1
            elif 'REALIZADA' in t:
                penhora_online_realizada += 1
        elif 'PENHORA' in t:
            atos['penhora'] += 1

        if 'AVALIA' in t:
            atos['avaliacao'] += 1
        if 'CALCULO' in t or 'CÁLCULO' in t:
            atos['calculo'] += 1

        sistemas = [
            nome for nome in (
                'SISBAJUD', 'RENAJUD', 'INFOJUD', 'SERASAJUD',
            )
            if nome in t
        ]
        if sistemas:
            atos['pesquisa'] += len(sistemas)
        elif (
            'PESQUISA' in t or 'RESTRICAO' in t or 'RESTRIÇÃO' in t
        ):
            atos['pesquisa'] += 1

        if 'DESARQUIV' in t:
            atos['desarquivamento'] += 1
        if 'PRECATORIA' in t or 'PRECATÓRIA' in t:
            atos['carta_precatoria'] += 1
        if (
            'ALVARÁ EXPEDIDO' in t or 'ALVARA EXPEDIDO' in t
            or 'JUNTADA DE ALVARÁ' in t or 'JUNTADA DE ALVARA' in t
        ):
            atos['alvara'] += 1
        if 'EDITAL' in t:
            atos['edital'] += 1
        if 'RESTAURA' in t:
            atos['restauracao'] += 1
        if (
            'ARRESTO' in t or 'SEQUESTRO' in t
            or 'BUSCA E APREENSAO' in t or 'BUSCA E APREENSÃO' in t
        ):
            atos['arresto'] += 1
        if 'CEJUSC' in t:
            atos['cejusc'] += 1
        if 'CESSAO DE CREDITO' in t or 'CESSÃO DE CRÉDITO' in t:
            atos['registro_cessao'] += 1
        if 'CVLD' in t:
            atos['cvld'] += 1
    atos['ar'] = ar_juntado or ar_expedido
    atos['pesquisa'] += (
        penhora_online_ordenada or penhora_online_realizada
    )
    eventos_sem_ar = _eventos_sem_ar(eventos_expedidos, eventos_ar)
    recurso_embargos = False
    try:
        recurso_embargos = bool(
            eventos_recurso
            and eventos_decisao_embargos
            and max(map(int, eventos_recurso))
            > max(map(int, eventos_decisao_embargos))
        )
    except (TypeError, ValueError):
        recurso_embargos = False
    resultado = ''
    for t in textos:
        if 'EMBARGOS' not in t or 'DECLARA' in t:
            continue
        if 'IMPROCEDENTE' in t:
            resultado = 'improcedente'
        elif 'PARCIAL' in t:
            resultado = 'parcial'
        elif 'PROCEDENTE' in t:
            resultado = 'procedente'
    return {
        'processo': process.number,
        'valor_causa': process.value,
        'recurso': recurso,
        'embargos': embargos,
        'execucao': execucao,
        'ausencia_autor': ausencia_autor,
        'eventos_sem_ar': eventos_sem_ar,
        'ar_sem_retorno': len(eventos_sem_ar),
        'resultado_embargos': resultado,
        'recurso_embargos': recurso_embargos,
        'gratuidade': 'GRATUIDADE' in texto or 'JUSTICA GRATUITA' in texto,
        'atos': atos,
    }
