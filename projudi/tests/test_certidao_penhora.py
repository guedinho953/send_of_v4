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

    def test_modelos_embargos_tem_campos_do_win(self):
        for nome, titulo in (
            (
                'Certidão de Tempestividade dos Embargos à Execução',
                'CERTIDÃO DE TEMPESTIVIDADE DOS EMBARGOS À EXECUÇÃO',
            ),
            (
                'Certidão de Intempestividade dos Embargos à Execução',
                'CERTIDÃO DE INTEMPESTIVIDADE DOS EMBARGOS À EXECUÇÃO',
            ),
        ):
            template = DocumentTemplate.objects.get(name=nome)
            html = Template(template.html_template).render(Context({
                'processo': '0000001-11.2026.8.05.0191',
                'parte': 'PARTE TESTE',
                'evento_impugnacao': '35',
                'evento_intimacao': '42',
                'data_protocolo': '10/01/2026',
                'data_publicacao': '12/01/2026',
                'data_inicio_contagem': '13/01/2026',
                'ultimo_dia': '02/02/2026',
                'data_decurso': '03/02/2026',
                'observacao_prazo': 'Texto da certidão.',
                'conclusao_certidao': 'TEMPESTIVO',
                'conclusao_ok': True,
                'data': '02/12/2026',
                'servidor': 'Ivan Guedes da Silva',
                'servidor_cargo': 'Secretário em Substituição',
            }))
            self.assertIn(titulo, html)
            self.assertIn('EVENTO DA IMPUGNAÇÃO/EMBARGOS', html)
            self.assertIn('DATA DO PROTOCOLO', html)
            self.assertIn('TERMO FINAL', html)
            self.assertIn('CONCLUSÃO: TEMPESTIVO', html)
            self.assertIn('<strong>EMBARGANTE</strong> - PARTE TESTE', html)
            self.assertNotIn('<strong>PARTE</strong> - PARTE TESTE', html)

    def test_modelo_adjudicacao_tem_partes_e_evento(self):
        template = DocumentTemplate.objects.get(
            name='Certidão de Decurso do Prazo sobre Pedido de Adjudicação')
        html = Template(template.html_template).render(Context({
            'processo': '0002777-15.2024.8.05.0191',
            'promovente': 'PROMOVENTE TESTE',
            'executado': 'EXECUTADO TESTE',
            'evento_adjudicacao': '80',
            'data_intimacao': '14/11/2025',
            'data_publicacao': '14/11/2025',
            'data_inicio_contagem': '17/11/2025',
            'prazo_dias': 5,
            'ultimo_dia': '24/11/2025',
            'data_decurso': '25/11/2025',
            'observacao_prazo': 'Certifico o decurso do prazo.',
            'data': '02/12/2026',
            'servidor': 'Ivan Guedes da Silva',
            'servidor_cargo': 'Secretário em Substituição',
        }))
        self.assertIn(
            'CERTIDÃO DE DECURSO DE PRAZO SOBRE PEDIDO DE ADJUDICAÇÃO',
            html,
        )
        self.assertIn('PROMOVENTE/EXEQUENTE', html)
        self.assertIn('PROMOVIDO/EXECUTADO', html)
        self.assertIn('evento 80', html)
        self.assertNotIn('RECORRENTE', html)
        self.assertNotIn('PROMOVIDO(A)(S)', html)

    def test_modelo_recurso_inominado_tem_layout_limpo(self):
        template = DocumentTemplate.objects.get(
            name='Certidão de Recurso Inominado')
        html = Template(template.html_template).render(Context({
            'processo': '0002286-37.2026.8.05.0191',
            'recorrente': 'BANCO PAN S A',
            'texto_certidao': 'Certifico que o recurso é tempestivo.',
            'data': '04/12/2026',
            'servidor': 'Ivan Guedes da Silva',
            'servidor_cargo': 'Secretário em Substituição',
        }))
        self.assertIn('PROCESSO N.º', html)
        self.assertIn('BANCO PAN S A', html)
        self.assertIn('border-left:4px solid', html)
        self.assertNotIn('<td>-</td>', html)
        self.assertNotIn('font-size:15pt', html)

    def test_modelo_transito_nao_usa_adjudicacao(self):
        template = DocumentTemplate.objects.get(
            name='Certidão de Trânsito em Julgado')
        html = Template(template.html_template).render(Context({
            'processo': '0003202-71.2026.8.05.0191',
            'titulo_certidao': 'CERTIDÃO DE TRÂNSITO EM JULGADO',
            'intro': (
                'Certifico para os devidos fins o Trânsito em Julgado do '
                'Processo n° 0003202-71.2026.8.05.0191.'
            ),
            'detalhes': (
                '<table><tr><td>FACEBOOK</td><td>TRANSITADO</td>'
                '<td>16/11/2026</td><td>02/12/2026</td>'
                '<td>03/12/2026</td></tr></table>'
            ),
            'data': '03/12/2026',
            'servidor': 'Ivan Guedes da Silva',
            'servidor_cargo': 'Secretário em Substituição',
        }))
        self.assertIn('CERTIDÃO DE TRÂNSITO EM JULGADO', html)
        self.assertIn('TRANSITADO', html)
        self.assertNotIn('CONCLUSÃO', html)
        self.assertNotIn('ADJUDICAÇÃO', html)
        self.assertNotIn('Certifico o decurso do prazo Certifico', html)

    def test_partes_elegiveis_para_transito(self):
        from projudi.transito_julgado_service import _parte_elegivel_transito

        self.assertTrue(_parte_elegivel_transito({'papel': 'PROMOVENTE'}))
        self.assertTrue(_parte_elegivel_transito({'papel': 'PROMOVIDO'}))
        self.assertTrue(_parte_elegivel_transito({'papel': 'EXEQUENTE'}))
        self.assertTrue(_parte_elegivel_transito({'papel': 'EXECUTADO'}))
        self.assertTrue(_parte_elegivel_transito({'papel': 'AUTOR DO FATO'}))
        self.assertTrue(_parte_elegivel_transito({'papel': 'VÍTIMA'}))
        self.assertFalse(_parte_elegivel_transito({'papel': 'TESTEMUNHA'}))
        self.assertFalse(_parte_elegivel_transito({'papel': 'TERCEIRO'}))
