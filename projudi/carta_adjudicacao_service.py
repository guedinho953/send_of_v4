"""Carta de Adjudicação — leitura do evento e montagem do documento.

Fluxo:
  1. localiza o processo no Projudi;
  2. abre o DadosProcesso e localiza o evento indicado;
  3. baixa o PDF do evento (corrigindo downloadarquivo → DownloadArquivo);
  4. extrai o texto e a imagem da página (para documentos digitalizados);
  5. tenta reconhecer os bens; se a página for manuscrita, o usuário
     confere/edita a lista no formulário;
  6. monta a carta no modelo do Juizado.

Nesta versão local o formulário gera/salva a carta e o mandado de
entrega; a expedição automática no Projudi fica em etapa separada.
"""
import base64
import io
import re
import unicodedata

from .services import ProjudiService
from .processo_lookup import localizar_processo


def _norm(texto):
    texto = unicodedata.normalize('NFKD', str(texto or ''))
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', texto).strip()


def _valor_float(texto):
    bruto = str(texto or '').replace('R$', '').strip()
    bruto = bruto.replace('.', '').replace(',', '.')
    m = re.search(r'\d+(?:\.\d+)?', bruto)
    return float(m.group(0)) if m else 0.0


def _fmt_valor(valor):
    try:
        return f'{float(valor):,.2f}'.replace(',', 'X').replace(
            '.', ',').replace('X', '.')
    except (TypeError, ValueError):
        return '0,00'


def _limpar_nome(nome):
    nome = re.sub(
        r'\s*Processo\(s\)\s*Distribu[ií]do\(s\)\s*$',
        '',
        str(nome or ''),
        flags=re.I,
    )
    return re.sub(r'\s+', ' ', nome).strip()


def _endereco_parte(parte):
    if not parte:
        return ''
    endereco = ''
    if parte.get('endereco'):
        endereco = str(parte['endereco']).strip()
    else:
        campos = (
            'logradouro', 'numero', 'complemento', 'bairro',
            'cidade', 'uf', 'cep',
        )
        vals = [str(parte[c]).strip() for c in campos if parte.get(c)]
        endereco = ', '.join(vals)
    return re.sub(r'^\s*ENDERE[ÇC]O\s+', '', endereco, flags=re.I).strip()


def _item(qtd, descricao, valor_txt):
    valor = _valor_float(valor_txt)
    descricao = re.sub(r'\s+', ' ', descricao or '').strip(' -;')
    if not descricao or valor <= 0:
        return None
    try:
        quantidade = int(re.sub(r'\D', '', str(qtd)) or 1)
    except ValueError:
        quantidade = 1
    return {
        'quantidade': quantidade,
        'descricao': descricao,
        'valor': valor,
        'valor_fmt': _fmt_valor(valor),
    }


def parse_bens(texto):
    """Converte a lista de bens em itens.

    Aceita o formato manual (um por linha):
        02; Ar Condicionado Split Gree 12000, 220w; 2.800,00
    e também tenta reconhecer o texto de PDFs digitais:
        02 Ar Condicionado ... R$ 2.800,00
    inclusive com a descrição quebrada em várias linhas.
    """
    itens = []
    buffer = None

    for linha in str(texto or '').splitlines():
        linha = re.sub(r'\s+', ' ', linha).strip()
        if not linha:
            continue
        low = linha.lower()
        if 'valor total' in low or 'total da avalia' in low:
            buffer = None
            continue

        # Formato manual com ponto e vírgula.
        partes = [p.strip() for p in re.split(r'\s*;\s*', linha)]
        if len(partes) >= 3:
            item = _item(partes[0], '; '.join(partes[1:-1]), partes[-1])
            if item:
                itens.append(item)
            buffer = None
            continue

        # Linha que começa com quantidade.
        m_qtd = re.match(r'^(\d{1,3})\s*[xX]?\s+(.*)$', linha)
        if m_qtd:
            qtd, resto = m_qtd.groups()
            m_val = re.search(r'R?\$?\s*([\d.]+,\d{2})\s*$', resto)
            if m_val:
                desc = resto[:m_val.start()]
                item = _item(qtd, desc, m_val.group(1))
                if item:
                    itens.append(item)
                buffer = None
            else:
                buffer = {'qtd': qtd, 'desc': resto}
            continue

        # Continuação da descrição anterior até achar o valor.
        if buffer:
            m_val = re.search(r'R?\$?\s*([\d.]+,\d{2})\s*$', linha)
            if m_val:
                desc = buffer['desc'] + ' ' + linha[:m_val.start()]
                item = _item(buffer['qtd'], desc, m_val.group(1))
                if item:
                    itens.append(item)
                buffer = None
            else:
                buffer['desc'] += ' ' + linha

    return itens


