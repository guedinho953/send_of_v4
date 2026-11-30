"""Cálculo de trânsito em julgado por parte.

Fase 1: prévia/leitura. A emissão da Mov848 é feita em etapa separada.
"""
import re
from datetime import date, datetime, timedelta

from bs4 import BeautifulSoup

from base.utils import normalize_process_number
from projudiProcessNavigator import ProcessoParser
from .cumprimento_service import CumprimentoService
from .intimacao_service import (
    carregar_movimentacoes, _norm, _nome_compacto, _texto_mov,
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


# Frases que caracterizam renúncia/dispensa do prazo recursal. Não basta
# achar "renunciar" + "recurso" no mesmo documento: procurações e
# substabelecimentos trazem esses termos em cláusulas genéricas de poderes.
PADROES_RENUNCIA = (
    r'RENUNCIA\s+(?:EXPRESSA(?:MENTE)?\s+)?(?:AO|A)\s+'
    r'(?:PRAZO|DIREITO)\s+(?:DE\s+)?RECURSO',
    r'RENUNCIA\s+(?:AO|A)\s+RECURSO',
    r'RENUNCIA\s+(?:AO|A)\s+PRAZO\s+RECURSAL',
    r'RENUNCI(?:O|A)\s+(?:AO|A)\s+(?:PRAZO|DIREITO)\s+'
    r'(?:DE\s+)?RECORRER',
    r'DESIST(?:E|ENCIA)\s+(?:DO|DA)\s+(?:PRAZO|DIREITO)\s+'
    r'(?:DE\s+)?RECURSO',
    r'DISPENSA\s+(?:DO|DA)\s+(?:PRAZO|DIREITO)\s+(?:DE\s+)?RECURSO',
    r'DISPENSA\s+(?:O\s+)?PRAZO\s+RECURSAL',
)

# Documentos que não são petição de renúncia e costumam conter as palavras
# "renunciar" e "recurso" em cláusulas de poderes.
DOCUMENTOS_NAO_RENUNCIA = (
    'PROCURACAO',
    'SUBSTABELECIMENTO',
    'INSTRUMENTO DE MANDATO',
    'ESTATUTO SOCIAL',
    'CONTRATO SOCIAL',
    'PODERES ESPECIAIS',
)


def _texto_tem_renuncia_recursal(texto) -> bool:
    """True só quando o documento renuncia/dispensa o prazo recursal.

    Evita falso positivo de procuração, substabelecimento e cláusulas
    genéricas de poderes, que contêm "renunciar" e "recurso" sem que a
    parte esteja renunciando ao prazo naquele processo.
    """
    norm = _norm(texto)
    if any(k in norm[:1500] for k in DOCUMENTOS_NAO_RENUNCIA):
        return False
    if re.search(
            r'\bNAO\s+(?:HA|EXISTE|RENUNCIO|RENUNCIA|'
            r'DESISTO|DISPENSO)\b', norm):
        return False
    return any(re.search(padrao, norm) for padrao in PADROES_RENUNCIA)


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

        # Intimações informadas manualmente (AR/mandado), por parte.
        from .models import TransitoIntimacaoManual

        manuais = {
            _nome_compacto(item.parte_nome): item
            for item in TransitoIntimacaoManual.objects.filter(
                process__number_normalized=digitos)
        }

        # Usa a leitura rica de movimentações: data_djen, categoria e
        # destinatário são essenciais para separar a sentença da intimação.
        movs_ricas = carregar_movimentacoes(self.user, localizado['url'])
        movs = []
        for mov in movs_ricas:
            movs.append({
                'evento': str(mov.get('evento') or ''),
                'texto': _texto_mov(mov),
                'data': (
                    mov.get('data_djen') or mov.get('data_obj')),
                'data_djen': mov.get('data_djen'),
                'categoria': (mov.get('categoria') or '').lower(),
                'destinatario': mov.get('destinatario') or '',
                'links': [
                    d.get('url') for d in (mov.get('documentos') or [])
                    if d.get('url')
                ],
            })
        movs = [m for m in movs if m['evento'].isdigit()]
        movs.sort(key=lambda m: int(m['evento']))

        sentenca = self._sentenca(movs)
        recurso = self._recurso(movs, sentenca)
        recorrentes = self._partes_do_recurso(
            session, recurso, partes
        ) if recurso else set()

        from .models import TransitoRenuncia
        renuncias = {
            _nome_compacto(r.parte_nome): r
            for r in TransitoRenuncia.objects.filter(
                process__number__iexact=localizado['numero'])
        }
        # Também procura renúncia/dispensa no texto das petições juntadas
        # depois da sentença. O formulário manual continua como fallback.
        for nome_renuncia, evento in self._renuncias_nos_documentos(
                movs, sentenca, partes).items():
            renuncias.setdefault(
                _nome_compacto(nome_renuncia),
                type('RenunciaAuto', (), {
                    'parte_nome': nome_renuncia,
                    'data': None,
                    'evento': evento,
                })(),
            )

        resultado_partes = []
        for parte in partes:
            nome = (parte.get('nome') or '').strip()
            if not nome:
                continue
            manual = manuais.get(_nome_compacto(nome))
            if manual:
                intima = {
                    'evento': manual.evento or 'manual',
                    'data': manual.data,
                    'meio': manual.meio or 'ar',
                }
            else:
                intima = self._intimacao_da_parte(movs, nome, sentenca)
            status, info = self._status_parte(
                parte, intima, recurso, recorrentes, movs, sentenca,
                renuncias.get(_nome_compacto(nome)),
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
            tds = tr.find_all('td', recursive=False)
            if not tds:
                continue
            primeira = tds[0].get_text(' ', strip=True)
            match = re.match(r'\s*(\d+)\b', primeira)
            if not match:
                continue
            evento = match.group(1)
            texto = ' '.join(
                td.get_text(' ', strip=True) for td in tds
            )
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
        movs.sort(key=lambda m: int(m['evento']))
        return movs

    def _sentenca(self, movs):
        candidatas = []
        for mov in movs:
            up = _norm(mov['texto'])

            # Decisão que resolve os embargos de declaração: é ela que
            # encerra a fase e passa a valer para o trânsito em julgado
            # (o acórdão/sentença anterior fica coberto por ela).
            if (mov.get('categoria') == 'embargos'
                    and any(k in up for k in (
                        'NAO-ACOLHID', 'NAO ACOLHID', 'ACOLHID',
                        'REJEITAD'))):
                candidatas.append(mov)
                continue

            if mov.get('categoria') == 'sentenca':
                candidatas.append(mov)
                continue
            if not any(k in up for k in (
                    'JULGADA', 'SENTENCA', 'HOMOLOG', 'ACORDAO')):
                continue
            if any(k in up for k in (
                    'DECORRIDO PRAZO', 'INTIMA', 'DISPONIBILIZ',
                    'JUNTADA', 'ATO ORDINATORIO')):
                continue
            candidatas.append(mov)
        return candidatas[-1] if candidatas else None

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

    @staticmethod
    def _alvos_nome(nome):
        compacto = _nome_compacto(nome)
        if not compacto:
            return set()
        alvos = {compacto}
        partes = compacto.split()
        if len(partes) >= 2:
            alvos.add(partes[0] + partes[-1])
            alvos.add(partes[0] + (partes[1] if len(partes) > 1 else ''))
        return {a for a in alvos if len(a) >= 6}

    @staticmethod
    def _ultimo_dia_no_texto(texto):
        achados = re.findall(
            r'(?:[uú]ltimo dia|termo final)[^\d]{0,40}'
            r'(\d{1,2}/\d{1,2}/\d{2,4})',
            texto or '', re.I,
        )
        datas = [_data_br(a) for a in achados]
        datas = [d for d in datas if d]
        return max(datas) if datas else None

    def _renuncias_nos_documentos(self, movs, sentenca, partes):
        """Varre petições juntadas depois da sentença por renúncia/dispensa.

        É uma varredura limitada (até 30 documentos) para não tornar a
        análise lenta. O formulário manual continua disponível como fallback.
        """
        if not sentenca:
            return {}
        session = self._sessao()
        if not session:
            return {}
        try:
            from projudi.certidao_sugestao import _texto_documento
        except Exception:
            return {}

        alvos = {
            p['nome']: self._alvos_nome(p['nome'])
            for p in partes if p.get('nome')
        }
        achados = {}
        limite = 30
        for mov in movs:
            if limite <= 0:
                break
            if int(mov['evento']) < int(sentenca['evento']):
                continue
            up = _norm(mov['texto'])
            if not any(k in up for k in (
                    'PETICAO', 'JUNTADA', 'RENUNCIA', 'DISPENSA')):
                continue
            for link in (mov.get('links') or [])[:3]:
                if limite <= 0:
                    break
                if link.startswith('/'):
                    link = 'https://projudi.tjba.jus.br' + link
                limite -= 1
                try:
                    texto = _texto_documento(session, link)
                except Exception:
                    continue
                if not texto:
                    continue
                if not _texto_tem_renuncia_recursal(texto):
                    continue
                compacto = _nome_compacto(texto)
                for nome, nomes in alvos.items():
                    if any(alvo in compacto for alvo in nomes):
                        achados[nome] = mov['evento']
        return achados

    def _intimacao_da_parte(self, movs, nome_parte, sentenca):
        if not sentenca:
            return None
        alvos = self._alvos_nome(nome_parte)
        if not alvos:
            return None
        candidatas = []
        for mov in movs:
            if int(mov['evento']) < int(sentenca['evento']):
                continue
            up = _norm(mov['texto'])
            if not any(k in up for k in ('INTIMA', 'DISPONIBILIZ')):
                continue
            compacto = _nome_compacto(
                f"{mov['texto']} {mov.get('destinatario') or ''}")
            if not any(alvo in compacto for alvo in alvos):
                continue
            data_base = (
                mov.get('data_djen')
                or _data_disponibilizacao(mov['texto'])
                or mov['data'])
            if not data_base:
                continue
            if 'AGUARDANDO DISPONIBILIZACAO' in up:
                # "Juntada de intimação aguardando DJEN" ≠ publicação no DJEN.
                meio = 'intimacao'
            elif (mov.get('data_djen')
                    or mov.get('categoria') == 'disponibilizado no djen'
                    or 'DISPONIBILIZACAO NO DIARIO' in up
                    or 'DJEN' in up):
                meio = 'eletronico'
            else:
                meio = 'intimacao'
            candidatas.append({
                'evento': mov['evento'],
                'data': data_base,
                'meio': meio,
                'texto': mov['texto'][:500],
            })
        if not candidatas:
            return None
        # Prefere a disponibilização no DJEN (marco legal) em vez da
        # juntada da intimação, que é anterior.
        eletronicas = [
            c for c in candidatas if c['meio'] == 'eletronico'
        ]
        lista = eletronicas or candidatas
        lista.sort(key=lambda c: c['data'])
        return lista[0]

    def _status_parte(self, parte, intima, recurso, recorrentes, movs,
                      sentenca=None, renuncia=None):
        nome = parte.get('nome') or ''
        if renuncia:
            data_ren = getattr(renuncia, 'data', None)
            evento_ren = getattr(renuncia, 'evento', None)
            if data_ren:
                explicacao = (
                    'Renúncia/dispensa ao prazo de recurso registrada '
                    f'manualmente em {data_ren:%d/%m/%Y}.')
                evento_info = 'manual'
            else:
                explicacao = (
                    'Renúncia/dispensa ao prazo de recurso identificada '
                    f'na petição do evento {evento_ren or "?"}.')
                evento_info = evento_ren or 'petição'
            return 'RENÚNCIA/DISPENSA', {
                'evento_renuncia': evento_info,
                'data_renuncia': data_ren,
                'explicacao': explicacao,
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
            # Réu revel sem advogado: conta da publicação da sentença
            # registrada no Projudi, não do DJEN.
            if 'REVEL' in _norm(nome) and sentenca and sentenca.get('data'):
                try:
                    from .prazo_service import PrazoService
                    tenant = getattr(self.user, 'tenant', None)
                    svc = (
                        PrazoService.from_db(tenant=tenant)
                        if tenant else PrazoService()
                    )
                    # Sentença em domingo/feriado: a publicação é o
                    # primeiro dia útil seguinte; a contagem começa no
                    # dia útil seguinte à publicação.
                    publicacao = svc._proximo_dia_util(
                        sentenca['data'], incluir=False)
                    prazo = svc.contar_prazo(
                        publicacao, 10, incluir_dia_inicio=False,
                        modo='uteis',
                    )
                    info = {
                        'evento_intimacao': sentenca['evento'],
                        'data_intimacao': publicacao,
                        'data_publicacao': publicacao,
                        'data_inicio_contagem': getattr(
                            prazo, 'data_inicio', None),
                        'ultimo_dia': prazo.ultimo_dia,
                        'decurso': prazo.data_decurso,
                        'meio': 'publicação da sentença no Projudi',
                        'explicacao': (
                            f"Réu revel sem advogado. Sentença no evento "
                            f"{sentenca['evento']} em "
                            f"{sentenca['data']:%d/%m/%Y}; publicação no "
                            f"Projudi em {publicacao:%d/%m/%Y} (primeiro dia "
                            f"útil); início "
                            f"{(getattr(prazo, 'data_inicio', None) or publicacao):%d/%m/%Y}; "
                            f"10 dias úteis; último dia "
                            f"{prazo.ultimo_dia:%d/%m/%Y}; trânsito "
                            f"{prazo.data_decurso:%d/%m/%Y} "
                            f"(art. 436 do CPC)."
                        ),
                    }
                    if prazo.data_decurso <= date.today():
                        return 'TRANSITADO', info
                    return 'PRAZO EM CURSO', info
                except Exception:
                    pass

            # Alguns eventos do Projudi já registram "Decorrido prazo de
            # Advogados de X" com o último dia. Usa isso quando o DJEN
            # não foi localizado pelo nome exato da parte.
            alvos = self._alvos_nome(nome)
            for mov in movs:
                up = _norm(mov['texto'])
                if 'DECORRIDO PRAZO' not in up:
                    continue
                compacto = _nome_compacto(mov['texto'])
                if not any(alvo in compacto for alvo in alvos):
                    continue
                ultimo = self._ultimo_dia_no_texto(mov['texto'])
                if not ultimo:
                    continue
                decurso = ultimo + timedelta(days=1)
                info = {
                    'evento_intimacao': mov['evento'],
                    'ultimo_dia': ultimo,
                    'decurso': decurso,
                    'meio': 'decurso registrado',
                    'explicacao': (
                        f"Evento {mov['evento']} registra o prazo decorrido; "
                        f"último dia {ultimo:%d/%m/%Y}; trânsito "
                        f"{decurso:%d/%m/%Y} (art. 436 do CPC)."
                    ),
                }
                if decurso <= date.today():
                    return 'TRANSITADO', info
                return 'PRAZO EM CURSO', info
            return 'INTIMAÇÃO NÃO LOCALIZADA', {
                'explicacao': (
                    'Não foi localizada a intimação da sentença para esta '
                    'parte, nem evento de prazo decorrido.'),
            }

        try:
            prazo = self.cumprimento.contar_prazo_por_fluxo(
                intima['meio'], intima['data'], 10,
                modo='uteis', tenant=getattr(self.user, 'tenant', None),
            )
        except Exception as exc:
            return 'ERRO NO PRAZO', {'observacao': str(exc)}

        publicacao = getattr(prazo, 'data_publicacao', None)
        inicio = getattr(prazo, 'data_inicio_contagem', None)
        if intima['meio'] == 'eletronico':
            explicacao = (
                f"Sentença no evento {sentenca['evento']} em "
                f"{sentenca['data']:%d/%m/%Y}. DJEN: disponibilização "
                f"{intima['data']:%d/%m/%Y}"
                + (f", publicação {publicacao:%d/%m/%Y}"
                   if publicacao else '')
                + (f", início {inicio:%d/%m/%Y}" if inicio else '')
                + f"; 10 dias úteis; último dia "
                f"{prazo.ultimo_dia:%d/%m/%Y}; trânsito "
                f"{prazo.data_decurso:%d/%m/%Y} (art. 436 do CPC)."
            )
        else:
            meio_txt = {
                'ar': 'AR/Correios',
                'mandado': 'mandado/oficial de justiça',
            }.get(intima['meio'], intima['meio'])
            explicacao = (
                f"Intimação por {meio_txt} em "
                f"{intima['data']:%d/%m/%Y}; início "
                f"{(inicio or intima['data']):%d/%m/%Y}; 10 dias úteis; "
                f"último dia {prazo.ultimo_dia:%d/%m/%Y}; trânsito "
                f"{prazo.data_decurso:%d/%m/%Y} (art. 436 do CPC)."
            )
        info = {
            'evento_intimacao': intima['evento'],
            'data_intimacao': intima['data'],
            'data_publicacao': publicacao,
            'data_inicio_contagem': inicio,
            'ultimo_dia': prazo.ultimo_dia,
            'decurso': prazo.data_decurso,
            'meio': intima['meio'],
            'eletronico': intima['meio'] == 'eletronico',
            'explicacao': explicacao,
        }
        if prazo.data_decurso <= date.today():
            return 'TRANSITADO', info
        return 'PRAZO EM CURSO', info

    def _status_geral(self, partes):
        status = {p['status'] for p in partes}
        if status <= {'TRANSITADO', 'RENÚNCIA/DISPENSA'}:
            return 'TRANSITADO'
        return 'NÃO TRANSITADO'
