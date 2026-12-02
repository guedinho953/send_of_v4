"""Cria/atualiza a RAG de movimentação simples do CNP 21828.

Ação: apenas altera o localizador
PESQUISA - CONSULTA NACIONAL DE PESSOAS (21828), sem intimação, mandado
ou certidão.

Uso (na raiz do projeto):
    python scripts/criar_rag_cnp_21828.py --dry-run
    python scripts/criar_rag_cnp_21828.py --processo 0000000-00.0000.8.05.0191
"""

import argparse
import os
import sys
from datetime import date
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if not (BASE_DIR / 'manage.py').exists():
    BASE_DIR = Path.cwd()
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')

import django  # noqa: E402

django.setup()

from processes.models import Process, RAGExample  # noqa: E402

IMPORT_KEY = 'send_of_v4:cnp_21828'
CODIGO_LOCALIZADOR = '21828'
ATO = 'DESPACHO - PESQUISA - CONSULTA NACIONAL DE PESSOAS (CNP)'
OBSERVACAO = (
    'DESPACHO. Pesquise-se no Cadastro Nacional de Pessoas (CNP) para '
    'localização/qualificação da parte, juntando-se o resultado da consulta.'
)
SEQUENCIA = [{
    'tipo': 'localizar',
    'fluxo': 'analisar',
    'codigo_mov': '11383',
    'observacao': 'Ao loc CNP',
    'localizador': '',
    'descricao_mov': 'Cumprimento de Oficio',
    'fluxo_fallback': False,
    'tipo_documento': 'CUMPRIMENTO',
    'tipo_localizador': CODIGO_LOCALIZADOR,
}]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--processo', default='')
    parser.add_argument('--tenant-id', type=int, default=1)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()

    processo = None
    if args.processo:
        processo = Process.objects.filter(number=args.processo).first()
        if processo is None:
            raise SystemExit(f'Processo não encontrado: {args.processo}')
    if processo is None:
        exemplo = (
            RAGExample.objects.exclude(process=None)
            .select_related('process')
            .first()
        )
        processo = exemplo.process if exemplo else None
    if processo is None:
        raise SystemExit(
            'Nenhum processo para vincular a RAG. Informe --processo.')

    rag = RAGExample.objects.filter(import_key=IMPORT_KEY).first()
    if rag is None:
        rag = RAGExample.objects.filter(
            process=processo,
            despacho_ato__icontains='CONSULTA NACIONAL DE PESSOAS',
        ).first()
    if rag is None:
        rag = RAGExample(process=processo)

    rag.process = processo
    rag.tenant_id = args.tenant_id
    rag.import_key = IMPORT_KEY
    rag.despacho_ato = ATO
    rag.despacho_observacao = OBSERVACAO
    rag.despacho_data = date.today().strftime('%d/%m/%Y')
    rag.tipo_certidao = ''
    rag.modo_saida = 'movimentacao_simples'
    rag.sequencia_cumprimento = SEQUENCIA
    rag.acoes_fluxo = []
    rag.similaridade_minima = 40
    rag.active = True

    if args.dry_run:
        print('DRY-RUN: nada foi gravado.')
        print(f'  Processo: {processo.number}')
        print(f'  RAG: {rag.id or "nova"}')
        print(f'  Localizador: {CODIGO_LOCALIZADOR} '
              '(PESQUISA - CONSULTA NACIONAL DE PESSOAS)')
        print('  Ação: 11383 - Cumprimento de Ofício')
        print(f'  Import key: {IMPORT_KEY}')
        return 0

    rag.save()
    print(f'RAG #{rag.id} criada/atualizada.')
    print(f'  Processo: {processo.number}')
    print(f'  Localizador: {CODIGO_LOCALIZADOR} '
          '(PESQUISA - CONSULTA NACIONAL DE PESSOAS)')
    print('  Ação: 11383 - Cumprimento de Ofício')
    print(f'  Import key: {IMPORT_KEY}')
    print('Agora rode: python scripts/verificar_analisar_rag.py '
          '--texto "Pesquise-se no Cadastro Nacional de Pessoas"')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
