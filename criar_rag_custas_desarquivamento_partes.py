"""RAG — CUSTAS DO DESARQUIVAMENTO — INTIMEM-SE AS PARTES.

Despacho padrão:

    INTIMEM-SE AS PARTES PARA CIÊNCIA DO DESPACHO REF. A CUSTAS DO
    DESARQUIVAMENTO

Regra operacional (decisão do Ivan, 30/11/2026):
  - Intimar TODAS as partes (autores e réus), não só a parte solicitante.
  - Exigir que TODAS tenham canal eletrônico (e-mail opt-in, ADV ou
    domicílio CNJ). Se alguma não tiver, NÃO executar automaticamente:
    fazer manualmente. Por isso NÃO há fallback AR/mandado.
  - O réu pode ser o solicitante do desarquivamento; com `polo: todos`
    ele é incluído junto com o autor.

O script é idempotente: localiza pelo texto do despacho e atualiza a
sequência. Se não existir, cria com processo fictício para replicação em
outro PC.

Uso:
    .\\.venv\\Scripts\\python.exe criar_rag_custas_desarquivamento_partes.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ['DJANGO_SETTINGS_MODULE'] = 'core.settings'
os.environ['DJANGO_ALLOW_ASYNC_UNSAFE'] = 'true'

import django  # noqa: E402

django.setup()

from base.utils import normalize_process_number  # noqa: E402
from processes.models import Process, RAGExample  # noqa: E402

PROCESSO_FICTICIO = '9999999-99.2026.8.05.0191'
TENANT_ID = 1

ATO = (
    'INTIMEM-SE AS PARTES PARA CIÊNCIA DO DESPACHO REF. A CUSTAS DO '
    'DESARQUIVAMENTO'
)
OBSERVACAO = 'DESPACHO: ' + ATO

SEQUENCIA = [
    {
        'tipo': 'intimacao_eletronica',
        'fluxo': 'movimentar',
        'codigo_mov': '581',
        'descricao_mov': 'Intimação',
        'polo': 'todos',
        'prazo_intimacao': '4',       # 15 dias
        'motivo_intimacao': '3',
        'tipo_intimacao': 'geral',
        'intimacao_individual': True,
        # "todos ou nada": se qualquer parte (autor ou réu) não receber
        # eletronicamente, não executa — fazer manualmente.
        'exigir_todos_eletronicos': True,
        'observacao': OBSERVACAO,
    },
]


def _processo_ficticio():
    norm = normalize_process_number(PROCESSO_FICTICIO)
    proc, _ = Process.objects.get_or_create(
        number=PROCESSO_FICTICIO,
        defaults={
            'number_normalized': norm,
            'tenant_id': TENANT_ID,
        },
    )
    if not proc.number_normalized:
        proc.number_normalized = norm
        proc.save(update_fields=['number_normalized'])
    return proc


def main():
    qs = RAGExample.objects.filter(
        despacho_ato__icontains='CUSTAS DO DESARQUIVAMENTO')
    if qs.exists():
        rag = qs.order_by('id').first()
        rag.despacho_ato = ATO
        rag.despacho_observacao = OBSERVACAO
        rag.sequencia_cumprimento = SEQUENCIA
        rag.save(update_fields=[
            'despacho_ato',
            'despacho_observacao',
            'sequencia_cumprimento',
            'updated_at',
        ])
        print(f'   ✅ RAG #{rag.id} atualizada — polo todos / todos eletrônicos')
    else:
        rag = RAGExample.objects.create(
            tenant_id=TENANT_ID,
            process=_processo_ficticio(),
            oficio='',
            despacho_ato=ATO,
            despacho_observacao=OBSERVACAO,
            despacho_data='',
            despacho_autor='',
            evento_despacho='',
            cumprimentos=[],
            documentos=[],
            sequencia_cumprimento=SEQUENCIA,
            active=True,
        )
        print(f'   ✅ RAG #{rag.id} criada — polo todos / todos eletrônicos')

    print(json.dumps(SEQUENCIA, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
