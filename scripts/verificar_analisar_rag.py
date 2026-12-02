"""Verifica o motor do botão "Analisar RAG" sem abrir o Projudi.

Uso (na raiz do projeto):
    python scripts/verificar_analisar_rag.py
    python scripts/verificar_analisar_rag.py --texto "Certifique-se a tempestividade..."
    python scripts/verificar_analisar_rag.py --top-k 10

O script usa apenas o banco local. Ele mostra as RAGs mais parecidas com o
texto, a similaridade, o tipo de saída e os modelos de certidão vinculados.
"""

import argparse
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if not (BASE_DIR / 'manage.py').exists():
    BASE_DIR = Path.cwd()
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')

import django  # noqa: E402

django.setup()

from processes.models import RAGExample  # noqa: E402
from processes.movimentacoes_service import (  # noqa: E402
    buscar_cumprimentos_similares,
)
from processes.rag_movimentacao import (  # noqa: E402
    rag_e_bloqueio, rag_movimentacao_simples,
)

TEXTO_PADRAO = (
    'DESPACHO: Certifique-se a tempestividade dos embargos à execução e a '
    'segurança do juízo. Intime-se o embargado para, querendo, manifestar-se '
    'no prazo legal.'
)


def _modelos_certidao(rag):
    return [
        template.name
        for template in rag.suggested_templates.all()
        if template.template_type == 'certidao' and template.active
    ]


def _descrever_saida(rag):
    if rag_e_bloqueio(rag):
        return 'NÃO EXECUTAR'
    if rag_movimentacao_simples(rag, incluir_intimacao=True):
        return 'movimentação simples'
    return rag.tipo_certidao or 'sem tipo'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--texto', default=TEXTO_PADRAO)
    parser.add_argument('--top-k', type=int, default=10)
    args = parser.parse_args()

    total = RAGExample.objects.filter(active=True).count()
    com_certidao = RAGExample.objects.filter(
        active=True).exclude(tipo_certidao='').count()
    print(f'RAGs ativas: {total} | com tipo_certidao: {com_certidao}')
    print(f'Texto analisado: {args.texto[:120]}...')
    print('')

    similares = buscar_cumprimentos_similares(
        args.texto, top_k=max(1, args.top_k))
    if not similares:
        print('Nenhuma RAG com pelo menos 2 palavras em comum.')
        print('Confira se existem RAGs ativas e se o texto tem conteúdo útil.')
        return 1

    ids = [item['id'] for item in similares if item.get('id')]
    rags = {
        rag.id: rag
        for rag in (
            RAGExample.objects.filter(id__in=ids)
            .select_related('process')
            .prefetch_related('suggested_templates')
        )
    }

    for posicao, similar in enumerate(similares, start=1):
        rag = rags.get(similar.get('id'))
        if not rag:
            continue
        modelos = _modelos_certidao(rag)
        print(
            f'{posicao:02d}. RAG #{rag.id} | '
            f'{similar.get("jaccard", 0) * 100:.0f}% | '
            f'{_descrever_saida(rag)}')
        if modelos:
            print('    Modelos: ' + '; '.join(modelos))
        if rag.despacho_ato:
            print('    Ato: ' + rag.despacho_ato[:160].replace('\n', ' '))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
