"""Cria/atualiza a RAG de movimentação simples para o localizador
PESQUISA - CONSULTA NACIONAL DE PESSOAS (código 21828 no Projudi).

Ação: só altera o localizador (11383 / Cumprimento de Ofício), sem
intimação, mandado ou certidão.

Uso:
    python criar_rag_cnp_21828.py
    python criar_rag_cnp_21828.py --processo 0000000-00.0000.8.05.0191
"""

import argparse
import os
import sys
from datetime import date

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if not os.path.exists(os.path.join(BASE_DIR, 'manage.py')):
    BASE_DIR = os.path.dirname(BASE_DIR)
if not os.path.exists(os.path.join(BASE_DIR, 'manage.py')):
    BASE_DIR = os.getcwd()
sys.path.insert(0, BASE_DIR)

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

    if args.dry_run:
        print('DRY-RUN: nada foi gravado.')
        print(f'  Processo: {processo.number}')
        print(f'  RAG: {rag.id or "nova"}')
        print(f'  Localizador: {CODIGO_LOCALIZADOR}')
        return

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
    rag.save()

    print(f'RAG #{rag.id} criada/atualizada.')
    print(f'  Localizador: {CODIGO_LOCALIZADOR} '
          '(PESQUISA - CONSULTA NACIONAL DE PESSOAS)')
    print(f'  Ação: 11383 - Cumprimento de Ofício')
    print(f'  Import key: {IMPORT_KEY}')
    print('Agora rode: python scripts/verificar_analisar_rag.py '
          '--texto "Pesquise-se no Cadastro Nacional de Pessoas"')


if __name__ == '__main__':
    main()
