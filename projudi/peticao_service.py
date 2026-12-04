"""Leitura da fila de petições (JuntadaPeticao) e classificação de prazos.

A fila fica em:
    https://projudi.tjba.jus.br/projudi/listagens/JuntadaPeticao

Tipos relevantes para certidão:
  - Recurso Inominado ......................... 10 dias úteis
  - Contrarrazões ao Recurso Inominado ........ 10 dias úteis
  - Impugnação/Cumprimento de Sentença ........ 15 dias úteis
  - Impugnação/Decurso do prazo da Penhora .... 15 dias úteis
"""
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup
from django.core.cache import cache

from projudi.cumprimento_service import CumprimentoService
from projudi.services import ProjudiService

BASE_URL = 'https://projudi.tjba.jus.br/projudi/'
URL_PETICOES = urljoin(BASE_URL, 'listagens/JuntadaPeticao')

TIPOS = {
    'decurso_pagamento': {
        'label': 'Decurso do Prazo de Pagamento Voluntário',
        'dias': 15,
        'descricao': (
            'Procura o despacho que determinou o pagamento em 15 dias e '
            'localiza automaticamente a intimação do executado.'
        ),
    },
    'decurso_debito_remanescente': {
        'label': 'Decurso do Prazo para Pagamento de Débito Remanescente',
        'dias': 15,
        'descricao': (
            'Certifica o decurso do prazo de 15 dias para pagamento do '
            'débito remanescente, com despacho, intimação e publicação.'
        ),
    },
    'recurso_inominado': {
        'label': 'Recurso Inominado',
        'dias': 10,
        'descricao': (
            'Certifica tempestividade, preparo/gratuidade e a intimação '
            'da sentença ao recorrente.'
        ),
    },
    'contrarrazoes': {
        'label': 'Contrarrazões ao Recurso Inominado (legado)',
        'dias': 10,
        'descricao': (
            'Certifica o prazo de 10 dias para apresentação de '
            'contrarrazões.'
        ),
    },
    'tempestividade_contrarrazoes': {
        'label': 'Tempestividade das Contrarrazões',
        'dias': 10,
        'descricao': (
            'Certifica se as contrarrazões ao recurso inominado foram '
            'apresentadas dentro do prazo.'
        ),
    },
    'decurso_contrarrazoes': {
        'label': 'Decurso do Prazo para as Contrarrazões',
        'dias': 10,
        'descricao': (
            'Certifica o decurso do prazo para contrarrazões ao recurso '
            'inominado.'
        ),
    },
    'impugnacao_cumprimento': {
        'label': 'Impugnação/Cumprimento de Sentença',
        'dias': 15,
        'descricao': (
            'Certifica o prazo de 15 dias de impugnação/cumprimento de '
            'sentença.'
        ),
    },
    'impugnacao_penhora': {
        'label': 'Impugnação/Decurso do Prazo da Penhora',
        'dias': 15,
        'descricao': (
            'Certifica o prazo de 15 dias para impugnação ou decurso do '
            'prazo da penhora.'
        ),
    },
    'impugnacao_embargos_execucao': {
        'label': 'Impugnação/Embargos à Execução',
        'dias': 15,
        'descricao': (
            'Certifica o prazo de 15 dias para impugnação ou embargos à '
            'execução.'
        ),
    },
    'tempestividade_embargos_execucao': {
        'label': 'Tempestividade dos Embargos à Execução',
        'dias': 15,
        'descricao': (
            'Certifica a tempestividade dos embargos e a segurança do juízo.'
        ),
    },
    'intempestividade_embargos_execucao': {
        'label': 'Intempestividade dos Embargos à Execução',
        'dias': 15,
        'descricao': (
            'Certifica a intempestividade dos embargos à execução.'
        ),
    },
    'decurso_manifestacao_adjudicacao': {
        'label': 'Decurso de Manifestação sobre Adjudicação',
        'dias': 5,
        'descricao': (
            'Certifica o decurso do prazo de 5 dias para manifestação '
            'sobre o pedido de adjudicação.'
        ),
    },
    'decurso_cumprimento_liminar': {
        'label': 'Decurso de Prazo para Cumprimento de Liminar',
        'dias': 5,
        'descricao': (
            'Certifica o decurso do prazo de 5 dias para cumprimento '
            'da decisão liminar.'
        ),
    },
}

# A fila de petições mantém os modelos que já existiam. O modelo de
# embargos à execução é específico da fila de movimentações.
TIPOS_PETICAO = {
    chave: info for chave, info in TIPOS.items()
    if chave not in {
        'impugnacao_embargos_execucao',
        'decurso_manifestacao_adjudicacao',
        'decurso_cumprimento_liminar',
        'contrarrazoes',
    }
}

