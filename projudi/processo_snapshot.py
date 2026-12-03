"""Importa um espelho do Projudi já baixado (PDF + HTML), sem acessar o site.

O PDF traz os documentos e o texto; o HTML da página DadosProcesso traz a
linha do tempo com os números de evento. O resultado é um snapshot local em
JSON, usado depois por prévias, RAG e conferência.
"""

from __future__ import annotations

import csv
import html
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup


CNJ_RE = re.compile(r'\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b')


def _texto_html(caminho: Path) -> str:
    bruto = caminho.read_bytes()
    for encoding in ('utf-8', 'windows-1252', 'latin-1'):
        try:
            return bruto.decode(encoding)
        except UnicodeDecodeError:
            continue
    return bruto.decode('utf-8', errors='replace')


def _numero_processo(texto: str) -> str:
    achado = CNJ_RE.search(texto or '')
    return achado.group(0) if achado else ''


def _primeiro(texto: str, padrao: str) -> str:
    achado = re.search(padrao, texto or '', re.I | re.S)
    if not achado:
        return ''
    return ' '.join(achado.group(1).split())


_ROTULOS = (
    'Classe', 'Assunto', 'Prioridade', 'Segredo de Justiça',
    'Data da Distribuição', 'Valor da Causa',
)


def _campo(texto: str, rotulo: str) -> str:
    """Lê um campo até o próximo rótulo conhecido ou fim de linha."""
    proximos = '|'.join(re.escape(r) for r in _ROTULOS if r != rotulo)
    padrao = (
        rf'{re.escape(rotulo)}:\s*(.+?)'
        rf'(?=\s+(?:{proximos}):|\n|$)'
    )
    return _primeiro(texto, padrao)


def ler_html(caminho: Path) -> dict:
    """Extrai processo, partes e eventos da página DadosProcesso."""
    texto = _texto_html(caminho)
    soup = BeautifulSoup(texto, 'html.parser')
    corpo = soup.body.get_text(' ', strip=True) if soup.body else ''
    eventos = []
    vistos = {}
    for tr in soup.find_all('tr'):
        tds = tr.find_all('td', recursive=False)
        if len(tds) < 4:
            continue
        numero = ' '.join(tds[0].get_text(' ', strip=True).split())
        if not numero.isdigit():
            continue
        descricao = ' '.join(tds[1].get_text(' ', strip=True).split())
        data = ' '.join(tds[2].get_text(' ', strip=True).split())
        responsavel = ' '.join(tds[3].get_text(' ', strip=True).split())
        docs_evento = []
        for link in tr.find_all('a', href=True):
            if 'DownloadArquivo' in link['href']:
                achado = re.search(r'arquivo=(\d+)', link['href'])
                if achado:
                    docs_evento.append(achado.group(1))
        item = {
            'evento': int(numero),
            'data': data,
            'descricao': descricao,
            'responsavel': responsavel,
            'documentos': list(dict.fromkeys(docs_evento)),
        }
        # A página repete a linha em tabelas aninhadas. Fica com a versão
        # mais completa de cada evento.
        anterior = vistos.get(item['evento'])
        if anterior is None or len(descricao) > len(anterior['descricao']):
            vistos[item['evento']] = item
        elif anterior is not None:
            for doc_id in item['documentos']:
                if doc_id not in anterior['documentos']:
                    anterior['documentos'].append(doc_id)
    eventos = sorted(vistos.values(), key=lambda e: e['evento'], reverse=True)

    documentos = []
    for link in soup.find_all('a', href=True):
        href = link['href']
        if 'DownloadArquivo' in href:
            ident = ''
            achado = re.search(r'arquivo=(\d+)', href)
            if achado:
                ident = achado.group(1)
            nome = ' '.join(link.get_text(' ', strip=True).split())
            if nome or ident:
                documentos.append({'id': ident, 'nome': nome, 'url': href})

    return {
        'fonte': 'html',
        'arquivo': str(caminho),
        'processo': _numero_processo(corpo),
        'classe': _campo(corpo, 'Classe'),
        'assunto': _campo(corpo, 'Assunto'),
        'distribuicao': _campo(corpo, 'Data da Distribuição'),
        'eventos': eventos,
        'documentos': documentos,
        'texto': corpo,
    }


