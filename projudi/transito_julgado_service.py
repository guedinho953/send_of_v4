"""Cálculo de trânsito em julgado por parte.

Fase 1: prévia/leitura. A emissão da Mov848 é feita em etapa separada.
"""
import re
from datetime import date, datetime

from bs4 import BeautifulSoup

from base.utils import normalize_process_number
from projudiProcessNavigator import ProcessoParser
from .cumprimento_service import CumprimentoService
from .peticao_service import (
    _eh_embargos_declaracao, _norm, _nome_compacto,
)
from .processo_lookup import localizar_processo
from .services import ProjudiService


def _data_br(valor):
    match = re.search(r'\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b', valor or '')
    if not match:
        return None
    dia, mes, ano = int(match.group(1)), int(match.group(2)), int(match.group(3))
    if ano < 100:
        ano += 2000
    try:
        return date(ano, mes, dia)
    except ValueError:
        return None


def _data_no_texto(texto):
    return _data_br(texto)


def _data_disponibilizacao(texto):
    match = re.search(
        r'disponibiliz[^\n]{0,120}?(\d{2}/\d{2}/\d{2,4})',
        texto or '', re.I,
    )
    return _data_br(match.group(1)) if match else None


def _norm_nome(texto):
    return re.sub(r'[^A-Z0-9 ]+', ' ', _norm(texto or '')).strip()


def _parte_elegivel_transito(parte) -> bool:
    """Partes que contam para o trânsito em julgado."""
    papel = _norm(
        (parte.get('papel') or parte.get('tipo') or '')
    )
    if any(t in papel for t in ('TESTEMUNHA', 'TERCEIRO')):
        return False
    return any(t in papel for t in (
        'PROMOVENTE', 'PROMOVIDO', 'EXEQUENTE', 'EXECUTADO',
        'AUTOR DO FATO', 'AUTORA DO FATO', 'VITIMA', 'VÍTIMA',
        'AUTOR', 'AUTORA', 'REU', 'RÉU',
    ))


