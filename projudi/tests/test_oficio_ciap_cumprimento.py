"""Testes do ofício CIAP de acompanhamento da transação penal."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from accounts.models import Tenant
from base.utils import normalize_process_number
from processes.models import DocumentTemplate, Party, Process
from projudi.oficio_ciap import (
    eh_cumprimento_transacao,
    extrair_cumpridor,
    parte_por_cumpridor,
    template_cumprimento,
)


TEXTO_DESPACHO = (
    'Trata-se de termo circunstanciado em que o(a) autor(a) do fato '
    'ITALO MAURICIO VIDAL MARQUES transacionou no evento 19 e, foi '
    'determinado o arquivamento com relação a Gabriel Fernandes de Melo '
    'no evento 57. Solicite-se à Central Integrada de Alternativas Penais '
    '- CIAP informações a respeito do efetivo cumprimento da transação '
    'penal pelo(a) cumpridor(a) ITALO MAURICIO VIDAL MARQUES.'
)


class OficioCiapCumprimentoTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant Ofício CIAP',
            cnpj='55.555.555/0001-55',
        )
        self.user = get_user_model().objects.create_user(
            email='oficio-ciap@local',
            password='x',
            first_name='Servidor',
            tenant=self.tenant,
        )
        self.numero = '0001065-19.2026.8.05.0191'
        self.processo = Process.objects.create(
            number=self.numero,
            number_normalized=normalize_process_number(self.numero),
            tenant=self.tenant,
            status='analyzing',
        )

    def test_reconhece_e_extrai_cumpridor(self):
        self.assertTrue(eh_cumprimento_transacao(TEXTO_DESPACHO))
        self.assertEqual(
            extrair_cumpridor(TEXTO_DESPACHO),
            'ITALO MAURICIO VIDAL MARQUES',
        )

    def test_nao_confunde_homologacao_inicial_com_acompanhamento(self):
        texto = (
            'HOMOLOGO por sentença a transação realizada, condicionando '
            'seus efeitos ao cumprimento integral.'
        )
        self.assertFalse(eh_cumprimento_transacao(texto))
        self.assertEqual(extrair_cumpridor(texto), '')

    def test_template_de_acompanhamento_foi_instalado(self):
        template = template_cumprimento()
        self.assertIsNotNone(template)
        self.assertIn('CIAP', template.name)
        self.assertIn('Cumprimento', template.name)
        html = template.render({
            'processo': self.numero,
            'numero_documento': '001/2026',
            'despacho_autor': 'MARTINHO FERRAZ DA NOBREGA JUNIOR',
            'parte': {
                'nome': 'ITALO MAURICIO VIDAL MARQUES',
                'rg': '123456',
                'cpf_cnpj': '98765432100',
                'nome_pai': 'PAI DO CUMPRIDOR',
                'nome_mae': 'MAE DO CUMPRIDOR',
            },
            'assinante_nome': 'IVAN GUEDES DA SILVA',
            'assinante_cargo': 'SECRETÁRIO EM SUBSTITUIÇÃO',
        })
        self.assertIn('ITALO MAURICIO VIDAL MARQUES', html)
        self.assertIn('RG nº', html)
        self.assertIn('CPF nº', html)
        self.assertIn('ciap.pauloafonso@seap.ba.gov.br', html)
        self.assertIn('CENTRAL INTEGRADA DE ALTERNATIVAS PENAIS', html)

    def test_parte_traz_dados_do_processo(self):
        Party.objects.create(
            process=self.processo,
            tenant=self.tenant,
            name='ITALO MAURICIO VIDAL MARQUES',
            name_normalized='italo mauricio vidal marques',
            role='reu',
            rg='123456',
            cpf_cnpj='98765432100',
            nome_pai='PAI DO CUMPRIDOR',
            nome_mae='MAE DO CUMPRIDOR',
            phone='(75) 99999-9999',
        )
        parte = parte_por_cumpridor(
            self.processo, 'ITALO MAURICIO VIDAL MARQUES'
        )
        self.assertIsNotNone(parte)
        self.assertEqual(parte.name, 'ITALO MAURICIO VIDAL MARQUES')
        self.assertEqual(parte.rg, '123456')
        self.assertEqual(parte.cpf_cnpj, '98765432100')
        self.assertEqual(parte.nome_pai, 'PAI DO CUMPRIDOR')
        self.assertEqual(parte.nome_mae, 'MAE DO CUMPRIDOR')

    def test_modalidade_usa_template_novo_e_parte_do_despacho(self):
        Party.objects.create(
            process=self.processo,
            tenant=self.tenant,
            name='ITALO MAURICIO VIDAL MARQUES',
            name_normalized='italo mauricio vidal marques',
            role='reu',
            rg='123456',
            cpf_cnpj='98765432100',
            nome_pai='PAI DO CUMPRIDOR',
            nome_mae='MAE DO CUMPRIDOR',
        )
        from expedir_oficios_por_tipo import _gerar_conteudo

        with patch(
            'expedir_oficios_por_tipo._obter_processo',
            return_value=self.processo,
        ):
            html, template, proc, dados, nome = _gerar_conteudo(
                {
                    'rowText': TEXTO_DESPACHO,
                    'procHref': '',
                },
                'CIAP - SOLICITAÇÃO DE INFORMAÇÕES SOBRE CUMPRIMENTO',
                None,
                None,
                assinante_nome='IVAN GUEDES DA SILVA',
                assinante_cargo='SECRETÁRIO EM SUBSTITUIÇÃO',
                numero_documento='001/2026',
            )

        self.assertIsNotNone(template)
        self.assertEqual(
            template.name,
            'Ofício CIAP — Solicitação de Informações sobre Cumprimento',
        )
        self.assertEqual(nome, 'ITALO MAURICIO VIDAL MARQUES')
        self.assertIn('ITALO MAURICIO VIDAL MARQUES', html)
        self.assertTrue(dados.get('cumprimento_transacao'))

    def test_processo_importado_recebe_url_da_lista(self):
        from expedir_oficios_por_tipo import _obter_processo

        self.processo.projudi_url = ''
        self.processo.save(update_fields=['projudi_url'])
        item = {
            'rowText': self.numero,
            'procHref': (
                'https://projudi.tjba.jus.br/projudi/listagens/'
                'DadosProcesso?numeroProcesso=41020261652912'
            ),
        }
        proc = _obter_processo(item, self.user, None)
        self.assertIsNotNone(proc)
        self.assertIn(
            'numeroProcesso=41020261652912',
            proc.projudi_url,
        )
