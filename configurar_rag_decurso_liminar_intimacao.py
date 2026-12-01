"""RAG de decurso do prazo -> intimação do polo réu (eletrônica).

Processo de referência: 0003626-16.2026.8.05.0191.
Fluxo: em caso de decurso do prazo, intimar a parte promovida (réu) para
cumprimento da liminar, no prazo de 5 dias, sob pena de majoração da multa.

Uso:
    .\\.venv\\Scripts\\python.exe configurar_rag_decurso_liminar_intimacao.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ['DJANGO_SETTINGS_MODULE'] = 'core.settings'
os.environ['DJANGO_ALLOW_ASYNC_UNSAFE'] = 'true'

import django  # noqa: E402

django.setup()

from processes.models import Process, RAGExample  # noqa: E402

PROCESSO = '0003626-16.2026.8.05.0191'

OBSERVACAO = (
    'Intime-se a parte promovida diretamente e por meio de sua defesa, '
    'para cumprimento da liminar, no prazo de 5 dias, sob pena de '
    'majoração da multa.'
)

SEQUENCIA = [
    {
        'tipo': 'condicao_decurso',
        'polo_prazo': 'reu',
        'observacao': (
            'Aguarde-se o decurso do prazo para o cumprimento da liminar. '
            'Prazo: {prazo_dias} dias; início: {data_inicio}; '
            'último dia: {ultimo_dia}; decurso: {data_decurso}.'
        ),
    },
    {
        'tipo': 'intimacao_eletronica',
        'fluxo': 'movimentar',
        'codigo_mov': '581',
        'descricao_mov': 'Intimação',
        'polo': 'res',
        'prazo_intimacao': '2',       # 5 dias
        'motivo_intimacao': '3',
        'tipo_intimacao': 'geral',
        'intimacao_individual': True,
        'exigir_todos_eletronicos': True,
        'observacao': OBSERVACAO,
    },
]


def main():
    proc = Process.objects.filter(number=PROCESSO).first()
    if proc is None:
        raise SystemExit(f'Processo {PROCESSO} não cadastrado.')

    qs = RAGExample.objects.filter(process=proc)
    rag = (
        qs.filter(
            active=True,
            tipo_certidao='decurso_cumprimento_liminar',
        ).order_by('-id').first()
        or qs.filter(active=True).order_by('-id').first()
        or qs.order_by('-id').first()
    )
    if rag is None:
        rag = RAGExample(
            process=proc,
            tenant=proc.tenant,
            despacho_ato='DESPACHO',
            tipo_certidao='decurso_cumprimento_liminar',
            active=True,
        )

    rag.sequencia_cumprimento = SEQUENCIA
    rag.active = True
    if not rag.tipo_certidao:
        rag.tipo_certidao = 'decurso_cumprimento_liminar'
    rag.save()

    print(f'   ✅ RAG #{rag.id} configurada para o processo {PROCESSO}')
    print(json.dumps(SEQUENCIA, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
