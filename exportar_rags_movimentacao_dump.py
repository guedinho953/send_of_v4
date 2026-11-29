"""Exporta RAGs de movimentação simples de um dump PostgreSQL (.sql.gz).

Use quando o master tem apenas o dump, sem SQLite:

    python exportar_rags_movimentacao_dump.py `
      --dump "F:\\...\\backups\\sendof_20260821_194802.sql.gz" `
      --output rags_movimentacao_simples.json

O JSON pode ser importado com:

    python manage.py importar_rags_movimentacao `
      --json rags_movimentacao_simples.json --tenant-id 1 --dry-run
"""
import argparse
import gzip
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path


def _unescape_copy(valor):
    if valor == '\\N':
        return None
    out = []
    i = 0
    while i < len(valor):
        c = valor[i]
        if c == '\\' and i + 1 < len(valor):
            n = valor[i + 1]
            out.append({
                't': '\t', 'n': '\n', 'r': '\r', 'b': '\b',
                'f': '\f', 'v': '\v', '\\': '\\',
            }.get(n, n))
            i += 2
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def _bloco(txt, tabela):
    match = re.search(
        rf'COPY public\.{tabela}\s*\(([^)]*)\)\s*FROM stdin;\n'
        r'(.*?)\n\\\.',
        txt,
        re.S | re.I,
    )
    if not match:
        return []
    colunas = [c.strip() for c in match.group(1).split(',')]
    linhas = []
    for linha in match.group(2).splitlines():
        valores = linha.split('\t')
        if len(valores) != len(colunas):
            continue
        linhas.append({
            c: _unescape_copy(v)
            for c, v in zip(colunas, valores)
        })
    return linhas


def _json(valor, padrao):
    if isinstance(valor, (list, dict)):
        return valor
    if not valor:
        return padrao
    try:
        return json.loads(valor)
    except Exception:
        return padrao


def _norm(texto):
    texto = unicodedata.normalize('NFKD', str(texto or ''))
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    texto = texto.upper()
    return re.sub(r'[^A-Z0-9]+', ' ', texto).strip()


PERMITIDOS = {'movimentacao', 'localizar', 'contadoria'}
BLOQUEADOS = {
    'mandado', 'oficio', 'certidao', 'solicitar_expedicao',
    'solicitar_mandado', 'solicitar_oficio', 'expedir_ar',
    'expedir_mandado', 'expedir_oficio',
}
CHAVES_BLOQUEADAS = (
    'mandado_polo', 'mandado_subtipo', 'solicitar_mandado',
    'solicitar_oficio', 'expedir_ar', 'fallback_ar', 'assinar_ar',
    'template_id', 'fallback_template_id',
)
FALLBACKS_BLOQUEADOS = {
    'mandado', 'oficio', 'certidao', 'solicitar_mandado',
    'solicitar_oficio', 'solicitar_expedicao',
}


def _passo_ok(passo, incluir_intimacao=False):
    if not isinstance(passo, dict):
        return False
    tipo = str(passo.get('tipo') or '').strip().lower()
    permitidos = set(PERMITIDOS)
    if incluir_intimacao:
        permitidos.add('intimacao_eletronica')
    if tipo not in permitidos or tipo in BLOQUEADOS:
        return False
    if str(passo.get('fallback') or '').lower() in FALLBACKS_BLOQUEADOS:
        return False
    for chave in CHAVES_BLOQUEADAS:
        valor = passo.get(chave)
        if valor not in (None, False, '', 0, '0', [], {}):
            return False
    return True


def _sequencia_ok(seq, incluir_intimacao=False):
    return bool(seq) and all(
        _passo_ok(p, incluir_intimacao=incluir_intimacao) for p in seq)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dump', required=True)
    parser.add_argument('--output', default='rags_movimentacao_simples.json')
    parser.add_argument(
        '--incluir-intimacao', action='store_true',
        help='Inclui intimações eletrônicas; o importador local ainda '
             'valida o polo/parte destinatário.')
    args = parser.parse_args()

    caminho = Path(args.dump).expanduser()
    if not caminho.is_file():
        raise SystemExit(f'Dump não encontrado: {caminho}')
    with gzip.open(caminho, 'rt', encoding='utf-8', errors='replace') as f:
        txt = f.read()

    rags = _bloco(txt, 'processes_ragexample')
    processos = {
        p['id']: p for p in _bloco(txt, 'processes_process')
    }
    partes_por_processo = {}
    for p in _bloco(txt, 'processes_party'):
        partes_por_processo.setdefault(p.get('process_id'), []).append(p)

    exportadas = []
    ignoradas = 0
    for rag in rags:
        seq = _json(rag.get('sequencia_cumprimento'), [])
        if not _sequencia_ok(
                seq, incluir_intimacao=args.incluir_intimacao):
            ignoradas += 1
            continue
        proc = processos.get(rag.get('process_id'))
        if not proc:
            ignoradas += 1
            continue
        exportadas.append({
            'master_id': rag.get('id'),
            'process': {
                'number': proc.get('number') or '',
                'number_normalized': proc.get('number_normalized') or '',
                'projudi_url': proc.get('projudi_url') or '',
            },
            'parties': partes_por_processo.get(proc.get('id'), []),
            'rag': {
                'despacho_ato': rag.get('despacho_ato') or '',
                'despacho_observacao': rag.get('despacho_observacao') or '',
                'despacho_data': rag.get('despacho_data') or '',
                'despacho_autor': rag.get('despacho_autor') or '',
                'evento_despacho': rag.get('evento_despacho') or '',
                'evento_peticao': rag.get('evento_peticao') or '',
                'evento_intimacao': rag.get('evento_intimacao') or '',
                'intimacoes': _json(rag.get('intimacoes'), []),
                'tipo_certidao': '',
                'tipo_localizador': rag.get('tipo_localizador') or '',
                'localizador': rag.get('localizador') or '',
                'tipo_conclusao': rag.get('tipo_conclusao') or '',
                'juiz_conclusao': rag.get('juiz_conclusao') or '',
                'seguranca_juizo': rag.get('seguranca_juizo') or '',
                'similaridade_minima': rag.get('similaridade_minima'),
                'cumprimentos': _json(rag.get('cumprimentos'), []),
                'documentos': _json(rag.get('documentos'), []),
                'frases_bloqueio': _json(
                    rag.get('frases_bloqueio'), []),
                'exigir_todas_frases': bool(
                    rag.get('exigir_todas_frases')),
                'sequencia_cumprimento': seq,
                'active': True,
            },
        })

    saida = {
        'gerado_em': datetime.now().isoformat(timespec='seconds'),
        'origem': str(caminho),
        'total_lidas': len(rags),
        'total_exportadas': len(exportadas),
        'total_ignoradas': ignoradas,
        'rags': exportadas,
    }
    Path(args.output).write_text(
        json.dumps(saida, ensure_ascii=False, indent=2),
        encoding='utf-8',
    )
    print(
        f'Exportadas {len(exportadas)} de {len(rags)} RAG(s); '
        f'{ignoradas} ignorada(s). Arquivo: {args.output}')


if __name__ == '__main__':
    main()