class TransitoJulgadoService:
    def __init__(self, user):
        self.user = user
        self.cumprimento = CumprimentoService(user)

    def _sessao(self):
        resultado = ProjudiService(self.user)._get_session_from_cookies()
        return resultado[0] if resultado else None

    def analisar(self, numero):
        digitos = normalize_process_number(numero)
        if len(digitos) < 15:
            return {'erro': 'Número de processo inválido.'}
        digitos = digitos.zfill(20)
        localizado = localizar_processo(self.user, digitos)
        if not localizado:
            return {'erro': 'Processo não localizado no Projudi.'}

        # Renúncias registradas manualmente no sistema local. Elas não
        # substituem as movimentações do Projudi, mas permitem que o
        # trânsito seja calculado antes de a renúncia ser movimentada.
        self._renuncias = {}
        try:
            from processes.models import Process
            from .models import TransitoRenuncia

            processo_local = (
                Process.objects.filter(number_normalized=digitos).first()
                or Process.objects.filter(
                    number__iexact=localizado.get('numero') or ''
                ).first()
            )
            if processo_local:
                self._renuncias = {
                    _nome_compacto(r.parte_nome): r
                    for r in TransitoRenuncia.objects.filter(
                        process=processo_local
                    )
                }
        except Exception:
            self._renuncias = {}

        session = self._sessao()
        if not session:
            return {'erro': 'Sessão do Projudi não disponível.'}

        resposta = session.get(localizado['url'], timeout=25)
        if resposta.status_code != 200:
            return {'erro': 'Não foi possível abrir o processo no Projudi.'}

        soup = BeautifulSoup(resposta.text, 'html.parser')
        parser = ProcessoParser(resposta.text)
        try:
            partes = parser.extrair_partes(soup)
        except Exception:
            partes = []

        # O parser às vezes gruda o rótulo "Processo(s) Distribuído(s)"
        # no nome da parte. Limpa para permitir o match nas intimações.
        for parte in partes:
            nome = (parte.get('nome') or '')
            nome = re.split(
                r'Processo\(s\)\s*Distribu', nome, flags=re.I
            )[0].strip()
            parte['nome'] = nome

        movs = self._movimentacoes(soup)

        sentenca = self._sentenca(movs)
        recurso = self._recurso(movs, sentenca)
        recorrentes = self._partes_do_recurso(
            session, recurso, partes
        ) if recurso else set()

        partes_elegiveis = [
            parte for parte in partes
            if _parte_elegivel_transito(parte)
        ]
        resultado_partes = []
        for parte in partes_elegiveis:
            nome = (parte.get('nome') or '').strip()
            if not nome:
                continue
            intima = self._intimacao_da_parte(movs, nome, sentenca)
            status, info = self._status_parte(
                parte, intima, recurso, recorrentes, movs
            )
            resultado_partes.append({
                'nome': nome,
                'papel': parte.get('papel') or parte.get('tipo') or '',
                'status': status,
                **info,
            })

        if not resultado_partes:
            return {
                'erro': 'Não foi possível extrair as partes do processo.',
                'processo': localizado['numero'],
                'url': localizado['url'],
            }

        status_geral = self._status_geral(resultado_partes)
        return {
            'processo': localizado['numero'],
            'numero_interno': localizado['numero_interno'],
            'url': localizado['url'],
            'sentenca': sentenca,
            'recurso': recurso,
            'partes': resultado_partes,
            'status_geral': status_geral,
        }

    def _movimentacoes(self, soup):
        movs = []
        for tr in soup.find_all('tr'):
            # O Projudi aninha tabelas dentro da linha do evento. Se
            # usarmos o texto completo, a linha pai "herda" os nomes e
            # eventos das linhas filhas (ex.: evento 48 com nome da parte
            # do evento 47). Remove as tabelas aninhadas para isolar a
            # movimentação que realmente pertence a esta linha.
            clone = BeautifulSoup(str(tr), 'html.parser')
            for nested in clone.find_all('table'):
                nested.decompose()
            texto = ' '.join(
                td.get_text(' ', strip=True)
                for td in clone.find_all('td')
            )
            match = re.match(r'\s*(\d+)\b', texto)
            if not match:
                continue
            evento = match.group(1)
            data = _data_no_texto(texto)
            links = [
                a.get('href') for a in tr.find_all('a', href=True)
                if 'DownloadArquivo' in a.get('href', '')
            ]
            movs.append({
                'evento': evento,
                'texto': texto,
                'data': data,
                'links': links,
            })
        # Se houver linhas repetidas do mesmo evento (pai/filho), mantém
        # a versão mais completa, que normalmente é a linha folha.
        por_evento = {}
        for mov in movs:
            anterior = por_evento.get(mov['evento'])
            if not anterior or len(mov['texto']) > len(anterior['texto']):
                por_evento[mov['evento']] = mov
        movs = list(por_evento.values())
        movs.sort(key=lambda m: int(m['evento']))
        return movs

    def _sentenca(self, movs):
        # A movimentação da intimação/publicação frequentemente cita
        # "Referente ao evento Julgada procedente...". Isso NÃO é a
        # sentença: é apenas a comunicação dela. Ignora juntadas,
        # intimações, publicações e atos de secretaria.
        excluir = (
            'INTIMA', 'DISPONIBILIZ', 'JUNTADA', 'CERTIDAO',
            'DECORRIDO', 'PUBLICACAO', 'LIDO', 'EXPEDIDO',
            'REFERENTE AO EVENTO', 'ATO ORDINATORIO',
        )
        candidatas = [
            mov for mov in movs
            if any(k in _norm(mov['texto']) for k in (
                'JULGADA', 'SENTENCA', 'HOMOLOG', 'ACORDAO',
            ))
            and not any(k in _norm(mov['texto']) for k in excluir)
        ]
        # A decisão dos embargos de declaração substitui a sentença como
        # marco do prazo recursal. Ex.: "Embargos de Declaração Não
        # Acolhidos" não contém "sentença" nem "julgada", por isso precisa
        # de reconhecimento próprio.
        embargos = [
            mov for mov in movs
            if _eh_embargos_declaracao(mov['texto'])
            and not any(k in _norm(mov['texto']) for k in excluir)
        ]
        decisoes = {mov['evento']: mov for mov in candidatas + embargos}
        if not decisoes:
            return None
        return max(decisoes.values(), key=lambda m: int(m['evento']))

    def _recurso(self, movs, sentenca):
        if not sentenca:
            return None
        depois = [
            mov for mov in movs
            if int(mov['evento']) > int(sentenca['evento'])
            and any(k in _norm(mov['texto']) for k in (
                'RECURSO INOMINADO', 'APELACAO', 'RECURSO',
            ))
            and not any(k in _norm(mov['texto']) for k in (
                'INTIMA', 'DISPONIBILIZ',
            ))
        ]
        return depois[0] if depois else None

    def _partes_do_recurso(self, session, recurso, partes):
        """Tenta descobrir o recorrente pelo texto do documento do recurso."""
        if not recurso or not recurso.get('links'):
            return set()
        try:
            link = recurso['links'][0]
            if link.startswith('/'):
                link = 'https://projudi.tjba.jus.br' + link
            resposta = session.get(link, timeout=25)
            texto = BeautifulSoup(
                resposta.text, 'html.parser'
            ).get_text(' ', strip=True)
            texto_norm = _nome_compacto(texto)
            return {
                parte['nome']
                for parte in partes
                if _nome_compacto(parte.get('nome')) in texto_norm
            }
        except Exception:
            return set()

    def _intimacao_da_parte(self, movs, nome_parte, sentenca):
        if not sentenca:
            return None
        alvo = _nome_compacto(nome_parte)
        if not alvo:
            return None
        candidatas = []
        for mov in movs:
            if int(mov['evento']) < int(sentenca['evento']):
                continue
            up = _norm(mov['texto'])
            ref_sentenca = (
                'JULGADA PROCEDENTE' in up
                or 'SENTENCA' in up
                or _eh_embargos_declaracao(mov['texto'])
                or f'EVENTO {sentenca["evento"]}' in up
            )
            if (not any(k in up for k in ('INTIMA', 'DISPONIBILIZ'))
                    and not ref_sentenca):
                continue
            if alvo not in _nome_compacto(mov['texto']):
                continue
            data_base = _data_disponibilizacao(mov['texto']) or mov['data']
            if not data_base:
                continue
            if 'AGUARDANDO DISPONIBILIZACAO' in up:
                # "Juntada de intimação aguardando DJEN" ≠ publicação no DJEN.
                meio = 'intimacao'
            elif 'DISPONIBILIZACAO NO DIARIO' in up or 'DJEN' in up:
                meio = 'eletronico'
            else:
                meio = 'intimacao'
            candidatas.append({
                'evento': mov['evento'],
                'data': data_base,
                'meio': meio,
                'texto': mov['texto'][:500],
                'ref_sentenca': ref_sentenca,
            })
        if not candidatas:
            return None
        # Prefere a disponibilização no DJEN (marco legal) em vez da
        # juntada da intimação, que é anterior.
        # Se existir intimação que referencia expressamente a sentença,
        # ela é o marco correto. Evita pegar uma publicação posterior de
        # outro ato (ex.: juntada de intimação de despacho).
        referenciadas = [c for c in candidatas if c.get('ref_sentenca')]
        if referenciadas:
            candidatas = referenciadas
        eletronicas = [
            c for c in candidatas if c['meio'] == 'eletronico'
        ]
        lista = eletronicas or candidatas
        lista.sort(key=lambda c: c['data'])
        return lista[0]

    def _status_parte(self, parte, intima, recurso, recorrentes, movs):
        nome = parte.get('nome') or ''
        renuncia = getattr(self, '_renuncias', {}).get(
            _nome_compacto(nome)
        )
        if renuncia:
            return 'RENÚNCIA/DISPENSA', {
                'evento_renuncia': '',
                'data_renuncia': renuncia.data,
                'observacao': (
                    renuncia.observacao
                    or 'Renúncia ao prazo recursal registrada manualmente.'
                ),
            }
        if nome in recorrentes:
            return 'RECURSO PENDENTE', {
                'evento_recurso': recurso['evento'] if recurso else '',
                'observacao': 'Recurso interposto por esta parte.',
            }

        # Renúncia/dispensa expressa.
        alvo = _nome_compacto(nome)
        for mov in movs:
            up = _norm(mov['texto'])
            if (('RENUNCIA' in up or 'DISPENSA' in up)
                    and 'RECURSO' in up
                    and alvo in _nome_compacto(mov['texto'])):
                return 'RENÚNCIA/DISPENSA', {
                    'evento_renuncia': mov['evento'],
                    'observacao': mov['texto'][:250],
                }

        if not intima:
            return 'INTIMAÇÃO NÃO LOCALIZADA', {}

        try:
            prazo = self.cumprimento.contar_prazo_por_fluxo(
                intima['meio'], intima['data'], 10,
                modo='uteis', tenant=getattr(self.user, 'tenant', None),
            )
        except Exception as exc:
            return 'ERRO NO PRAZO', {'observacao': str(exc)}

        info = {
            'evento_intimacao': intima['evento'],
            'data_intimacao': intima['data'],
            'ultimo_dia': prazo.ultimo_dia,
            'decurso': prazo.data_decurso,
            'meio': intima['meio'],
        }
        if prazo.data_decurso <= date.today():
            return 'TRANSITADO', info
        return 'PRAZO EM CURSO', info

    def _status_geral(self, partes):
        status = {p['status'] for p in partes}
        if status <= {'TRANSITADO', 'RENÚNCIA/DISPENSA'}:
            return 'TRANSITADO'
        return 'NÃO TRANSITADO'
