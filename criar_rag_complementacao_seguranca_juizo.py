"""RAG — COMPLEMENTAÇÃO DA SEGURANÇA DO JUÍZO (ENUNCIADO 117 FONAJE).

Despacho do processo 0004143-55.2025.8.05.0191:

    Converto o feito em diligência para determinar a intimação da parte
    embargante, para, no prazo de 15 dias, efetuar a complementação da
    segurança do Juízo, no valor de R$ 771,66, sob pena de não
    conhecimento dos embargos.

Ação (movimentação simples):
  - Mov 581 + intimação eletrônica;
  - polo réu/executado (parte embargante);
  - prazo 15 dias = código 4;
  - motivo 3 (ciência/conhecimento);
  - regra "todos ou nada": se o executado não tiver canal eletrônico,
    não executa — fazer manualmente;
  - sem AR/mandado/ofício.

Uso:
    .\\.venv\\Scripts\\python.exe criar_rag_complementacao_seguranca_juizo.py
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

PROCESSO = '0004143-55.2025.8.05.0191'
TENANT_ID = 1

DESPACHO_ATO = (
    'INTIMAÇÃO DA PARTE EMBARGANTE - COMPLEMENTAÇÃO DA SEGURANÇA DO '
    'JUÍZO - 15 DIAS - ENUNCIADO 117 FONAJE'
)

# Texto integral para o matching da RAG.
DESPACHO_OBSERVACAO = (
    'DESPACHO ¹ Vistos, etc... De logo, registro a ausência de impugnação '
    'específica das partes com relação à memória de cálculos efetuada pela '
    'contadoria e acostada ao evento 126. Agora, indo direto ao ponto, '
    'assim dispõe o Enunciado n. 117 do FONAJE: ENUNCIADO 117 – É '
    'obrigatória a segurança do Juízo pela penhora para apresentação de '
    'embargos à execução de título judicial ou extrajudicial perante o '
    'Juizado Especial (XXI Encontro – Vitória/ES). Com efeito, observo que '
    'a planilha de cálculos acostada pela contadoria do Juízo, junto ao '
    'evento processual n. 126, indica o valor do débito como sendo '
    'R$ 22.430,62, logo, converto o feito em diligência para determinar a '
    'intimação da parte embargante, para, no prazo de 15 dias, efetuar a '
    'complementação da segurança do Juízo, no valor de R$ 771,66 sob pena '
    'de não conhecimento dos embargos. Nesse sentido: PROCEDIMENTO DO '
    'JUIZADO ESPECIAL CÍVEL – AGRAVO DE INSTRUMENTO – CUMPRIMENTO DE '
    'SENTENÇA – EMBARGOS À EXECUÇÃO – NECESSIDADE DE OFERECIMENTO DE '
    'GARANTIA – RECURSO CONHECIDO E NÃO PROVIDO – DECISÃO MANTIDA. A '
    'oposição de embargos exige a prévia garantia do débito exequendo, '
    'conforme entendimento consolidado pelo Enunciado 117 do FONAJE. '
    'Merece prevalecer a decisão agravada. Recurso conhecido e não '
    'provido. Decisão mantida por seus próprios fundamentos. (TJ-SP - AI: '
    '01001488420218269022 SP 0100148-84.2021.8.26.9022, Relator: Daniel '
    'Romano Soares, Data de Julgamento: 17/03/2022, 4ª Turma Cível, Data '
    'de Publicação: 17/03/2022)'
)

# Texto que vai para o campo #observacao do Projudi (limite de 500).
OBSERVACAO_MOV = (
    'DESPACHO: Converto o feito em diligência para determinar a intimação '
    'da parte embargante, para, no prazo de 15 dias, efetuar a '
    'complementação da segurança do Juízo, no valor de R$ 771,66, sob '
    'pena de não conhecimento dos embargos.'
)

SEQUENCIA = [
    {
        'tipo': 'intimacao_eletronica',
        'fluxo': 'movimentar',
        'codigo_mov': '581',
        'descricao_mov': 'Intimação',
        'polo': 'res',
        'prazo_intimacao': '4',       # 15 dias
        'motivo_intimacao': '3',      # ciência/conhecimento
        'tipo_intimacao': 'geral',
        'intimacao_individual': True,
        'exigir_todos_eletronicos': True,
        'observacao': OBSERVACAO_MOV,
    },
]


def _processo():
    norm = normalize_process_number(PROCESSO)
    proc, _ = Process.objects.get_or_create(
        number=PROCESSO,
        defaults={'number_normalized': norm, 'tenant_id': TENANT_ID},
    )
    if not proc.number_normalized:
        proc.number_normalized = norm
        proc.save(update_fields=['number_normalized'])
    return proc


def main():
    proc = _processo()
    qs = RAGExample.objects.filter(
        process=proc,
        despacho_observacao__icontains='complementação da segurança do Juízo',
    ).order_by('id')
    if qs.exists():
        rag = qs.first()
        rag.despacho_ato = DESPACHO_ATO
        rag.despacho_observacao = DESPACHO_OBSERVACAO
        rag.sequencia_cumprimento = SEQUENCIA
        rag.active = True
        rag.save(update_fields=[
            'despacho_ato',
            'despacho_observacao',
            'sequencia_cumprimento',
            'active',
            'updated_at',
        ])
        print(f'   ✅ RAG #{rag.id} atualizada — movimentação simples/581')
    else:
        rag = RAGExample.objects.create(
            tenant_id=TENANT_ID,
            process=proc,
            oficio='',
            despacho_ato=DESPACHO_ATO,
            despacho_observacao=DESPACHO_OBSERVACAO,
            despacho_data='',
            despacho_autor='',
            evento_despacho='',
            cumprimentos=[],
            documentos=[],
            sequencia_cumprimento=SEQUENCIA,
            active=True,
        )
        print(f'   ✅ RAG #{rag.id} criada — movimentação simples/581')

    print(json.dumps(SEQUENCIA, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