def ler_pdf(caminho: Path) -> dict:
    """Extrai o texto e os dados básicos do PDF do processo."""
    import pymupdf

    doc = pymupdf.open(str(caminho))
    paginas = []
    try:
        for pagina in doc:
            paginas.append(pagina.get_text() or '')
    finally:
        doc.close()
    texto = '\n'.join(paginas)
    indice = ler_indice_pdf(texto)
    paginas_doc = {}
    for numero_pagina, texto_pagina in enumerate(paginas, start=1):
        for achado in re.finditer(
                r'Id\.\s*(\d+)\s*-\s*Pág\.\s*(\d+)', texto_pagina):
            ident = achado.group(1)
            paginas_doc.setdefault(ident, set()).add(numero_pagina)
    for doc_id, nums in paginas_doc.items():
        paginas_doc[doc_id] = sorted(nums)
    for item in indice:
        item['paginas'] = paginas_doc.get(item['id'], [])
    return {
        'fonte': 'pdf',
        'arquivo': str(caminho),
        'paginas': len(paginas),
        'processo': _numero_processo(texto),
        'classe': _campo(texto, 'Classe'),
        'assunto': _campo(texto, 'Assunto'),
        'distribuicao': _campo(texto, 'Data da Distribuição'),
        'texto': texto,
        'documentos': indice,
    }


def ler_indice_pdf(texto: str) -> list[dict]:
    """Lê a tabela 'Índice de Documentos' do PDF completo."""
    inicio = texto.find('Índice de Documentos')
    if inicio < 0:
        return []
    fim = texto.find('\nId.', inicio + 20)
    bloco = texto[inicio:fim if fim > 0 else None]
    linhas = [linha.strip() for linha in bloco.splitlines() if linha.strip()]
    documentos = []
    i = 0
    while i < len(linhas):
        linha = linhas[i]
        if not re.fullmatch(r'\d{8,}', linha):
            i += 1
            continue
        item = {'id': linha, 'data': '', 'nome': '', 'tipo': '', 'paginas': []}
        if i + 1 < len(linhas):
            achado = re.match(
                r'(\d{2}/\d{2}/\d{4} \d{2}:\d{2})\s*(.*)',
                linhas[i + 1],
            )
            if achado:
                item['data'] = achado.group(1)
                item['nome'] = achado.group(2).strip()
                i += 1
        if i + 1 < len(linhas):
            proxima = linhas[i + 1]
            if (not re.fullmatch(r'\d{8,}', proxima)
                    and not re.match(r'\d{2}/\d{2}/\d{4}', proxima)):
                item['tipo'] = proxima
                i += 1
        documentos.append(item)
        i += 1
    return documentos


def montar_snapshot(pdf: Path | None = None,
                    html: Path | None = None) -> dict:
    if not pdf and not html:
        raise ValueError('Informe ao menos o PDF ou o HTML do processo.')
    dados_pdf = ler_pdf(pdf) if pdf else {}
    dados_html = ler_html(html) if html else {}
    processo = (
        dados_pdf.get('processo') or dados_html.get('processo') or '')
    eventos = dados_html.get('eventos') or []
    por_id = {}
    for item in dados_pdf.get('documentos') or []:
        por_id[item['id']] = dict(item)
    for item in dados_html.get('documentos') or []:
        ident = item.get('id') or ''
        if not ident:
            continue
        atual = por_id.setdefault(ident, {
            'id': ident, 'data': '', 'nome': '', 'tipo': '', 'paginas': [],
        })
        if item.get('nome') and not atual.get('nome'):
            atual['nome'] = item['nome']
        if item.get('url'):
            atual['url'] = item['url']
    for evento in eventos:
        for ident in evento.get('documentos') or []:
            atual = por_id.setdefault(ident, {
                'id': ident, 'data': '', 'nome': '', 'tipo': '', 'paginas': [],
            })
            atual.setdefault('eventos', []).append(evento['evento'])
    documentos = list(por_id.values())
    return {
        'processo': processo,
        'classe': dados_pdf.get('classe') or dados_html.get('classe') or '',
        'assunto': dados_pdf.get('assunto') or dados_html.get('assunto') or '',
        'distribuicao': (
            dados_pdf.get('distribuicao')
            or dados_html.get('distribuicao') or ''),
        'pdf': dados_pdf.get('arquivo') or '',
        'html': dados_html.get('arquivo') or '',
        'paginas_pdf': dados_pdf.get('paginas') or 0,
        'eventos': eventos,
        'documentos': documentos,
        'texto_pdf': dados_pdf.get('texto') or '',
        'texto_html': dados_html.get('texto') or '',
    }