def parse_total(texto):
    """Tenta ler o total de avaliação do texto do PDF."""
    m = re.search(
        r'(?:valor\s+total|total\s+da\s+avalia[çc][ãa]o)'
        r'.{0,120}?R?\$?\s*([\d.]+,\d{2})',
        str(texto or ''),
        re.I | re.S,
    )
    return _valor_float(m.group(1)) if m else 0.0


def bens_para_texto(itens):
    linhas = []
    for item in itens or []:
        linhas.append(
            f"{item['quantidade']:02d}; {item['descricao']}; "
            f"{item['valor_fmt']}"
        )
    return '\n'.join(linhas)


class CartaAdjudicacaoService:
    def __init__(self, user):
        self.user = user
        self.projudi = ProjudiService(user)

    def _session(self):
        result = self.projudi._get_session_from_cookies()
        if not result:
            raise Exception(
                'Sessão do Projudi não disponível. Sincronize primeiro.')
        return result[0]

    def carregar_processo(self, numero):
        achado = localizar_processo(self.user, numero)
        if not achado:
            raise Exception('Processo não localizado no Projudi.')
        session = self._session()
        resp = session.get(achado['url'], timeout=30)
        if resp.status_code != 200:
            raise Exception(
                f'Erro ao abrir o processo: HTTP {resp.status_code}')
        if 'sessão expirou' in resp.text.lower():
            raise Exception('Sessão do Projudi expirada. Sincronize.')

        from projudiProcessNavigator import ProcessoParser

        parser = ProcessoParser(resp.text)
        partes = parser.extrair_partes(parser.soup) or []
        exequente = next(
            (p for p in partes if _norm(
                p.get('tipo') or p.get('papel') or '') in (
                    'EXEQUENTE', 'PROMOVENTE', 'AUTOR', 'REQUERENTE')),
            partes[0] if partes else None,
        )
        executado = next(
            (p for p in partes if _norm(
                p.get('tipo') or p.get('papel') or '') in (
                    'EXECUTADO', 'PROMOVIDO', 'REU', 'REU')),
            partes[-1] if partes else None,
        )
        return {
            'numero': numero,
            'numero_interno': achado.get('numero_interno') or '',
            'url': achado['url'],
            'partes': partes,
            'exequente': _limpar_nome(
                (exequente or {}).get('nome') or ''),
            'executado': _limpar_nome(
                (executado or {}).get('nome') or ''),
            # Por padrão o destinatário/endereço é o EXECUTADO: é onde
            # os bens foram buscados. O exequente continua no campo dele.
            'destinatario': _limpar_nome(
                (executado or {}).get('nome') or ''),
            'endereco': _endereco_parte(executado or {}),
        }

    def extrair_evento(self, processo_url, evento, pagina):
        """Baixa o PDF do evento e devolve texto + imagem da página."""
        session = self._session()
        resp = session.get(processo_url, timeout=30)
        if resp.status_code != 200:
            raise Exception(
                f'Erro ao abrir o processo: HTTP {resp.status_code}')
        if 'sessão expirou' in resp.text.lower():
            raise Exception('Sessão do Projudi expirada. Sincronize.')

        from projudiProcessNavigator import ProcessoParser

        parser = ProcessoParser(resp.text)
        movs, _ = parser.extrair_movimentacoes()
        alvo = next(
            (m for m in movs
             if str(m.get('evento')) == str(evento).strip()),
            None,
        )
        if alvo is None:
            raise Exception(f'Evento {evento} não encontrado no processo.')

        docs = alvo.get('documentos') or []
        if not docs:
            raise Exception('O evento não tem documento para baixar.')

        url = docs[0].get('url') or ''
        if not url:
            raise Exception('Documento do evento sem URL.')
        if '/downloadarquivo?' in url:
            url = url.replace('/downloadarquivo?', '/DownloadArquivo?')

        pdf = session.get(url, timeout=90)
        if pdf.status_code != 200:
            raise Exception(
                f'Erro ao baixar o documento: HTTP {pdf.status_code}')
        if pdf.content[:4] != b'%PDF':
            raise Exception('O arquivo do evento não é um PDF.')

        try:
            import fitz
        except ImportError:
            import pymupdf as fitz

        doc = fitz.open(stream=pdf.content, filetype='pdf')
        total = len(doc)
        try:
            idx = max(0, min(int(pagina or 1) - 1, total - 1))
        except (TypeError, ValueError):
            idx = 0
        page = doc[idx]
        texto = page.get_text() or ''
        imagem = ''
        imagem_mime = 'png'
        try:
            pix = page.get_pixmap(dpi=125)
            try:
                dados_img = pix.tobytes('jpeg', jpg_quality=72)
                imagem_mime = 'jpeg'
            except Exception:
                dados_img = pix.tobytes('png')
                imagem_mime = 'png'
            imagem = base64.b64encode(dados_img).decode('ascii')
        except Exception:
            pass

        return {
            'texto': texto,
            'imagem_base64': imagem,
            'imagem_mime': imagem_mime,
            'pagina': idx + 1,
            'total_paginas': total,
            'evento': str(evento),
            'ato': alvo.get('ato') or '',
            'data_evento': alvo.get('data_texto') or '',
            'documento': docs[0].get('nome') or '',
        }

    def listar_fila(self, tipo='cartaAdju'):
        from .mandado_service import MandadoService

        svc = MandadoService(self.user)
        try:
            return svc.listar_pendentes_projudi(tipo=tipo)
        finally:
            try:
                svc.fechar()
            except Exception:
                pass

    def preparar(self, numero, evento='', pagina=1):
        proc = self.carregar_processo(numero)
        extra = None
        erro = ''
        if evento:
            try:
                extra = self.extrair_evento(
                    proc['url'], evento, pagina)
            except Exception as exc:
                erro = str(exc)
        from .models import BensEventoAdjudicacao

        texto_evento = (extra or {}).get('texto') or ''
        cache = None
        if evento:
            cache = BensEventoAdjudicacao.objects.filter(
                processo=numero,
                evento=str(evento).strip(),
                pagina=pagina,
            ).first()

        if cache and (cache.bens_texto or '').strip():
            # Transcrição já confirmada/editada pelo usuário: tem
            # prioridade sobre a leitura automática do PDF.
            itens = parse_bens(cache.bens_texto)
            bens_texto = cache.bens_texto
            total = _valor_float(cache.valor_total) or sum(
                i['valor'] for i in itens)
            valor_extenso = cache.valor_extenso or ''
            total_doc = _valor_float(cache.valor_total)
            origem = 'cache'
        else:
            itens = parse_bens(texto_evento)
            total_doc = parse_total(texto_evento)
            total = total_doc or sum(i['valor'] for i in itens)
            bens_texto = bens_para_texto(itens)
            valor_extenso = ''
            origem = 'pdf' if itens else ''

        return {
            'processo': proc,
            'evento': extra,
            'erro_evento': erro,
            'bens': itens,
            'bens_auto': bool(itens),
            'bens_origem': origem,
            'total_documento': _fmt_valor(total_doc) if total_doc else '',
            'bens_texto': bens_texto,
            'valor_total': _fmt_valor(total),
            'valor_extenso': valor_extenso,
        }