# Tipos que fazem sentido na fila de movimentações (não são petições).
TIPOS_MOVIMENTACAO = {
    chave: TIPOS[chave]
    for chave in (
        'decurso_pagamento',
        'decurso_debito_remanescente',
        'impugnacao_cumprimento',
        'impugnacao_penhora',
        'impugnacao_embargos_execucao',
        'tempestividade_embargos_execucao',
        'intempestividade_embargos_execucao',
        'decurso_manifestacao_adjudicacao',
        'decurso_cumprimento_liminar',
        'recurso_inominado',
        'tempestividade_contrarrazoes',
        'decurso_contrarrazoes',
    )
}

# Agrupamento visual por finalidade.
GRUPOS_TIPOS = {
    'Recurso': (
        'recurso_inominado',
        'tempestividade_contrarrazoes',
        'decurso_contrarrazoes',
    ),
    'Execução': (
        'impugnacao_cumprimento',
        'impugnacao_penhora',
        'impugnacao_embargos_execucao',
        'tempestividade_embargos_execucao',
        'intempestividade_embargos_execucao',
    ),
    'Pagamento / Decurso': (
        'decurso_pagamento',
        'decurso_debito_remanescente',
    ),
    'Liminar': (
        'decurso_cumprimento_liminar',
    ),
    'Adjudicação': (
        'decurso_manifestacao_adjudicacao',
    ),
}


def _norm(texto):
    import unicodedata
    texto = unicodedata.normalize('NFKD', str(texto or ''))
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', texto).strip().upper()


def classificar_peticao(texto):
    """Retorna a chave de TIPOS ou None."""
    alvo = _norm(texto)

    if 'RECURSO INOMINADO' in alvo:
        return 'recurso_inominado'
    if 'CONTRARRAZOES' in alvo or 'CONTRARRAZAO' in alvo:
        return 'tempestividade_contrarrazoes'

    tem_impugnacao = 'IMPUGNACAO' in alvo
    tem_penhora = 'PENHORA' in alvo or 'DECURSO' in alvo
    tem_cumprimento = 'CUMPRIMENTO DE SENTENCA' in alvo or 'CUMPRIMENTO' in alvo

    if tem_impugnacao and tem_penhora:
        return 'impugnacao_penhora'
    if tem_impugnacao or tem_cumprimento:
        return 'impugnacao_cumprimento'
    return None


def _texto_linha(tr):
    """Texto da própria linha, sem o conteúdo de tabelas aninhadas."""
    partes = []
    for td in tr.find_all('td', recursive=False):
        clone = BeautifulSoup(str(td), 'html.parser')
        for nested in clone.find_all('table'):
            nested.decompose()
        partes.append(clone.get_text(' ', strip=True))
    return ' '.join(partes)


def _parse_data(texto):
    m = re.search(r'(\d{1,2})/(\d{1,2})/(\d{2,4})', texto or '')
    if not m:
        return None
    dia, mes, ano = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if ano < 100:
        ano += 2000
    try:
        return date(ano, mes, dia)
    except ValueError:
        return None


def _classificar_documento(nome):
    """Classifica o anexo da linha para exibição na fila."""
    up = _norm(nome)
    if any(k in up for k in (
        'GUIA', 'COMPROVANTE', 'CUSTAS', 'DAJE', 'PIX',
        'DEPOSITO', 'DEPÓSITO', 'SEGURO',
    )):
        return 'preparo'
    if 'RECURSO INOMINADO' in up or 'PETICAO' in up:
        return 'peticao'
    return 'anexo'


def _nome_documento(texto):
    """Tenta extrair um nome próprio do nome do arquivo da petição."""
    texto = re.sub(r'\s+', ' ', texto or '')
    # Padrões comuns: "... - LUCIMAR LIMA CORREIA TEIXEIRA.pdf"
    m = re.search(
        r'[-–]\s*([A-ZÀ-Ú][A-ZÀ-Ú\s]{5,}?)(?:\.pdf|\.PDF|$)',
        texto,
    )
    if m:
        nome = m.group(1).strip()
        if not any(k in _norm(nome) for k in (
                'RECURSO', 'PETICAO', 'IMPUGNACAO', 'CUMPRIMENTO',
                'PENHORA', 'CONTRARRAZOES', 'COMPROVANTE', 'GUIA')):
            return nome.title()
    return ''


def _limpar_nome_parte(nome):
    """Remove o sufixo de processos distribuídos do cabeçalho."""
    return re.split(
        r'Processo\(s\)\s*Distribu', nome or '', flags=re.I
    )[0].strip(' .,-')


