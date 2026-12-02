"""Testes do contrato de resultado e da certidão única de embargos."""

from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase

from processes.models import DocumentTemplate
from projudi.certidao_resultado import (
    classificar_embargos, classificar_recurso_inominado,
    destinatario_recorrente, texto_observacao_embargos,
    texto_seguranca_juizo,
)
from projudi.management.commands.prazo_djen import Command


class CertidaoResultadoTest(TestCase):
    def test_embargos_tempestivo(self):
        resultado = classificar_embargos(
            data_protocolo=date(2026, 12, 2),
            ultimo_dia=date(2026, 12, 10),
            seguranca_juizo='integral',
            evento_impugnacao='88',
        )
        self.assertTrue(resultado['tempestivo'])
        self.assertEqual(resultado['tempestividade'], 'TEMPESTIVIDADE')
        self.assertEqual(resultado['resultado_tempestividade'], 'TEMPESTIVO')
        self.assertTrue(resultado['pode_intimar'])
        self.assertEqual(resultado['polo_intimacao'], 'autores')
        self.assertEqual(resultado['prazo_intimacao'], '15')
        self.assertIn('SEGURANÇA INTEGRAL', resultado['seguranca_juizo_texto'])
        self.assertIn('Intime-se o(a) embargado(a)', resultado['observacao_intimacao'])
        self.assertIn('evento 88', resultado['observacao_intimacao'])

    def test_embargos_intempestivo(self):
        resultado = classificar_embargos(
            data_protocolo=date(2026, 12, 11),
            ultimo_dia=date(2026, 12, 10),
            seguranca_juizo='integral',
        )
        self.assertFalse(resultado['tempestivo'])
        self.assertEqual(resultado['tempestividade'], 'INTEMPESTIVIDADE')
        self.assertEqual(resultado['resultado_tempestividade'], 'INTEMPESTIVO')
        self.assertFalse(resultado['pode_intimar'])
        self.assertEqual(resultado['seguranca_juizo_texto'], '')
        self.assertEqual(resultado['acoes_fluxo'], ['juntar'])

    def test_embargos_sem_protocolo(self):
        resultado = classificar_embargos(
            data_protocolo=None,
            ultimo_dia=date(2026, 12, 10),
        )
        self.assertEqual(resultado['situacao'], 'sem_protocolo')
        self.assertFalse(resultado['pode_intimar'])
        self.assertEqual(resultado['acoes_fluxo'], ['juntar'])

    def test_recurso_inominado_tempestivo(self):
        resultado = classificar_recurso_inominado(
            situacao_recurso='preparo',
            preparo_status='completo',
            data_protocolo=date(2026, 12, 2),
            ultimo_dia=date(2026, 12, 10),
        )
        self.assertEqual(resultado['tempestividade'], 'TEMPESTIVIDADE')
        self.assertEqual(resultado['resultado_tempestividade'], 'TEMPESTIVO')
        self.assertEqual(resultado['situacao'], 'preparo')
        self.assertEqual(resultado['polo_intimacao'], 'res')
        self.assertEqual(resultado['prazo_intimacao'], '10')

    def test_recurso_inominado_intempestivo(self):
        resultado = classificar_recurso_inominado(
            situacao_recurso='intempestivo',
            preparo_status='completo',
            data_protocolo=date(2026, 12, 11),
            ultimo_dia=date(2026, 12, 10),
        )
        self.assertEqual(resultado['tempestividade'], 'INTEMPESTIVIDADE')
        self.assertEqual(resultado['resultado_tempestividade'], 'INTEMPESTIVO')
        self.assertFalse(resultado['pode_intimar'])
        self.assertEqual(resultado['prazo_intimacao'], '')
        self.assertEqual(resultado['observacao_intimacao'], '')
        self.assertEqual(resultado['acoes_fluxo'], ['juntar'])

    def test_recurso_inominado_preparo_incompleto_exige_48h(self):
        resultado = classificar_recurso_inominado(
            situacao_recurso='preparo',
            preparo_status='incompleto',
            data_protocolo=date(2026, 12, 2),
            ultimo_dia=date(2026, 12, 10),
            recorrente='FULANO DE TAL',
        )
        self.assertTrue(resultado['pode_intimar'])
        self.assertEqual(resultado['polo_intimacao'], 'autores')
        self.assertEqual(resultado['prazo_intimacao'], '2')
        self.assertIn('FULANO DE TAL', resultado['observacao_intimacao'])
        self.assertIn('REALIZE/COMPLEMENTE O PREPARO RECURSAL',
                      resultado['observacao_intimacao'])
        self.assertIn('48 (quarenta e oito) horas',
                      resultado['observacao_intimacao'])
        self.assertIn('art. 42, § 1º', resultado['observacao_intimacao'])
        self.assertIn('deserção', resultado['observacao_intimacao'])

    def test_recurso_inominado_preparo_individual_so_intima_irregular(self):
        resultado = classificar_recurso_inominado(
            situacao_recurso='preparo',
            preparo_status='completo',
            data_protocolo=date(2026, 12, 2),
            ultimo_dia=date(2026, 12, 10),
            recorrentes=[
                {'nome': 'FULANO DE TAL', 'preparo': 'completo'},
                {'nome': 'BELTRANO DE TAL', 'preparo': 'incompleto'},
            ],
        )
        self.assertTrue(resultado['pode_intimar'])
        self.assertEqual(resultado['situacao'], 'preparo')
        self.assertEqual(resultado['polo_intimacao'], 'autores')
        self.assertEqual(resultado['prazo_intimacao'], '2')
        self.assertEqual(resultado['partes_intimar'], ['BELTRANO DE TAL'])
        self.assertIn('BELTRANO DE TAL', resultado['observacao_intimacao'])
        self.assertNotIn('FULANO DE TAL', resultado['observacao_intimacao'])
        self.assertIn('REALIZE/COMPLEMENTE O PREPARO RECURSAL',
                      resultado['observacao_intimacao'])

    def test_recurso_inominado_varios_irregulares_lista_nomes(self):
        resultado = classificar_recurso_inominado(
            situacao_recurso='preparo',
            preparo_status='incompleto',
            data_protocolo=date(2026, 12, 2),
            ultimo_dia=date(2026, 12, 10),
            recorrentes=[
                {'nome': 'FULANO DE TAL', 'preparo': 'incompleto'},
                {'nome': 'BELTRANO DE TAL', 'preparo': 'nao_pago'},
                {'nome': 'SICRANO DE TAL', 'preparo': 'completo'},
            ],
        )
        self.assertEqual(
            resultado['partes_intimar'],
            ['FULANO DE TAL', 'BELTRANO DE TAL'],
        )
        self.assertIn('os recorrentes FULANO DE TAL e BELTRANO DE TAL',
                      resultado['observacao_intimacao'])
        self.assertNotIn('SICRANO DE TAL', resultado['observacao_intimacao'])

    def test_recurso_inominado_preparo_individual_todos_regulares(self):
        resultado = classificar_recurso_inominado(
            situacao_recurso='preparo',
            preparo_status='completo',
            data_protocolo=date(2026, 12, 2),
            ultimo_dia=date(2026, 12, 10),
            recorrentes=[
                {'nome': 'FULANO DE TAL', 'preparo': 'completo'},
                {'nome': 'BELTRANO DE TAL', 'preparo': 'gratuidade'},
            ],
        )
        self.assertEqual(resultado['prazo_intimacao'], '10')
        self.assertEqual(resultado['partes_intimar'], [])
        self.assertIn('contrarrazões', resultado['observacao_intimacao'])
        self.assertNotIn('REALIZE/COMPLEMENTE',
                         resultado['observacao_intimacao'])

    def test_destinatario_recorrente(self):
        self.assertEqual(
            destinatario_recorrente('FULANO DE TAL'),
            'o(a) recorrente FULANO DE TAL',
        )
        self.assertEqual(
            destinatario_recorrente('FULANO / BELTRANO'),
            'o(s) recorrente(s)',
        )
        self.assertEqual(
            destinatario_recorrente('Recorrente: FULANO; BELTRANO'),
            'o(s) recorrente(s)',
        )
        self.assertEqual(
            destinatario_recorrente(''),
            'o(a) recorrente',
        )

    def test_texto_seguranca(self):
        self.assertIn('PARCIAL', texto_seguranca_juizo('parcial'))
        self.assertIn('NÃO HOUVE', texto_seguranca_juizo('nenhuma'))

    def test_observacao_embargos_formatada(self):
        texto = texto_observacao_embargos(
            tempestivo=True,
            seguranca_juizo='integral',
            evento_impugnacao='88',
            data_protocolo=date(2026, 12, 2),
            data_publicacao=date(2026, 11, 30),
            data_inicio=date(2026, 12, 1),
            data_decurso=date(2027, 1, 26),
        )
        self.assertIn('Certifico a TEMPESTIVIDADE', texto)
        self.assertIn('SEGURANÇA INTEGRAL DO JUÍZO', texto)
        self.assertIn('Intimação eletrônica (DJEN)', texto)
        self.assertIn('evento 88', texto)
        self.assertIn('em 02/12/2026', texto)
        self.assertIn('Publicação - 30/11/2026', texto)
        self.assertIn('início - 01/12/2026', texto)
        self.assertIn('DECURSO - 26/01/2027', texto)

        intempestivo = texto_observacao_embargos(
            tempestivo=False,
            seguranca_juizo='integral',
            evento_impugnacao='88',
            data_protocolo=date(2027, 1, 27),
            data_publicacao=date(2026, 11, 30),
            data_inicio=date(2026, 12, 1),
            data_decurso=date(2027, 1, 26),
        )
        self.assertIn('INTEMPESTIVIDADE', intempestivo)
        self.assertNotIn('SEGURANÇA INTEGRAL', intempestivo)
        self.assertIn('sem intimação', intempestivo)
        self.assertNotIn('Intimação eletrônica (DJEN)', intempestivo)

    @patch('projudi.arquivo_texto.escrever_certidao')
    def test_prazo_djen_inominado_usa_resultado(self, escrever):
        tpl = DocumentTemplate.objects.create(
            name='Teste inominado único',
            template_type='certidao',
            html_template=(
                '<p>{{ tempestividade }}|{{ resultado_tempestividade }}|'
                '{{ situacao_recurso }}|{{ preparo_status }}</p>'
            ),
            active=True,
        )
        res = SimpleNamespace(
            prazo_dias=10,
            data_disponibilizacao=date(2026, 11, 28),
            data_publicacao=date(2026, 11, 30),
            data_inicio_contagem=date(2026, 12, 1),
            ultimo_dia=date(2026, 12, 10),
            data_decurso=date(2026, 12, 11),
        )
        Command()._gerar_html(
            res,
            protocolo=date(2026, 12, 2),
            options={
                'processo': '0000000-00.0000.8.05.0191',
                'parte': 'RECORRENTE',
                'servidor': 'SERVIDOR',
                'servidor_cargo': 'Cargo',
                'tipo': 'inominado',
                'preparo': 'completo',
                'template_id': tpl.pk,
                'saida': '',
            },
            info={
                'transito': True,
                'label': 'Recurso inominado',
                'ato': 'recurso inominado',
                'protocolo_frase': 'O recurso inominado foi protocolado',
            },
            texto_certidao='Texto do recurso.',
            preparo_status='completo',
        )
        pagina = escrever.call_args.args[1]
        self.assertIn('TEMPESTIVIDADE', pagina)
        self.assertIn('TEMPESTIVO', pagina)
        self.assertIn('preparo', pagina)
        self.assertIn('completo', pagina)

    @patch('projudi.arquivo_texto.escrever_certidao')
    def test_prazo_djen_usa_resultado_unico(self, escrever):
        tpl = DocumentTemplate.objects.create(
            name='Teste embargos único',
            template_type='certidao',
            html_template=(
                '<p>{{ tempestividade }}|{{ resultado_tempestividade }}|'
                '{{ seguranca_juizo_texto }}|{{ pode_intimar }}|'
                '{{ polo_intimacao }}|{{ prazo_intimacao }}</p>'
            ),
            active=True,
        )
        res = SimpleNamespace(
            prazo_dias=15,
            data_disponibilizacao=date(2026, 11, 28),
            data_publicacao=date(2026, 11, 30),
            data_inicio_contagem=date(2026, 12, 1),
            ultimo_dia=date(2026, 12, 10),
            data_decurso=date(2026, 12, 11),
        )
        options = {
            'processo': '0000000-00.0000.8.05.0191',
            'parte': 'EMBARGANTE',
            'servidor': 'SERVIDOR',
            'servidor_cargo': 'Cargo',
            'tipo': 'impugnacao_embargos_execucao',
            'evento_origem': '80',
            'evento_recurso': '88',
            'evento_intimacao': '84',
            'seguranca_juizo': 'parcial',
            'template_id': tpl.pk,
            'saida': '',
        }
        Command()._gerar_html(
            res,
            protocolo=date(2026, 12, 2),
            options=options,
            info={
                'transito': False,
                'label': 'Impugnação/Embargos',
                'ato': 'impugnação/embargos à execução',
                'protocolo_frase': 'A impugnação/embargos foi protocolada',
            },
            texto_certidao='',
        )
        pagina = escrever.call_args.args[1]
        self.assertIn('TEMPESTIVIDADE', pagina)
        self.assertIn('TEMPESTIVO', pagina)
        self.assertIn('PARCIAL', pagina)
        self.assertIn('autores', pagina)
        self.assertIn('15', pagina)
