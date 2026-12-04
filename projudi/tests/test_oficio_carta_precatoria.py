"""Testes do ofício de Carta Precatória e do cadastro de destinatários."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from accounts.models import Tenant
from base.utils import normalize_process_number
from processes.models import DocumentTemplate, Process
from projudi.models import OficioDestinatario


class OficioCartaPrecatoriaTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant Carta Precatória',
            cnpj='44.444.444/0001-44',
        )
        self.user = get_user_model().objects.create_user(
            email='precatoria@local',
            password='x',
            first_name='Servidor',
            tenant=self.tenant,
        )
        self.processo = Process.objects.create(
            number='0000428-68.2026.8.05.0191',
            number_normalized=normalize_process_number(
                '0000428-68.2026.8.05.0191'
            ),
            tenant=self.tenant,
            status='analyzing',
        )

    def test_template_tem_destinatario_email_endereco_e_evento(self):
        template = DocumentTemplate.objects.get(
            name='Ofício — Carta Precatória')
        html = template.render({
            'processo': self.processo.number,
            'numero_documento': '001/2026',
            'despacho_autor': 'MARTINHO FERRAZ DA NOBREGA JUNIOR',
            'destinatario_nome': 'Fórum da Comarca de Teste',
            'destinatario_cargo': 'Juiz de Direito',
            'destinatario_email': 'vara.teste@tjba.jus.br',
            'destinatario_endereco': (
                'Rua Teste, 28, presídio local\n'
                '48.611-258 - Paulo Afonso/BA'
            ),
            'carta_precatoria_numero': '0000428-68.2026.8.05.0191',
            'processo_vosso': '0000000-00.0000.8.05.0191',
            'evento_cumprimento': '00',
            'assinante_nome': 'MARIA DO SOCORRO FIRMINO DINIZ',
            'assinante_cargo': 'SECRETÁRIA',
        })
        self.assertIn('Fórum da Comarca de Teste', html)
        self.assertIn('vara.teste@tjba.jus.br', html)
        self.assertIn('Rua Teste, 28', html)
        self.assertIn('evento n. <strong>00</strong>', html)
        self.assertIn('0000000-00.0000.8.05.0191', html)

    def test_cadastro_de_destinatario_e_reutilizavel(self):
        destino = OficioDestinatario.objects.create(
            tenant=self.tenant,
            nome='Fórum da Comarca de Teste',
            cargo='Juiz de Direito',
            email='vara.teste@tjba.jus.br',
            endereco='Rua Teste, 28',
        )
        self.assertEqual(
            OficioDestinatario.objects.get(pk=destino.pk).email,
            'vara.teste@tjba.jus.br',
        )

    def test_geracao_usa_destinatario_salvo_e_dados_da_precatoria(self):
        from expedir_oficios_por_tipo import (
            DESTINATARIO_OVERRIDE,
            PRECATORIA_OVERRIDE,
            _gerar_conteudo,
        )

        DESTINATARIO_OVERRIDE.update({
            'nome': 'Fórum da Comarca de Teste',
            'cargo': 'Juiz de Direito',
            'email': 'vara.teste@tjba.jus.br',
            'endereco': 'Rua Teste, 28, Centro',
        })
        PRECATORIA_OVERRIDE.update({
            'numero': '0000428-68.2026.8.05.0191',
            'processo_vosso': '0000000-00.0000.8.05.0191',
            'evento_cumprimento': '00',
        })
        try:
            with patch(
                'expedir_oficios_por_tipo._obter_processo',
                return_value=self.processo,
            ):
                html, template, proc, dados, nome = _gerar_conteudo(
                    {
                        'rowText': (
                            'Ofício de Carta Precatória — '
                            'Fórum da Comarca de Teste'
                        ),
                        'procHref': '',
                    },
                    'CARTA PRECATÓRIA',
                    self.user,
                    None,
                    assinante_nome='MARIA DO SOCORRO FIRMINO DINIZ',
                    assinante_cargo='SECRETÁRIA',
                    numero_documento='001/2026',
                )
        finally:
            DESTINATARIO_OVERRIDE.clear()
            PRECATORIA_OVERRIDE.clear()

        self.assertIsNotNone(template)
        self.assertEqual(template.name, 'Ofício — Carta Precatória')
        self.assertEqual(nome, 'Fórum da Comarca de Teste')
        self.assertIn('vara.teste@tjba.jus.br', html)
        self.assertIn('Rua Teste, 28, Centro', html)
        self.assertIn('evento n. <strong>00</strong>', html)


class FiltroDestinatarioPrecatoriaTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant Filtro Precatória',
            cnpj='33.333.333/0001-33',
        )
        self.user = get_user_model().objects.create_user(
            email='filtro-precatoria@local',
            password='x',
            first_name='Servidor',
            tenant=self.tenant,
        )
        self.processo = Process.objects.create(
            number='0000969-04.2026.8.05.0191',
            number_normalized=normalize_process_number(
                '0000969-04.2026.8.05.0191'
            ),
            tenant=self.tenant,
            status='analyzing',
        )

    def test_filtra_somente_o_forum_informado(self):
        from expedir_oficios_por_tipo import (
            DESTINATARIO_OVERRIDE,
            _item_corresponde,
        )

        DESTINATARIO_OVERRIDE.update({
            'nome': 'Vara Criminal de Serra Talhada',
        })
        try:
            linha_certa = {
                'rowText': (
                    '0000969-04.2026.8.05.0191 '
                    'MARTINHO FERRAZ DA NOBREGA JUNIOR '
                    'VARA CRIMINAL DA COMARCA DE SERRA TALHADA PE '
                    'Juntada de Ofício'
                ),
                'selected': '',
            }
            linha_errada = {
                'rowText': (
                    'Ofício de Carta Precatória — '
                    'Fórum da Comarca de Paulo Afonso'
                ),
                'selected': 'Ofício — Carta Precatória',
            }
            self.assertTrue(
                _item_corresponde(linha_certa, 'CARTA PRECATÓRIA')
            )
            self.assertFalse(
                _item_corresponde(linha_errada, 'CARTA PRECATÓRIA')
            )
        finally:
            DESTINATARIO_OVERRIDE.clear()


    def test_template_de_solicitacao_de_informacoes(self):
        template = DocumentTemplate.objects.get(
            name='Ofício — Carta Precatória — Solicitação de Informações')
        html = template.render({
            'processo': self.processo.number,
            'numero_documento': '002/2026',
            'despacho_autor': 'MARTINHO FERRAZ DA NOBREGA JUNIOR',
            'destinatario_nome': 'Vara Criminal da Comarca de Serra Talhada',
            'destinatario_cargo': 'Juiz de Direito',
            'destinatario_email': 'vara.serra@tjba.jus.br',
            'destinatario_endereco': 'Rua Teste, 28',
            'carta_precatoria_numero': '0000428-68.2026.8.05.0191',
            'processo_vosso': '0000000-00.0000.8.05.0191',
            'evento_cumprimento': '63',
            'parte_nome': 'ROGERIO EMANUEL SOUZA SILVA',
            'parte_papel': 'autor(a) do fato',
            'prazo_precatoria': '5',
            'assinante_nome': 'MARIA DO SOCORRO FIRMINO DINIZ',
            'assinante_cargo': 'SECRETÁRIA',
        })
        self.assertIn('solicitar a Vossa Excelência', html)
        self.assertIn('ROGERIO EMANUEL SOUZA SILVA', html)
        self.assertIn('evento n. <strong>63</strong>', html)
        self.assertIn('vara.serra@tjba.jus.br', html)

    def test_geracao_da_modalidade_informacoes(self):
        from expedir_oficios_por_tipo import (
            DESTINATARIO_OVERRIDE,
            PRECATORIA_OVERRIDE,
            _gerar_conteudo,
        )

        DESTINATARIO_OVERRIDE.update({
            'nome': 'Vara Criminal da Comarca de Serra Talhada',
            'cargo': 'Juiz de Direito',
            'email': 'vara.serra@tjba.jus.br',
            'endereco': 'Rua Teste, 28',
        })
        PRECATORIA_OVERRIDE.update({
            'numero': '0000428-68.2026.8.05.0191',
            'processo_vosso': '0000000-00.0000.8.05.0191',
            'evento_cumprimento': '63',
            'parte_nome': 'ROGERIO EMANUEL SOUZA SILVA',
            'parte_papel': 'autor(a) do fato',
            'prazo': '5',
        })
        try:
            with patch(
                'expedir_oficios_por_tipo._obter_processo',
                return_value=self.processo,
            ):
                html, template, proc, dados, nome = _gerar_conteudo(
                    {
                        'rowText': (
                            '0000969-04.2026.8.05.0191 '
                            'VARA CRIMINAL DA COMARCA DE SERRA TALHADA PE '
                            'Juntada de Ofício'
                        ),
                        'procHref': '',
                    },
                    'CARTA PRECATÓRIA - INFORMAÇÕES',
                    self.user,
                    None,
                    assinante_nome='MARIA DO SOCORRO FIRMINO DINIZ',
                    assinante_cargo='SECRETÁRIA',
                    numero_documento='002/2026',
                )
        finally:
            DESTINATARIO_OVERRIDE.clear()
            PRECATORIA_OVERRIDE.clear()

        self.assertEqual(
            template.name,
            'Ofício — Carta Precatória — Solicitação de Informações',
        )
        self.assertIn('solicitar a Vossa Excelência', html)
        self.assertIn('ROGERIO EMANUEL SOUZA SILVA', html)
