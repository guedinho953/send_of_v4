"""Regras da modalidade CIAP de solicitação de informações sobre cumprimento.

O ofício de encaminhamento inicial (DocumentTemplate antigo) apresenta a
pessoa ao CIAP. Este módulo trata da modalidade de acompanhamento, que
pede informações sobre o efetivo cumprimento da transação penal.
"""
import re
from types import SimpleNamespace


def _limpar_nome(nome):
    nome = re.sub(r'\s+', ' ', str(nome or '')).strip(' .,-;:')
    nome = re.split(
        r'\s+(?:CONFORME|EVENTO|NOS AUTOS|PARA|A FIM|CUJO|CUJA)\b',
        nome,
        flags=re.I,
    )[0]
    return nome.strip(' .,-;:')


def eh_cumprimento_transacao(texto):
    """True quando o despacho pede informações sobre cumprimento da TP."""
    up = (texto or '').upper()
    if 'CUMPRIDOR' in up:
        return True
    return (
        'EFETIVO CUMPRIMENTO' in up
        and ('TRANSACAO PENAL' in up or 'TRANSAÇÃO PENAL' in up)
    )


def extrair_cumpridor(texto):
    """Extrai o nome do cumpridor/beneficiário citado no despacho."""
    bruto = str(texto or '')
    padroes = (
        r'cumpridor\s*\(?a?\)?\s+'
        r'([A-ZÀ-Ú][A-ZÀ-Ú\s]{4,90}?)'
        r'(?=\s*(?:\.|,|;|\n|$|conforme|evento|nos autos|para|a fim))',
        r'benefici[áa]rio\s*\(?a?\)?\s+'
        r'([A-ZÀ-Ú][A-ZÀ-Ú\s]{4,90}?)'
        r'(?=\s*(?:\.|,|;|\n|$|conforme|evento|nos autos|para|a fim))',
        r'autor\s*\(?a?\)?\s+do\s+fato\s+'
        r'([A-ZÀ-Ú][A-ZÀ-Ú\s]{4,90}?)\s+transacionou',
    )
    for padrao in padroes:
        achado = re.search(padrao, bruto, re.I)
        if not achado:
            continue
        nome = _limpar_nome(achado.group(1))
        if len(nome) >= 5:
            return nome
    return ''


def rag_mais_recente(proc):
    """RAG correspondente ao despacho mais recente do processo.

    Em regra, a pendência de ofício nasce do último despacho. Quando a data
    do despacho está preenchida, ela prevalece; caso contrário, usa a data
    de criação da RAG e, por fim, o id.
    """
    from datetime import date, datetime

    from processes.models import RAGExample

    rags = list(
        RAGExample.objects.filter(process=proc, active=True)
    )
    if not rags:
        return None

    def chave(rag):
        data = None
        bruto = (getattr(rag, 'despacho_data', '') or '').strip()
        for fmt in ('%d/%m/%Y', '%d/%m/%y'):
            try:
                data = datetime.strptime(bruto, fmt).date()
                break
            except ValueError:
                continue
        if data is None:
            criado = getattr(rag, 'created_at', None)
            data = criado.date() if criado else date.min
        return (data, getattr(rag, 'created_at', None), rag.id)

    return max(rags, key=chave)


def template_cumprimento():
    """Retorna o modelo de acompanhamento, se instalado."""
    from processes.models import DocumentTemplate

    return (
        DocumentTemplate.objects
        .filter(
            template_type='oficio',
            active=True,
            name__icontains='CIAP',
        )
        .filter(name__icontains='Cumprimento')
        .order_by('id')
        .first()
    )


def _nome_compacto(valor):
    import unicodedata

    valor = unicodedata.normalize('NFKD', str(valor or ''))
    valor = ''.join(c for c in valor if not unicodedata.combining(c))
    return re.sub(r'[^A-Z0-9]+', '', valor.upper())


def parte_por_cumpridor(proc, nome, session=None):
    """Localiza a parte do processo e completa RG/CPF/filiação quando falta.

    Primeiro tenta a Party cadastrada. Se os dados estiverem incompletos,
    consulta a qualificação do evento 1 (TCO/boletim), que é a fonte usada
    pelo fluxo CIAP existente.
    """
    from processes.models import Party

    nome = _limpar_nome(nome)
    if not nome:
        return None

    alvo = _nome_compacto(nome)
    party = None
    for candidata in Party.objects.filter(process=proc):
        compacto = _nome_compacto(candidata.name)
        if compacto and (
            compacto in alvo
            or alvo in compacto
        ):
            party = candidata
            break

    if party is None:
        party = Party.objects.filter(
            process=proc, name__icontains=nome[:30]
        ).first()

    dados = {
        'name': party.name if party else nome,
        'address': getattr(party, 'address', '') or '',
        'email': getattr(party, 'email', '') or '',
        'phone': getattr(party, 'phone', '') or '',
        'cpf_cnpj': getattr(party, 'cpf_cnpj', '') or '',
        'rg': getattr(party, 'rg', '') or '',
        'nome_pai': getattr(party, 'nome_pai', '') or '',
        'nome_mae': getattr(party, 'nome_mae', '') or '',
    }

    faltando = not (
        dados['cpf_cnpj']
        and dados['rg']
        and dados['nome_pai']
        and dados['nome_mae']
    )
    if faltando and session is not None:
        try:
            from expedir_rapido import _extrair_qualificacao_evento1

            q = _extrair_qualificacao_evento1(
                session, proc, dados['name']
            ) or {}
            for chave in ('cpf_cnpj', 'rg', 'nome_pai', 'nome_mae'):
                if not dados[chave]:
                    dados[chave] = (
                        q.get('cpf', '') if chave == 'cpf_cnpj'
                        else q.get(chave, '') or ''
                    )
        except Exception:
            pass

    return SimpleNamespace(**dados)
