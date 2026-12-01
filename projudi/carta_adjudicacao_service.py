"""Carta de Adjudicação — leitura do evento e montagem do documento.

Fluxo:
  1. localiza o processo no Projudi;
  2. abre o DadosProcesso e localiza o evento indicado;
  3. baixa o PDF do evento (corrigindo downloadarquivo → DownloadArquivo);
  4. extrai o texto e a imagem da página (para documentos digitalizados);
  5. tenta reconhecer os bens; se a página for manuscrita, o usuário
     confere/edita a lista no formulário;
  6. monta a carta no modelo do Juizado.
"""
import base64
import io
import re
import unicodedata

from base.utils import format_process_number, normalize_process_number
from .services import ProjudiService
from .processo_lookup import localizar_processo


def _norm(texto):
    texto = unicodedata.normalize('NFKD', str(texto or ''))
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', texto).strip()


def _valor_float(texto):
    bruto = str(texto or '').replace('R$', '').strip()
    # A mesma linha pode trazer valor unitário e valor total. O que
    # interessa para a carta é o último valor monetário (o total do bem).
    valores = re.findall(r'\d+(?:\.\d+)?,\d{2}', bruto)
    if not valores:
        return 0.0
    try:
        return float(valores[-1].replace('.', '').replace(',', '.'))
    except ValueError:
        return 0.0


def _fmt_valor(valor):
    try:
        return f'{float(valor):,.2f}'.replace(',', 'X').replace(
            '.', ',').replace('X', '.')
    except (TypeError, ValueError):
        return '0,00'