def _extrair_recorrente_texto(texto):
    """Extrai o recorrente do cabeçalho da petição de recurso.

    Aceita as formas mais comuns:
      - "FULANO, já qualificado nos autos...";
      - "FULANO, inscrito no CNPJ..., qualificado no polo passivo...";
      - "FULANO, por seu advogado..., vem interpor recurso";
      - "RECORRENTE: FULANO".
    """
    if not texto:
        return ''
    trecho = texto[:8000]
    corte = re.search(r'RAZ[ÕO]ES\s+DO\s+RECURSO', trecho, re.I)
    if corte:
        trecho = trecho[:corte.start()]

    padroes = (
        # Nome no início da linha seguido de qualificação/inscrição.
        r'^\s*([A-ZÀ-Ú0-9][A-ZÀ-Ú0-9\.\-&/ \t]{3,120}?),'
        r'\s*(?:(?:já\s+)?(?:devidamente\s+)?qualificad[oa]'
        r'|inscrit[oa]|nos\s+autos'
        r'|por\s+(?:seu|sua)\s+advogad[oa])',
        # Nome seguido de "por seu/sua advogado".
        r'^\s*([A-ZÀ-Ú0-9][A-ZÀ-Ú0-9\.\-&/ \t]{3,120}?)'
        r'\s+por\s+(?:seu|sua)\s+advogad[oa]',
        # Cabeçalho das razões.
        r'RECORRENTE\s*:?\s*'
        r'([A-ZÀ-Ú0-9][A-ZÀ-Ú0-9\.\-&/ \t]{3,100}?)'
        r'(?:\n|,|\.\s)',
    )
    for padrao in padroes:
        m = re.search(padrao, trecho, re.M)
        if not m:
            continue
        nome = re.sub(r'\s+', ' ', m.group(1)).strip(' .,-')
        if (len(nome) >= 5
                and not any(k in _norm(nome) for k in (
                    'RECURSO', 'PETICAO', 'EXCELENT', 'PROCESSO',
                    'RAZOES', 'CERTIDAO', 'TURMA', 'EGREGIA', 'COLENDA',
                    'RECORRENTE', 'RECORRIDO',
                ))):
            return nome
    return ''


def _extrair_advogados_texto(texto):
    """Nomes de advogados assinantes/OAB no texto da petição."""
    if not texto:
        return []
    nomes = []
    padroes = (
        r'Assinado\s+eletronicamente\s+por:\s*'
        r'([A-ZÀ-Ú][A-ZÀ-Ú\.\s]{5,90}?);',
        r'(?m)^\s*([A-ZÀ-Ú][A-ZÀ-Ú\.\s]{5,90}?)\s*\n\s*OAB[/\s]',
    )
    for padrao in padroes:
        for m in re.finditer(padrao, texto):
            nome = re.sub(r'\s+', ' ', m.group(1)).strip(' .,-')
            if (len(nome) >= 5
                    and not any(k in _norm(nome) for k in (
                        'ASSINADO', 'ELETRONICAMENTE', 'OAB',
                        'RECURSO', 'PROCESSO',
                    ))
                    and nome not in nomes):
                nomes.append(nome)
    return nomes


MEIO_LABEL = {
    'eletronico': 'DJEN / domicílio eletrônico',
    'advogado': 'Advogado constituído',
    'email': 'E-mail',
    'ar': 'AR / Correios',
    'mandado': 'Mandado',
    'intimacao': 'Intimação (meio não identificado)',
}


def _classificar_meio(texto):
    alvo = _norm(texto)
    if ('DJEN' in alvo
            or 'DOMICILIO ELETRONICO' in alvo
            or 'DISPONIBILIZ' in alvo):
        return 'eletronico'
    if 'ADVOGADO' in alvo:
        return 'advogado'
    if 'E-MAIL' in alvo or 'EMAIL' in alvo:
        return 'email'
    if 'AVISO DE RECEBIMENTO' in alvo or re.search(r'\bAR\b', alvo):
        return 'ar'
    if 'MANDADO' in alvo:
        return 'mandado'
    return 'intimacao'


def _norm_nome(texto):
    """Normaliza nome para comparação (sem acentos/pontuação)."""
    return re.sub(r'[^A-Z0-9 ]+', ' ', _norm(texto)).strip()


def _nome_compacto(texto):
    """Compacta nome para comparar 'S/A' com 'SA' e pontuação variada."""
    return re.sub(r'[^A-Z0-9]+', '', _norm(texto))


def _eh_embargos_declaracao(texto):
    """True para decisão/intimação de embargos de declaração.

    Exclui a simples juntada da petição de embargos (sem decisão).
    Aceita acolhidos, não acolhidos, rejeitados ou julgados.
    """
    up = _norm(texto)
    if 'EMBARGOS' not in up:
        return False
    if 'DECLARA' not in up:
        return False
    tem_resultado = any(k in up for k in (
        'ACOLHID', 'NAO-ACOLHID', 'NÃO-ACOLHID', 'REJEITAD', 'JULGAD',
    ))
    if not tem_resultado:
        return False
    if ('JUNTADA DE PETICAO' in up
            or 'PETICAO DE EMBARGOS' in up):
        return False
    return True


