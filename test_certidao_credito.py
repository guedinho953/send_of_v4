"""Testes da Certidão de Crédito e do fluxo Juntar/Intimar."""

from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import Tenant
from processes.models import DocumentTemplate, Party, Process
from projudi.certidao_contexto import contexto_certidao
from projudi.certidao_credito import (
    contexto_certidao_credito, extrair_valores_texto,
)
from projudi.certidao_credito_service import NOME_MODELO
from projudi.juntar_service import _polo_intimacao, _prazo_intimacao
from projudi.models import PrazoDjenRecord


class CertidaoCreditoTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant crédito', cnpj='11.111.111/0001-11')
        self.user = get_user_model().objects.create_user(
            email='teste-credito@local', password='x',
            first_name='Teste', tenant=self.tenant)
        self.client.force_login(self.user)
        self.processo = Process.objects.create(
            number='0002416-27.2026.8.05.0191',
            number_normalized='00024162720268050191',
            tenant=self.tenant,
            value='1234.56',
            distribution_date=date(2026, 1, 10),
            class_processual='Execução de Título Extrajudicial',
        )
        Party.objects.create(
            tenant=self.tenant, process=self.processo, name='EXEQUENTE',
            role='exequente', cpf_cnpj='111.111.111-11',
            address='Rua A', lawyer_name='ADVOGADO OAB/BA 12345')
        Party.objects.create(
            tenant=self.tenant, process=self.processo, name='EXECUTADO',
            role='executado', cpf_cnpj='222.222.222-22',
            address='Rua B')
        DocumentTemplate.objects.create(
            name=NOME_MODELO, template_type='certidao', active=True,
            html_template=(
                '<p>{{ processo }}|{{ exequente_nome }}|'
                '{{ exequente_cpf_cnpj }}|{{ exequente_oab }}|'
                '{{ executado_nome }}|{{ data_distribuicao }}|'
                '{{ valor_total }}|{{ observacao_valor }}|'
                '{% if incluir_transito %}{{ evento_transito }}{% endif %}'
                '</p>'))

    def test_extrai_resultado_de_calculo_da_contadoria(self):
        valores = extrair_valores_texto(
            'Principal R$ 1.000,00; juros R$ 100,00; '
            'honorários R$ 200,00; total do débito R$ 1.300,00.')
        self.assertEqual(valores['total'], '1.300,00')
        self.assertEqual(valores['valor_principal'], '1.000,00')
        self.assertEqual(valores['juros'], '100,00')
        self.assertEqual(valores['honorarios'], '200,00')

    def test_contexto_comum_disponivel_para_qualquer_certidao(self):
        ctx = contexto_certidao(self.processo)
        self.assertEqual(ctx['autor_nome'], 'EXEQUENTE')
        self.assertEqual(ctx['reu_nome'], 'EXECUTADO')
        self.assertEqual(ctx['numero_processo'], self.processo.number)
        self.assertEqual(ctx['valor_causa'], 'R$ 1.234,56')
        self.assertEqual(ctx['vara_nome'], '2ª Vara do Sistema dos Juizados Especiais')

    def test_contexto_extrai_partes_e_valores(self):
        ctx = contexto_certidao_credito(
            self.processo,
            valor_principal='1.000,00',
            honorarios='234,56',
            valor_total='1.234,56',
            usar_contadoria=True,
            incluir_transito=True,
        )
        self.assertEqual(ctx['exequente_nome'], 'EXEQUENTE')
        self.assertEqual(ctx['exequente_cpf_cnpj'], '111.111.111-11')
        self.assertEqual(ctx['executado_nome'], 'EXECUTADO')
        self.assertEqual(ctx['exequente_oab'], '12345')
        self.assertEqual(ctx['data_distribuicao'], '10/01/2026')
        self.assertEqual(ctx['valor_total'], 'R$ 1.234,56')
        self.assertEqual(ctx['valor_principal'], 'R$ 1.000,00')
        self.assertEqual(ctx['honorarios'], 'R$ 234,56')
        self.assertIn('contadoria', ctx['observacao_valor'])
        self.assertTrue(ctx['incluir_transito'])
        self.assertEqual(ctx['evento_transito'], '848')

    @patch('projudi.certidao_credito_views.escrever_certidao')
    def test_view_gera_registro(self, escrever):
        resposta = self.client.post(
            reverse('projudi:certidao_credito_nova'),
            {
                'processo': self.processo.number,
                'acao': 'gerar',
                'valor_total': '1.234,56',
                'valor_principal': '1.000,00',
                'honorarios': '234,56',
                'incluir_transito': 'on',
                'evento_transito': '848',
                'data': '01/12/2026',
                'servidor': 'SERVIDOR',
                'servidor_cargo': 'Secretário',
                'proximo': 'detalhe',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        registro = PrazoDjenRecord.objects.get(
            processo=self.processo.number,
            tipo_prazo='certidao_credito',
        )
        self.assertEqual(registro.parte, 'EXEQUENTE')
        self.assertEqual(registro.acoes_fluxo, ['juntar', 'intimar'])
        self.assertTrue(registro.certidao_path)
        self.assertTrue(escrever.called)
        self.assertTrue(registro.prazo_info['incluir_transito'])

    @patch('projudi.certidao_views._texto_do_evento')
    def test_busca_valor_no_evento(self, texto_evento):
        texto_evento.return_value = (
            'Total da execução R$ 2.500,00; principal R$ 2.100,00; '
            'honorários R$ 400,00.', None)
        resposta = self.client.post(
            reverse('projudi:certidao_credito_nova'),
            {
                'processo': self.processo.number,
                'acao': 'buscar_valor',
                'evento_valor': '148',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, '2.500,00')
        self.assertContains(resposta, '2.100,00')
        self.assertContains(resposta, '400,00')

    def test_formulario_renderiza(self):
        resposta = self.client.get(reverse('projudi:certidao_credito_nova'))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Certidão de Crédito')
        self.assertContains(resposta, 'Cálculo do débito pela contadoria')

    def test_juntar_intimar_usa_exequente_e_prazo_cinco(self):
        registro = SimpleNamespace(tipo_prazo='certidao_credito')
        self.assertEqual(_polo_intimacao(registro, 'outro'), 'autores')
        self.assertEqual(_prazo_intimacao(registro, 'outro'), '5')

    @patch('projudi.certidao_credito_service.gerar_certidao_credito')
    @patch('projudi.transito_julgado_views.MovimentacaoService')
    @patch('projudi.transito_julgado_views.TransitoJulgadoService')
    def test_mov848_pode_gerar_credito_no_ato_continuo(
            self, transito, movimentacao, gerar_credito):
        transito.return_value.analisar.return_value = {
            'processo': self.processo.number,
            'url': 'https://projudi/processo?numeroProcesso=123',
            'status_geral': 'TRANSITADO',
            'sentenca': {'evento': '10'},
            'partes': [{
                'nome': 'EXEQUENTE', 'papel': 'PROMOVENTE',
                'status': 'TRANSITADO', 'explicacao': '',
            }],
        }
        movimentacao.return_value.importar.return_value = (
            SimpleNamespace(id=123))
        gerar_credito.return_value = (
            SimpleNamespace(id=99), {'exequente_nome': 'EXEQUENTE'}, 'x.html')

        resposta = self.client.post(
            reverse('projudi:transito_julgado_criar'),
            {
                'processo': self.processo.number,
                'escopo': 'todos',
                'incluir_certidao_credito': 'on',
            },
        )

        self.assertEqual(resposta.status_code, 302)
        self.assertEqual(
            resposta.url,
            reverse('projudi:certidao_juntar_intimar', args=[99]),
        )
        gerar_credito.assert_called_once()
