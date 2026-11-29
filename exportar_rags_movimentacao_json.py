"""Exporta RAGs de movimentação simples do banco do master para JSON.

Rode este script no PC onde está o banco do master (não precisa de Django):

    python exportar_rags_movimentacao_json.py \
        --sqlite "C:\\caminho\\db.sqlite3" \
        --output rags_movimentacao.json

O JSON gerado pode ser copiado para o outro PC e importado com:

    python manage.py importar_rags_movimentacao \
        --json rags_movimentacao.json --tenant-id 1 --dry-run

O exportador mantém a sequencia_cumprimento intacta. O importador local
decide se aceita intimações eletrônicas e filtra pelo destinatário.
"""
import argparse
import json
import sqlite3
import unicodedata
from datetime import datetime
from pathlib import Path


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
    return ''.join(c if c.isalnum() or c.isspace() else ' '
                   for c in texto).strip()


PERMITIDOS = {
    'movimentacao', 'localizar', 'contadoria', 'intimacao_eletronica',
}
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


def _passo_ok(passo):
    if not isinstance(passo, dict):
        return False
    tipo = str(passo.get('tipo') or '').strip().lower()
    if tipo not in PERMITIDOS or tipo in BLOQUEADOS:
        return False
    if str(passo.get('fallback') or '').lower() in FALLBACKS_BLOQUEADOS:
        return False
    for chave in CHAVES_BLOQUEADAS:
        valor = passo.get(chave)
        if valor not in (None, False, '', 0, '0', [], {}):
            return False
    return True


def _sequencia_ok(seq):
    return bool(seq) and all(_passo_ok(passo) for passo in seq)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--sqlite', required=True)
    parser.add_argument('--output', default='rags_movimentacao.json')
    args = parser.parse_args()

    caminho = Path(args.sqlite).expanduser()
    if not caminho.is_file():
        raise SystemExit(f'Banco não encontrado: {caminho}')

    conn = sqlite3.connect(f'file:{caminho.as_posix()}?mode=ro', uri=True)
    conn.row_factory = sqlite3.Row
    try:
        tabelas = {
            r['name'] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")
        }
        if 'processes_ragexample' not in tabelas:
            raise SystemExit(
                'Tabela processes_ragexample não encontrada.')

        rows = list(conn.execute(
            'SELECT * FROM processes_ragexample ORDER BY id'))
        processos = {}
        if 'processes_process' in tabelas:
            for row in conn.execute('SELECT * FROM processes_process'):
                processos[row['id']] = dict(row)

        partes_por_processo = {}
        if 'processes_party' in tabelas:
            cols = {
                r['name'] for r in conn.execute(
                    'PRAGMA table_info(processes_party)')
            }
            if cols:
                for row in conn.execute('SELECT * FROM processes_party'):
                    d = dict(row)
                    partes_por_processo.setdefault(
                        d.get('process_id'), []).append(d)
    finally:
        conn.close()

    exportadas = []
    ignoradas = 0
    for row in rows:
        dados = dict(row)
        seq = _json(dados.get('sequencia_cumprimento'), [])
        if (dados.get('tipo_certidao') or '').strip():
            ignoradas += 1
            continue
        if not _sequencia_ok(seq):
            ignoradas += 1
            continue
        proc = processos.get(dados.get('process_id'))
        if not proc:
            ignoradas += 1
            continue

        exportadas.append({
            'master_id': dados.get('id'),
            'process': {
                'number': proc.get('number') or '',
                'number_normalized': proc.get('number_normalized') or '',
                'projudi_url': proc.get('projudi_url') or '',
            },
            'parties': partes_por_processo.get(proc.get('id'), []),
            'rag': {
                'despacho_ato': dados.get('despacho_ato') or '',
                'despacho_observacao': dados.get('despacho_observacao') or '',
                'despacho_data': dados.get('despacho_data') or '',
                'despacho_autor': dados.get('despacho_autor') or '',
                'evento_despacho': dados.get('evento_despacho') or '',
                'evento_peticao': dados.get('evento_peticao') or '',
                'evento_intimacao': dados.get('evento_intimacao') or '',
                'intimacoes': _json(dados.get('intimacoes'), []),
                'tipo_certidao': '',
                'tipo_localizador': dados.get('tipo_localizador') or '',
                'localizador': dados.get('localizador') or '',
                'tipo_conclusao': dados.get('tipo_conclusao') or '',
                'juiz_conclusao': dados.get('juiz_conclusao') or '',
                'seguranca_juizo': dados.get('seguranca_juizo') or '',
                'similaridade_minima': dados.get('similaridade_minima'),
                'cumprimentos': _json(dados.get('cumprimentos'), []),
                'documentos': _json(dados.get('documentos'), []),
                'frases_bloqueio': _json(
                    dados.get('frases_bloqueio'), []),
                'exigir_todas_frases': bool(
                    dados.get('exigir_todas_frases')),
                'sequencia_cumprimento': seq,
                'active': True,
            },
        })

    saida = {
        'gerado_em': datetime.now().isoformat(timespec='seconds'),
        'origem': str(caminho),
        'total_lidas': len(rows),
        'total_exportadas': len(exportadas),
        'total_ignoradas': ignoradas,
        'rags': exportadas,
    }
    Path(args.output).write_text(
        json.dumps(saida, ensure_ascii=False, indent=2),
        encoding='utf-8',
    )
    print(
        f'Exportadas {len(exportadas)} RAG(s) de {len(rows)} lidas; '
        f'{ignoradas} ignorada(s). Arquivo: {args.output}')


if __name__ == '__main__':
    main()