def _numero_processo_exibicao(numero):
    """Formata CNJ quando vier só com os dígitos."""
    digitos = normalize_process_number(numero)
    if len(digitos) in (17, 20):
        return format_process_number(digitos.zfill(20))
    return numero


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
    descricao = re.sub(r'\s+', ' ', descricao or '').strip(' -;,')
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
        linha = re.sub(r'^[-•*]\s*', '', linha)
        if not linha:
            continue
        low = linha.lower()
        if re.match(
                r'^(?:valor\s+total|total\s+da\s+avalia[çc][ãa]o)',
                linha, re.I):
            buffer = None
            continue

        # Formato manual com ponto e vírgula, pipe ou tab.
        partes = [
            p.strip() for p in re.split(r'\s*[;|]\s*|\t+', linha)
        ]
        partes = [p for p in partes if p]
        if len(partes) >= 3:
            item = _item(partes[0], '; '.join(partes[1:-1]), partes[-1])
            if item:
                itens.append(item)
            buffer = None
            continue
        if len(partes) == 2:
            # Aceita também "01. Descrição; valor" ou "Descrição; valor"
            # (quantidade padrão 1).
            qtd = 1
            descricao = partes[0]
            m_desc = re.match(
                r'^(\d{1,3})\s*(?:[\.\)\-–—:º°]+)?\s*(.+)$',
                descricao,
            )
            if m_desc:
                qtd = int(m_desc.group(1))
                descricao = m_desc.group(2)
            item = _item(qtd, descricao, partes[1])
            if item:
                itens.append(item)
                buffer = None
                continue

        # Linha que começa com quantidade. Aceita "01", "1.", "1)",
        # "1 -" e "1º".
        m_qtd = re.match(
            r'^(\d{1,3})(?:\s*[\.\)\-–—:º°]+\s*|\s+)'
            r'(?:[xX]\s*)?(.+)$',
            linha,
        )
        if m_qtd:
            qtd, resto = m_qtd.groups()
            resto = resto.lstrip(' -–—:')
            valores = re.findall(
                r'R?\$?\s*\d+(?:\.\d+)?,\d{2}', resto)
            if valores:
                # Se houver "valor unitário" e "valor total" na mesma
                # linha, usa o último (total do bem) e mantém só a
                # descrição antes do primeiro marcador de valor.
                desc = re.split(
                    r'(?i)\bvalor\s+(?:unit[aá]rio|total)\b',
                    resto,
                )[0]
                desc = re.sub(
                    r'(?i)\s*[-–—]?\s*R?\$?\s*[\d.]+,\d{2}.*$',
                    '', desc,
                )
                item = _item(qtd, desc, valores[-1])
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
            continue

        # Último recurso: "descrição ... R$ 2.800,00" sem quantidade.
        # Evita capturar linhas de cabeçalho/rodapé.
        valores = re.findall(
            r'R?\$?\s*\d+(?:\.\d+)?,\d{2}', linha)
        if valores:
            desc = re.split(
                r'(?i)\bvalor\s+(?:unit[aá]rio|total)\b',
                linha,
            )[0]
            desc = re.split(
                r'R?\$?\s*\d+(?:\.\d+)?,\d{2}', desc)[0]
            desc = desc.strip(' -–—:;')
            if len(desc) >= 4 and not any(
                    k in low for k in (
                        'processo', 'executado', 'exequente',
                        'depositário', 'depositario',
                    )):
                item = _item(1, desc, valores[-1])
                if item:
                    itens.append(item)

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
        numero = _numero_processo_exibicao(numero)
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

    def expedir(
            self, cod_cumprimento=None, documento_id=None,
            tipo='cartaAdju', template_nome='Carta de Adjudicação',
            processo_numero='', simular=False, headless=False):
        """Expede carta/mandado no Projudi: Redigir sem AR → FCKeditor → Registrar.

        Usa o ``GeneratedDocument`` mais recente do processo com o modelo
        indicado. É o mesmo fluxo do ``expedir_oficios_por_tipo.py``.

        Com ``simular=True`` o HTML é colado no editor, mas Submeter/Registrar
        NÃO são clicados; nada é gerado no Projudi.
        """
        tipo = tipo if tipo in ('mandado', 'cartaAdju') else 'cartaAdju'
        from processes.models import (
            DocumentTemplate,
            GeneratedDocument,
            Process,
        )

        cod = str(cod_cumprimento or '').strip()
        processo_numero = _numero_processo_exibicao(
            str(processo_numero or '').strip())
        if not cod and not processo_numero:
            raise Exception(
                'Informe o código do cumprimento ou o processo.')

        # Descobre o processo pela fila do Projudi.
        itens = self.listar_fila(tipo)
        item = None
        if cod:
            item = next(
                (i for i in itens
                 if str(i.get('cod_cumprimento')) == cod),
                None,
            )
            if item is None:
                raise Exception(
                    'Carta não encontrada na fila atual do Projudi.')
        else:
            digitos_busca = normalize_process_number(
                processo_numero).zfill(20)
            item = next(
                (i for i in itens
                 if normalize_process_number(
                     i.get('numero_processo_cnj') or '').zfill(20)
                 == digitos_busca),
                None,
            )
            if item is None:
                raise Exception(
                    'Não encontrei a carta pendente deste processo.')
            cod = str(item.get('cod_cumprimento') or '')

        processo_numero = (
            item.get('numero_processo_cnj') or processo_numero or '')
        digitos = normalize_process_number(processo_numero)
        digitos20 = digitos.zfill(20)
        processo_interno = str(item.get('processo') or '').strip()
        from django.db.models import Q
        processos = Process.objects.filter(
            Q(number_normalized__in=[
                digitos20, digitos20.lstrip('0'), digitos,
            ])
            | Q(number__in=[
                processo_numero,
                format_process_number(digitos20),
                digitos20.lstrip('0'),
                digitos,
            ])
        )
        if processo_interno:
            processos = processos | Process.objects.filter(
                projudi_url__icontains=(
                    f'numeroProcesso={processo_interno}'))
        proc = processos.distinct().first()
        if proc is None:
            raise Exception(
                f'Processo {processo_numero} não cadastrado no banco.')

        template = DocumentTemplate.objects.filter(
            template_type='mandado',
            active=True,
            name__icontains=template_nome,
        ).order_by('-id').first()

        qs = GeneratedDocument.objects.filter(process__in=processos)
        if template:
            qs = qs.filter(template=template)
        if documento_id:
            qs = qs.filter(id=documento_id)
        doc = qs.order_by('-id').first()
        if doc is None or not (doc.html_content or '').strip():
            raise Exception(
                'Gere e salve a carta antes de expedir.')

        result = self.projudi._get_session_from_cookies()
        if not result:
            raise Exception(
                'Sessão do Projudi não disponível. Sincronize primeiro.')
        _, cookies = result

        import time
        from playwright.sync_api import sync_playwright
        from .playwright_firefox import launch_firefox

        url_lista = (
            'https://projudi.tjba.jus.br/projudi/listagens/'
            f'CumprimentoCartorio?tipo={tipo}&acao=expedir'
        )
        form_name = f'formCumprimento{cod}'

        js_redigir = r'''(name) => {
            const form = document.forms[name];
            if (!form) return {ok: false, motivo: 'form não encontrado'};
            const links = Array.from(document.querySelectorAll('a'));
            const link = links.find(a => {
                const texto = (a.innerText || '').trim();
                const href = a.getAttribute('href')
                    || a.getAttribute('onclick') || '';
                return texto === 'Redigir sem AR' && href.includes(name);
            });
            if (link) {
                link.click();
                return {ok: true, via: 'link Redigir sem AR'};
            }
            if (form.gerarar) {
                form.gerarar.value = 'false';
            } else {
                const input = document.createElement('input');
                input.type = 'hidden';
                input.name = 'gerarar';
                input.value = 'false';
                form.appendChild(input);
            }
            form.submit();
            return {ok: true, via: 'submit do form'};
        }'''

        js_colar = r'''(html) => {
            function acharEditor() {
                try {
                    return FCKeditorAPI.GetInstance('FCKeditor1');
                } catch (e) {
                    try {
                        return window.parent.FCKeditorAPI
                            .GetInstance('FCKeditor1');
                    } catch (e2) {
                        return null;
                    }
                }
            }
            function htmlAtual(ed) {
                try { return ed.GetHTML(); } catch (e) { return ''; }
            }
            function limpar(ed) {
                try { ed.SetHTML(''); } catch (e) {}
                try {
                    const doc = ed.EditorDocument
                        || (ed.EditorWindow && ed.EditorWindow.document);
                    if (doc && doc.body) {
                        doc.body.innerHTML = '';
                    }
                } catch (e) {}
            }
            function ajustarLogo(novo, original) {
                const logoPadrao = (
                    'https://projudi.tjba.jus.br/projudi/imagens/'
                    + 'brasaoPetroBranco.jpg'
                );
                const brasao = (original || '').match(
                    /<img[^>]+src=["'][^"']*brasao[^"']*["'][^>]*>/i);
                if (brasao && brasao[0]) {
                    return novo.replace(
                        /<img[^>]+src=["']data:image[^"']*["'][^>]*>/i,
                        brasao[0]
                    );
                }
                return novo.replace(
                    /(<img[^>]+src=["'])data:image[^"']*(["'][^>]*>)/i,
                    '$1' + logoPadrao + '$2'
                );
            }

            const ed = acharEditor();
            if (!ed) {
                const ifr = document.querySelector(
                    'iframe[title*="editor"], iframe[src*="FCKeditor"]');
                if (ifr) {
                    const doc = ifr.contentDocument
                        || ifr.contentWindow.document;
                    const body = doc.querySelector('body');
                    if (body) {
                        const original = body.innerHTML || '';
                        const novo = ajustarLogo(html, original);
                        body.innerHTML = '';
                        body.innerHTML = novo;
                        return 'OK iframe';
                    }
                }
                return 'ERRO: editor não encontrado';
            }

            const original = htmlAtual(ed);
            const novo = ajustarLogo(html, original);
            limpar(ed);
            ed.SetHTML(novo);
            try { ed.Focus(); } catch (e) {}
            return 'OK';
        }'''

        browser = None
        try:
            with sync_playwright() as pw:
                browser = launch_firefox(
                    pw, slow_mo=300, headless=headless)
                ctx = browser.new_context(
                    viewport={'width': 1500, 'height': 950},
                    locale='pt-BR',
                )
                ctx.add_cookies([
                    {
                        'name': str(k),
                        'value': str(v),
                        'domain': 'projudi.tjba.jus.br',
                        'path': '/',
                    }
                    for k, v in cookies.items()
                ])
                page = ctx.new_page()
                page.on('dialog', lambda dialog: dialog.accept())
                page.goto(url_lista, wait_until='networkidle',
                          timeout=60000)
                time.sleep(2)

                if 'expirou' in (page.title() or '').lower():
                    raise Exception(
                        'Sessão do Projudi expirada. Sincronize.')

                resultado = page.evaluate(js_redigir, form_name)
                if not resultado.get('ok'):
                    raise Exception(
                        'Não encontrei o formulário da carta: '
                        + str(resultado.get('motivo') or ''))
                time.sleep(4)

                if 'ExpedirCumprimento' not in page.url:
                    raise Exception(
                        'O Projudi não abriu o editor da carta.')

                try:
                    page.wait_for_function(
                        "() => !!(window.FCKeditorAPI || "
                        "document.querySelector('iframe[src*=\"FCKeditor\"]'))",
                        timeout=15000,
                    )
                except Exception:
                    pass

                colou = page.evaluate(
                    js_colar, doc.html_content)
                if str(colou).startswith('ERRO'):
                    raise Exception(f'FCKeditor: {colou}')
                time.sleep(2)

                if simular:
                    return {
                        'sucesso': True,
                        'simulado': True,
                        'documento_id': doc.id,
                        'processo': processo_numero,
                        'cod_cumprimento': cod,
                        'mensagem': (
                            'Simulação concluída: o HTML foi colado no '
                            'editor, mas Submeter/Registrar não foram '
                            'clicados. Nada foi gerado.'),
                    }

                submeter = page.locator(
                    'input[src*="bot-submeter"]').first
                if not submeter.count():
                    submeter = page.locator(
                        "input[value='Submeter']").first
                if not submeter.count():
                    submeter = page.locator('input[type="image"]').first
                if not submeter.count():
                    raise Exception('Botão Submeter não encontrado.')
                submeter.scroll_into_view_if_needed()
                time.sleep(1)
                submeter.click()
                time.sleep(5)
                try:
                    page.wait_for_load_state('networkidle', timeout=10000)
                except Exception:
                    pass

                registrar = page.locator(
                    "input[value='Registrar'], "
                    "button:has-text('Registrar'), "
                    "input[src*='registrar']").first
                if not registrar.count():
                    raise Exception(
                        'Botão Registrar não encontrado após Submeter.')
                registrar.scroll_into_view_if_needed()
                time.sleep(1)
                registrar.click()
                time.sleep(4)

                try:
                    doc.exported_to_projudi = True
                    doc.save(update_fields=['exported_to_projudi'])
                except Exception:
                    pass

                return {
                    'sucesso': True,
                    'documento_id': doc.id,
                    'processo': processo_numero,
                }
        finally:
            if browser:
                try:
                    browser.close()
                except Exception:
                    pass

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

    def bens_do_processo(self, numero, evento='', pagina=1):
        """Melhor transcrição de bens do processo (independente do ato).

        O cache é vinculado ao número do processo, não ao evento/documento.
        Assim carta, mandado de entrega e o futuro edital reutilizam a
        mesma lista. Se ``evento``/``pagina`` forem informados, o cache do
        mesmo evento tem prioridade; depois vale a lista mais completa.
        """
        from .models import BensEventoAdjudicacao

        digitos_proc = normalize_process_number(numero).lstrip('0')
        if not digitos_proc:
            return None

        candidatos = []
        for candidato in BensEventoAdjudicacao.objects.all():
            if not (candidato.bens_texto or '').strip():
                continue
            cand_digitos = normalize_process_number(
                candidato.processo).lstrip('0')
            if cand_digitos != digitos_proc:
                continue
            itens_cache = parse_bens(candidato.bens_texto)
            mesmo_evento = (
                bool(evento)
                and str(candidato.evento) == str(evento).strip()
                and int(candidato.pagina or 1) == int(pagina or 1)
            )
            candidatos.append((
                bool(mesmo_evento),
                len(itens_cache),
                sum(i.get('valor') or 0 for i in itens_cache),
                candidato.updated_at,
                candidato,
            ))

        if not candidatos:
            return None
        candidatos.sort(reverse=True)
        cache = candidatos[0][4]
        itens = parse_bens(cache.bens_texto)
        return {
            'bens_texto': cache.bens_texto,
            'bens': itens,
            'valor_total': (
                cache.valor_total
                or _fmt_valor(sum(i['valor'] for i in itens))
            ),
            'valor_extenso': cache.valor_extenso or '',
            'evento': cache.evento or '',
            'pagina': cache.pagina or 1,
        }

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
        texto_evento = (extra or {}).get('texto') or ''
        cache = self.bens_do_processo(
            proc.get('numero') or numero,
            evento=evento,
            pagina=pagina,
        )

        if cache:
            # Transcrição já confirmada/editada pelo usuário: tem
            # prioridade sobre a leitura automática do PDF.
            itens = cache['bens']
            bens_texto = cache['bens_texto']
            total = (
                _valor_float(cache['valor_total'])
                or sum(i['valor'] for i in itens)
            )
            valor_extenso = cache['valor_extenso']
            total_doc = _valor_float(cache['valor_total'])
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
