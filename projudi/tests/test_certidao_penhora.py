"""Teste do modelo específico de decurso do prazo da penhora."""

from django.template import Context, Template
from django.test import TestCase

from processes.models import DocumentTemplate


class CertidaoDecursoPenhoraTest(TestCase):
    def test_modelo_tem_partes_e_evento_da_penhora(self):
        template = DocumentTemplate.objects.get(
            name='Certidão de Decurso de Prazo — Penhora')
        html = Template(template.html_template).render(Context({
            'processo': '0002777-15.2024.8.05.0191',
            'promovente': 'JOSE EXIEDIL MEDEIROS DE MACENA',
            'executado': 'EMPRESA BAIANA DE AGUAS E SANEAMENTO SA',
            'evento_penhora': '103',
            'data_intimacao': '01/06/2026',
            'data_publicacao': '01/06/2026',
            'data_inicio_contagem': '02/06/2026',
            'prazo_dias': 15,
            'ultimo_dia': '01/07/2026',
            'data_decurso': '02/07/2026',
            'observacao_prazo': (
                'Certifico para os devidos fins o DECURSO DO PRAZO '
                '(15 dias) para Impugnação/Embargos à penhora realizada '
                'no evento 103.'
            ),
            'data': '02/12/2026',
            'servidor': 'Ivan Guedes da Silva',
            'servidor_cargo': 'Secretário em Substituição',
        }))
        self.assertIn('CERTIDÃO DE DECURSO DE PRAZO — PENHORA', html)
        self.assertIn('PROMOVENTE/EXEQUENTE', html)
        self.assertIn('PROMOVIDO/EXECUTADO', html)
        self.assertIn('evento 103', html)
        self.assertNotIn('RECORRENTE', html)
        self.assertNotIn('PROMOVIDO(A)(S)', html)
        self.assertNotIn('parte</td>', html)