def _intimacao_efetiva(texto):
    """True quando a movimentação comprova a intimação, não só o pedido.

    Solicitação de expedição, expedição pendente e juntada de documento
    genérico não abrem prazo. Valem a leitura, a disponibilização no DJEN
    e a juntada do AR.
    """
    up = _norm(texto)
    if not up:
        return False
    if up.startswith(('SOLICITADA A EXPEDICAO', 'JUNTADA DE OUTROS TIPOS')):
        return False
    if 'AGUARDANDO DISPONIBILIZACAO' in up:
        return False
    if 'INTIMACAO LIDO' in up:
        return True
    if 'DISPONIBILIZACAO' in up and 'DJEN' in up:
        return True
    if 'JUNTADA DE AR' in up:
        return True
    if 'INTIMACAO REALIZADA' in up:
        return True
    if 'MANDADO DEVOLVIDO' in up:
        return True
    return False


class PeticaoQueueService:
    def __init__(self, user):
        self.user = user
        self._cache_intimacao = {}

    def _session(self):
        resultado = ProjudiService(self.user)._get_session_from_cookies()
        if not resultado:
            raise RuntimeError(
                'Sessão do Projudi não disponível. Sincronize a sessão.'
            )
        return resultado[0]

    @staticmethod
    def _nova_sessao(cookies):
        import requests
        sessao = requests.Session()
        for nome, valor in cookies.items():
            sessao.cookies.set(nome, valor)
        sessao.headers.update({
            'User-Agent': (
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) '
                'Gecko/20100101 Firefox/128.0'
            ),
            'Accept': (
                'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'
            ),
            'Accept-Language': 'pt-BR,pt;q=0.9',
        })
        return sessao

    def _partes_do_processo(self, session, processo_url):
        """Partes e advogados do cabeçalho do processo (com cache curto)."""
        if not processo_url:
            return []
        chave = f'partes_processo:{processo_url}'
        em_cache = cache.get(chave)
        if em_cache is not None:
            return em_cache
        partes = []
        try:
            resposta = session.get(processo_url, timeout=15)
            if resposta.status_code == 200:
                from projudiProcessNavigator import ProcessoParser
                parser = ProcessoParser(resposta.text)
                partes = parser.extrair_partes(parser.soup)
                for parte in partes:
                    parte['nome'] = _limpar_nome_parte(
                        parte.get('nome') or ''
                    )
        except Exception:
            partes = []
        cache.set(chave, partes, 300)
        return partes

    def _recorrente_do_documento(
            self, session, documento_url, documento_texto,
            processo_url=''):
        """Nome do recorrente pelo cabeçalho da petição e do processo.

        Primeiro tenta o próprio texto da petição. Se o cabeçalho não
        permitir uma leitura segura, usa os advogados que assinam a
        petição e o cabeçalho do processo (partes + advogados) para
        descobrir qual parte está recorrendo.
        """
        chave_cache = (
            f'recorrente_doc_v2:{documento_url}:{processo_url}'
            if documento_url else ''
        )
        if chave_cache:
            em_cache = cache.get(chave_cache)
            if em_cache:
                return em_cache

        texto = ''
        # 1) Texto do PDF da petição.
        if documento_url:
            try:
                resposta = session.get(documento_url, timeout=15)
                if resposta.status_code == 200:
                    try:
                        import fitz
                        pdf = fitz.open(
                            stream=resposta.content, filetype='pdf'
                        )
                        limite = min(5, pdf.page_count)
                        texto = '\n'.join(
                            pdf[i].get_text() for i in range(limite)
                        )
                        pdf.close()
                    except Exception:
                        texto = ''
            except Exception:
                texto = ''

        partes = self._partes_do_processo(session, processo_url)
        candidato = _extrair_recorrente_texto(texto)

        # 2) O nome do cabeçalho da petição deve ser uma das partes do
        # processo. Se for, usa o nome limpo do cadastro do processo.
        if candidato:
            alvo = _nome_compacto(candidato)
            parte = next(
                (p for p in partes
                 if alvo and (
                     alvo in _nome_compacto(p.get('nome') or '')
                     or _nome_compacto(p.get('nome') or '') in alvo
                 )),
                None,
            )
            if parte:
                nome = _limpar_nome_parte(parte.get('nome') or '')
                if chave_cache:
                    cache.set(chave_cache, nome, 43200)
                return nome

        # 3) Fallback pelo advogado: o advogado que assina a petição
        # aparece no cabeçalho do processo vinculado a uma das partes.
        advogados_peticao = _extrair_advogados_texto(texto)
        if advogados_peticao and partes:
            alvos_adv = [_nome_compacto(a) for a in advogados_peticao]
            for parte in partes:
                nomes_adv = [
                    _nome_compacto(a)
                    for a in (parte.get('advogados') or [])
                ]
                if any(
                    alvo and any(alvo in nome or nome in alvo
                                 for nome in nomes_adv)
                    for alvo in alvos_adv
                ):
                    nome = _limpar_nome_parte(parte.get('nome') or '')
                    if chave_cache:
                        cache.set(chave_cache, nome, 43200)
                    return nome

        # 4) Se o cabeçalho trouxe um nome que não bateu com o cadastro
        # (pontuação/razão social), ainda é melhor que vazio.
        if candidato:
            if chave_cache:
                cache.set(chave_cache, candidato, 43200)
            return candidato

        # 5) Fallback: nome no arquivo da petição.
        nome = _nome_documento(documento_texto)
        if chave_cache and nome:
            cache.set(chave_cache, nome, 43200)
        return nome

    def _evento_recurso(self, session, processo_url, data_envio):
        """Evento em que a petição de recurso inominado foi protocolada."""
        if not processo_url:
            return ''
        chave = f'evento_recurso:{processo_url}:{data_envio}'
        if chave in self._cache_intimacao:
            return self._cache_intimacao[chave]

        evento = ''
        try:
            resposta = session.get(processo_url, timeout=12)
            if resposta.status_code != 200 or 'expirou' in resposta.text.lower():
                return ''
            soup = BeautifulSoup(resposta.text, 'html.parser')
            candidatos = []
            for tr in soup.find_all('tr'):
                tds = tr.find_all('td', recursive=False)
                if not tds:
                    continue
                texto = _texto_linha(tr)
                up = _norm(texto)
                if 'RECURSO INOMINADO' not in up:
                    continue
                data_mov = _parse_data(texto)
                if not data_mov:
                    continue
                ev = tds[0].get_text(' ', strip=True)
                if not ev.isdigit():
                    continue
                candidatos.append((abs((data_mov - data_envio).days),
                                   data_mov, ev))
            if candidatos:
                candidatos.sort(key=lambda c: (c[0], c[1]))
                evento = candidatos[0][2]
        except Exception:
            evento = ''

        self._cache_intimacao[chave] = evento
        return evento

    def _intimacao_da_sentenca(self, session, processo_url, data_envio,
                                recorrente=''):
        """Data/meio da intimação que abre o prazo do recurso inominado.

        Regra:
          - sem embargos de declaração: intimação da sentença;
          - com embargos de declaração: intimação da decisão dos embargos
            (acolhidos, não acolhidos, rejeitados ou julgados), que substitui
            a intimação da sentença como marco inicial.

        O prazo conta da intimação ao recorrente, não da data em que o
        recurso foi protocolado.
        """
        if not processo_url:
            return {}
        chave = f'sentenca:{processo_url}:{_norm_nome(recorrente)}'
        if chave in self._cache_intimacao:
            return self._cache_intimacao[chave]

        resultado = {}
        try:
            resposta = session.get(processo_url, timeout=12)
            if resposta.status_code != 200 or 'expirou' in resposta.text.lower():
                return {}

            soup = BeautifulSoup(resposta.text, 'html.parser')
            ultima_decisao = 0
            try:
                from projudi.transito_julgado_service import (
                    TransitoJulgadoService,
                )
                movs = TransitoJulgadoService(
                    self.user
                )._movimentacoes(soup)
                decisoes = []
                for mov in movs:
                    texto_mov = _norm(mov.get('texto') or '')
                    if any(chave in texto_mov for chave in (
                        'SENTENCA', 'JULGADA', 'JULGADO',
                        'EXTINTO', 'HOMOLOG', 'ACORDAO',
                    )) and not any(chave in texto_mov for chave in (
                        'INTIMA', 'DISPONIBILIZ', 'JUNTADA',
                        'CERTIDAO', 'CONCLUSAO',
                    )):
                        try:
                            decisoes.append(int(mov.get('evento')))
                        except (TypeError, ValueError):
                            pass
                if decisoes:
                    ultima_decisao = max(decisoes)
            except Exception:
                ultima_decisao = 0

            candidatos = []
            candidatos_genericos = []
            candidatos_recorrente = []
            genericos_recorrente = []
            eventos_recurso = []
            embargos_intimacoes = []
            embargos_recorrente = []
            embargos_decisoes = []
            nome_busca = _nome_compacto(recorrente)
            filtrar_recorrente = len(nome_busca) >= 5

            for tr in soup.find_all('tr'):
                tds = tr.find_all('td', recursive=False)
                if not tds:
                    continue
                texto = _texto_linha(tr)
                up = _norm(texto)
                data_mov = _parse_data(texto)
                if not data_mov:
                    continue

                evento = tds[0].get_text(' ', strip=True)
                if not evento.isdigit():
                    evento = ''
                if (
                    ultima_decisao and evento
                    and int(evento) <= ultima_decisao
                ):
                    continue

                eh_embargos = _eh_embargos_declaracao(texto)
                eh_intimacao = _intimacao_efetiva(texto)

                if 'RECURSO INOMINADO' in up and data_envio and evento:
                    eventos_recurso.append((
                        abs((data_mov - data_envio).days),
                        data_mov,
                        evento,
                    ))

                # A intimação/decisão considerada é anterior ao recurso.
                if data_envio and data_mov > data_envio:
                    continue

                if not eh_intimacao:
                    if eh_embargos:
                        embargos_decisoes.append({
                            'data': data_mov,
                            'data_mov': data_mov,
                            'evento': evento,
                            'texto': texto[:500],
                        })
                    continue

                meio = _classificar_meio(texto)
                data_base = data_mov
                if meio == 'eletronico':
                    m = re.search(
                        r'disponibiliz[^\n]{0,100}?'
                        r'(\d{1,2}/\d{1,2}/\d{2,4})',
                        texto, re.I,
                    )
                    if m:
                        data_base = _parse_data(m.group(1)) or data_base

                item = {
                    'data': data_base,
                    'data_mov': data_mov,
                    'evento': evento,
                    'meio': meio,
                    'meio_label': MEIO_LABEL.get(meio, meio),
                    'texto': texto[:500],
                }

                pertence_recorrente = (
                    filtrar_recorrente
                    and nome_busca in _nome_compacto(texto)
                )
                if eh_embargos:
                    embargos_intimacoes.append(item)
                    if pertence_recorrente:
                        embargos_recorrente.append(item)
                if any(k in up for k in (
                        'SENTENCA', 'JULGADA', 'JULGADO',
                        'HOMOLOG', 'ACORDAO')):
                    candidatos.append(item)
                    if pertence_recorrente:
                        candidatos_recorrente.append(item)
                candidatos_genericos.append(item)
                if pertence_recorrente:
                    genericos_recorrente.append(item)

            # 1) Intimação que referencia diretamente os embargos: é o marco.
            if embargos_intimacoes:
                lista_embargos = (
                    embargos_recorrente
                    if filtrar_recorrente else embargos_intimacoes
                )
                if lista_embargos:
                    lista_embargos.sort(
                        key=lambda c: (c['data'], c['data_mov'])
                    )
                    resultado = dict(lista_embargos[-1])
                    resultado['origem'] = 'embargos'
            # 2) Há decisão de embargos, mas a intimação não veio rotulada:
            #    só usa quando existe UMA única intimação posterior à decisão
            #    (evita escolher intimação alheia aos embargos).
            elif embargos_decisoes:
                embargos_decisoes.sort(
                    key=lambda d: (d['data'], d['data_mov'])
                )
                ultima_decisao = embargos_decisoes[-1]
                base_genericos = (
                    genericos_recorrente
                    if filtrar_recorrente else candidatos_genericos
                )
                posteriores = [
                    c for c in base_genericos
                    if c['data_mov'] >= ultima_decisao['data_mov']
                ]
                if len(posteriores) == 1:
                    resultado = dict(posteriores[0])
                    resultado['origem'] = 'embargos'
            # 3) Sem embargos: prevalece a intimação da sentença.
            else:
                if filtrar_recorrente:
                    lista = candidatos_recorrente or genericos_recorrente
                else:
                    lista = (
                        candidatos
                        or genericos_recorrente
                        or candidatos_genericos
                    )
                if lista:
                    lista.sort(key=lambda c: (c['data'], c['data_mov']))
                    resultado = dict(lista[-1])
                    resultado['origem'] = 'sentenca'

            if eventos_recurso:
                eventos_recurso.sort(key=lambda e: (e[0], e[1]))
                resultado = dict(resultado)
                resultado['evento_recurso'] = eventos_recurso[0][2]
        except Exception:
            resultado = {}

        self._cache_intimacao[chave] = resultado
        return resultado

    def _intimacao_do_processo(self, session, processo_url, data_envio,
                               tipo=None, recorrente=''):
        """Localiza a intimação mais próxima e o meio usado."""
        if tipo == 'recurso_inominado':
            return self._intimacao_da_sentenca(
                session, processo_url, data_envio,
                recorrente=recorrente,
            )
        if not processo_url:
            return {}
        if processo_url in self._cache_intimacao:
            return self._cache_intimacao[processo_url]

        resultado = {}
        try:
            resposta = session.get(processo_url, timeout=12)
            if resposta.status_code != 200 or 'expirou' in resposta.text.lower():
                return {}

            soup = BeautifulSoup(resposta.text, 'html.parser')
            candidatos = []

            # Lê diretamente as linhas da tabela de movimentações. Evita o
            # parser completo, que quebra em algumas variações de data.
            for tr in soup.find_all('tr'):
                tds = tr.find_all('td', recursive=False)
                if not tds:
                    continue
                texto = _texto_linha(tr)
                if 'INTIMA' not in _norm(texto):
                    continue

                data_mov = _parse_data(texto)
                if not data_mov:
                    continue
                if data_envio and data_mov < data_envio:
                    continue

                evento = tds[0].get_text(' ', strip=True)
                if not evento.isdigit():
                    evento = ''

                meio = _classificar_meio(texto)
                data_base = data_mov

                # DJEN: o marco é a disponibilização, se estiver no texto.
                if meio == 'eletronico':
                    m = re.search(
                        r'disponibiliz[^\n]{0,100}?'
                        r'(\d{1,2}/\d{1,2}/\d{2,4})',
                        texto, re.I,
                    )
                    if m:
                        data_base = _parse_data(m.group(1)) or data_base

                candidatos.append({
                    'data': data_base,
                    'data_mov': data_mov,
                    'evento': evento,
                    'meio': meio,
                    'meio_label': MEIO_LABEL.get(meio, meio),
                    'texto': texto[:500],
                })

            if candidatos:
                # A primeira intimação após a petição é a que abre o prazo.
                candidatos.sort(key=lambda c: (c['data'], c['data_mov']))
                resultado = candidatos[0]
        except Exception:
            resultado = {}

        self._cache_intimacao[processo_url] = resultado
        return resultado

    def listar(self, forcar=False):
        """Lê a fila e devolve tipos conhecidos e petições não classificadas."""
        chave_cache = f'peticao_queue_v4:{self.user.pk}'
        if not forcar:
            em_cache = cache.get(chave_cache)
            if em_cache is not None:
                return em_cache

        session = self._session()
        resposta = session.get(URL_PETICOES, timeout=20)
        if resposta.status_code != 200 or 'expirou' in resposta.text.lower():
            raise RuntimeError('Não foi possível abrir a fila de petições.')

        soup = BeautifulSoup(resposta.text, 'html.parser')
        form = soup.find('form', attrs={'name': 'formPeticoes'})
        if not form:
            return []

        bases = []
        vistos = set()

        for tr in form.find_all('tr'):
            tds = tr.find_all('td', recursive=False)
            if len(tds) < 4:
                continue

            proc_link = tr.find('a', href=re.compile('DadosProcesso'))
            mov_link = tr.find(
                'a', href=re.compile(r'JuntarPeticao.*codDocumento')
            )
            if not proc_link or not mov_link:
                continue

            cod_doc = parse_qs(
                urlparse(mov_link.get('href', '')).query
            ).get('codDocumento', [''])[0]
            if not cod_doc or cod_doc in vistos:
                continue

            processo = proc_link.get_text(' ', strip=True).split()[0]
            texto_data = ' '.join(
                td.get_text(' ', strip=True) for td in tds
            )
            data_envio = _parse_data(texto_data)
            # A célula do tipo/documento contém tabela aninhada; usa o texto
            # completo dela para classificar.
            texto_tipo = (
                tds[3].get_text(' ', strip=True)
                if len(tds) > 3 else texto_data
            )
            tipo = classificar_peticao(texto_tipo)
            if not data_envio:
                continue
            # Mantém também petições que a classificação automática não
            # reconheceu, para o usuário escolher a ação manualmente.
            if not tipo:
                up_tipo = _norm(texto_tipo)
                if not any(k in up_tipo for k in (
                    'PETICAO', 'RECURSO', 'IMPUGNACAO',
                    'CONTRARRAZOES', 'CUMPRIMENTO', 'DECURSO',
                    'REQUERIMENTO',
                )):
                    continue

            documentos = []
            vistos_docs = set()
            for a in tr.find_all('a', href=re.compile('DownloadArquivo')):
                url = urljoin(BASE_URL, a.get('href', ''))
                if url in vistos_docs:
                    continue
                vistos_docs.add(url)
                nome = a.get_text(' ', strip=True)
                documentos.append({
                    'nome': nome,
                    'url': url,
                    'categoria': _classificar_documento(nome),
                })

            peticao_doc = next(
                (d for d in documentos
                 if 'RECURSO INOMINADO' in _norm(d['nome'])),
                documentos[0] if documentos else None,
            )
            if peticao_doc:
                peticao_doc['categoria'] = 'peticao'
            preparo_docs = [
                d for d in documentos
                if d is not peticao_doc and d['categoria'] == 'preparo'
            ]
            anexos = [
                d for d in documentos
                if d is not peticao_doc and d['categoria'] != 'preparo'
            ]

            bases.append({
                'cod_documento': cod_doc,
                'processo': processo,
                'processo_url': urljoin(
                    BASE_URL, proc_link.get('href', '')
                ),
                'data_envio': data_envio,
                'tipo': tipo or '',
                'documento_url': peticao_doc['url'] if peticao_doc else '',
                'documento_texto': peticao_doc['nome'] if peticao_doc else '',
                'documentos': documentos,
                'peticao': peticao_doc,
                'preparo_docs': preparo_docs,
                'anexos': anexos,
            })
            vistos.add(cod_doc)

        # As consultas ao processo e ao PDF são independentes: roda em
        # paralelo para a fila não ficar "rodando" por muito tempo.
        # Cada thread usa sua própria sessão requests para não serializar
        # as conexões. Itens sem classificação automática não consultam o
        # processo: o usuário escolhe a ação e informa a intimação no card.
        analisaveis = [b for b in bases if b.get('tipo')]
        if analisaveis:
            cookies = session.cookies.get_dict()
            with ThreadPoolExecutor(
                max_workers=min(6, len(analisaveis))
            ) as executor:
                futuros = {
                    executor.submit(
                        self._analisar_item, cookies, base
                    ): base
                    for base in analisaveis
                }
                for futuro in as_completed(futuros):
                    base = futuros[futuro]
                    try:
                        intimacao, recorrente, evento_recurso = futuro.result()
                    except Exception:
                        intimacao, recorrente, evento_recurso = {}, '', ''
                    base['_intimacao'] = intimacao
                    base['_recorrente'] = recorrente
                    base['_evento_recurso'] = evento_recurso

        itens = []
        for base in bases:
            info = TIPOS.get(base['tipo'])
            intimacao = base.get('_intimacao') or {}
            data_inicio = intimacao.get('data') or base['data_envio']
            fluxo_intimacao = intimacao.get('meio') or 'intimacao'
            meio_label = intimacao.get(
                'meio_label', MEIO_LABEL.get(fluxo_intimacao, '')
            )
            if not intimacao:
                meio_label = (
                    'Data de envio (intimação não localizada no processo)'
                    if info else
                    'Data de envio (informe a intimação e escolha a ação)'
                )

            prazo = None
            erro_prazo = ''
            if info:
                try:
                    prazo = CumprimentoService(
                        self.user
                    ).contar_prazo_por_fluxo(
                        fluxo_intimacao,
                        data_inicio,
                        info['dias'],
                        modo='uteis',
                        tenant=getattr(self.user, 'tenant', None),
                    )
                except Exception as exc:
                    erro_prazo = str(exc)

            item = {
                'cod_documento': base['cod_documento'],
                'processo': base['processo'],
                'processo_url': base['processo_url'],
                'data_envio': base['data_envio'],
                'data_envio_fmt': base['data_envio'].strftime('%d/%m/%Y'),
                'data_intimacao': intimacao.get('data'),
                'data_intimacao_fmt': (
                    intimacao['data'].strftime('%d/%m/%Y')
                    if intimacao.get('data') else ''
                ),
                'evento_intimacao': intimacao.get('evento', ''),
                'origem_intimacao': intimacao.get('origem', ''),
                'origem_intimacao_label': (
                    'Embargos de declaração'
                    if intimacao.get('origem') == 'embargos'
                    else 'Sentença'
                    if intimacao.get('origem') == 'sentenca'
                    else ''
                ),
                'data_inicio': data_inicio,
                'data_inicio_fmt': data_inicio.strftime('%d/%m/%Y'),
                'meio_intimacao': fluxo_intimacao,
                'meio_label': meio_label,
                'ultimo_dia': prazo.ultimo_dia if prazo else None,
                'ultimo_dia_fmt': (
                    prazo.ultimo_dia.strftime('%d/%m/%Y') if prazo else ''
                ),
                'data_decurso': prazo.data_decurso if prazo else None,
                'data_decurso_fmt': (
                    prazo.data_decurso.strftime('%d/%m/%Y') if prazo else ''
                ),
                'vencido': prazo.vencido if prazo else None,
                'dias_restantes': (
                    prazo.saldo_restante() if prazo else None
                ),
                'tempestivo': (
                    base['data_envio'] <= prazo.ultimo_dia
                    if prazo and base['data_envio'] else None
                ),
                'tipo': base['tipo'],
                'tipo_label': (
                    info['label'] if info
                    else 'Não classificada — escolha a ação'
                ),
                'dias': info['dias'] if info else None,
                'documento_url': base['documento_url'],
                'documento_texto': base['documento_texto'],
                'documentos': base.get('documentos') or [],
                'peticao': base.get('peticao'),
                'preparo_docs': base.get('preparo_docs') or [],
                'anexos': base.get('anexos') or [],
                'recorrente': (
                    base.get('_recorrente')
                    or _nome_documento(base['documento_texto'])
                ),
                'evento_recurso': base.get('_evento_recurso', ''),
                'prazo': prazo.to_dict() if prazo else {},
                'erro_prazo': erro_prazo,
            }
            itens.append(item)

        cache.set(chave_cache, itens, 300)
        return itens

    def _analisar_item(self, cookies, base):
        session = self._nova_sessao(cookies)
        # O nome do recorrente só é necessário para o recurso inominado.
        # Nos demais tipos, evita baixar e interpretar o PDF da petição,
        # que é uma das partes mais lentas da leitura da fila.
        recorrente = ''
        if base['tipo'] == 'recurso_inominado':
            recorrente = self._recorrente_do_documento(
                session,
                base['documento_url'],
                base['documento_texto'],
                processo_url=base.get('processo_url') or '',
            )
        intimacao = self._intimacao_do_processo(
            session,
            base['processo_url'],
            base['data_envio'],
            tipo=base['tipo'],
            recorrente=recorrente,
        )
        evento_recurso = ''
        if base['tipo'] == 'recurso_inominado':
            evento_recurso = intimacao.get('evento_recurso', '')
        return intimacao, recorrente, evento_recurso