def gerar_html_reconstruido(dados: dict) -> str:
    """Monta uma página local com linha do tempo e índice de documentos."""
    processo = html.escape(str(dados.get('processo') or '—'))
    classe = html.escape(str(dados.get('classe') or '—'))
    assunto = html.escape(str(dados.get('assunto') or '—'))
    distribuicao = html.escape(str(dados.get('distribuicao') or '—'))
    linhas_eventos = []
    for item in dados.get('eventos') or []:
        docs = ', '.join(str(x) for x in item.get('documentos') or [])
        linhas_eventos.append(
            '<tr>'
            f'<td>{int(item.get("evento") or 0)}</td>'
            f'<td>{html.escape(str(item.get("data") or ""))}</td>'
            f'<td>{html.escape(str(item.get("descricao") or ""))}</td>'
            f'<td>{html.escape(str(item.get("responsavel") or ""))}</td>'
            f'<td>{html.escape(docs)}</td>'
            '</tr>'
        )
    linhas_documentos = []
    for item in dados.get('documentos') or []:
        paginas = item.get('paginas') or []
        paginas_txt = (
            f'{min(paginas)}–{max(paginas)}' if paginas else '')
        eventos = ', '.join(str(x) for x in item.get('eventos') or [])
        linhas_documentos.append(
            '<tr>'
            f'<td>{html.escape(str(item.get("id") or ""))}</td>'
            f'<td>{html.escape(str(item.get("data") or ""))}</td>'
            f'<td>{html.escape(str(item.get("tipo") or ""))}</td>'
            f'<td>{html.escape(str(item.get("nome") or ""))}</td>'
            f'<td>{html.escape(paginas_txt)}</td>'
            f'<td>{html.escape(eventos)}</td>'
            '</tr>'
        )
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>Processo {processo} — reconstruído</title>
<style>
body {{ font-family: Arial, sans-serif; margin: 24px; color: #1f2937; }}
h1 {{ font-size: 20px; }} h2 {{ font-size: 16px; margin-top: 24px; }}
table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
th, td {{ border: 1px solid #d1d5db; padding: 5px 7px; text-align: left; vertical-align: top; }}
th {{ background: #f3f4f6; }}
.meta {{ background: #f9fafb; border: 1px solid #e5e7eb; padding: 10px; margin-bottom: 14px; }}
.aviso {{ color: #92400e; background: #fffbeb; border: 1px solid #fde68a; padding: 8px; margin-bottom: 14px; }}
</style></head><body>
<h1>Processo {processo} — reconstruído offline</h1>
<div class="meta">
<strong>Classe:</strong> {classe}<br>
<strong>Assunto:</strong> {assunto}<br>
<strong>Distribuição:</strong> {distribuicao}<br>
<strong>Fonte PDF:</strong> {html.escape(str(dados.get('pdf') or '—'))}<br>
<strong>Fonte HTML:</strong> {html.escape(str(dados.get('html') or '—'))}
</div>
<div class="aviso">Documento local para conferência. Não substitui o sistema oficial nem a certidão assinada.</div>
<h2>Linha do tempo — {len(dados.get('eventos') or [])} evento(s)</h2>
<table><thead><tr>
<th>Evento</th><th>Data</th><th>Ato</th><th>Responsável</th><th>Documentos</th>
</tr></thead><tbody>{''.join(linhas_eventos)}</tbody></table>
<h2>Documentos — {len(dados.get('documentos') or [])}</h2>
<table><thead><tr>
<th>Id</th><th>Data</th><th>Tipo</th><th>Nome</th><th>Páginas</th><th>Eventos</th>
</tr></thead><tbody>{''.join(linhas_documentos)}</tbody></table>
</body></html>"""


def salvar_snapshot(dados: dict, pasta: Path) -> dict:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / 'snapshot.json').write_text(
        json.dumps(dados, ensure_ascii=False, indent=2, default=str),
        encoding='utf-8',
    )
    (pasta / 'processo.txt').write_text(
        dados.get('texto_pdf') or dados.get('texto_html') or '',
        encoding='utf-8',
    )
    with (pasta / 'eventos.csv').open(
            'w', newline='', encoding='utf-8-sig') as arquivo:
        escritor = csv.writer(arquivo, delimiter=';')
        escritor.writerow(['evento', 'data', 'descricao', 'responsavel'])
        for item in dados.get('eventos') or []:
            escritor.writerow([
                item.get('evento', ''),
                item.get('data', ''),
                item.get('descricao', ''),
                item.get('responsavel', ''),
            ])
    with (pasta / 'documentos.csv').open(
            'w', newline='', encoding='utf-8-sig') as arquivo:
        escritor = csv.writer(arquivo, delimiter=';')
        escritor.writerow(['id', 'data', 'tipo', 'nome', 'paginas', 'eventos'])
        for item in dados.get('documentos') or []:
            escritor.writerow([
                item.get('id', ''),
                item.get('data', ''),
                item.get('tipo', ''),
                item.get('nome', ''),
                ','.join(str(x) for x in item.get('paginas') or []),
                ','.join(str(x) for x in item.get('eventos') or []),
            ])
    (pasta / 'reconstruido.html').write_text(
        gerar_html_reconstruido(dados), encoding='utf-8')
    return {
        'pasta': str(pasta),
        'snapshot': str(pasta / 'snapshot.json'),
        'texto': str(pasta / 'processo.txt'),
        'eventos': str(pasta / 'eventos.csv'),
        'documentos': str(pasta / 'documentos.csv'),
        'reconstruido': str(pasta / 'reconstruido.html'),
    }
