"""Testes do fluxo local da Certidão de Crédito e da intimação do exequente."""

from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import Tenant
from base.utils import normalize_process_number
from processes.models import (
    DocumentTemplate, GeneratedDocument, Process,
)
from projudi.certidao_constants import NOME_CERTIDAO_CREDITO
from projudi.models import CertidaoRegistro


class FakeMovimentacaoService:
    last = None

    def __init__(self, user):
        self.user = user
        self.importar_calls = []
        self.intimar_calls = []
        FakeMovimentacaoService.last = self

    def importar(self, **kwargs):
        self.importar_calls.append(kwargs)
        return SimpleNamespace(
            logs=SimpleNamespace(
                filter=lambda **kw: SimpleNamespace(
                    order_by=lambda *a, **k: SimpleNamespace(
                        first=lambda: None,
                    )
                )
            )
        )

    def criar_log(self, *args, **kwargs):
        return None

    def executar_requests(self, record, **kwargs):
        return True

    def executar_com_intimacao(self, **kwargs):
        self.intimar_calls.append(kwargs)
        return True


class CertidaoCreditoFlowTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant Certidão de Crédito',
            cnpj='99.999.999/0001-99',
        )
        self.user = get_user_model().objects.create_user(
            email='credito-teste@local',
            password='x',
            first_name='Servidor',
            tenant=self.tenant,
        )
        self.client.force_login(self.user)

        self.numero = '0000647-18.2025.8.05.0191'
        self.processo = Process.objects.create(
            number=self.numero,
            number_normalized=normalize_process_number(self.numero),
            tenant=self.tenant,
            status='analyzing',
            projudi_url=(
                'https://projudi.tjba.jus.br/projudi/listagens/'
                'DadosProcesso?numeroProcesso=41020250749851'
            ),
        )
        self.modelo = DocumentTemplate.objects.create(
            name=NOME_CERTIDAO_CREDITO,
            template_type='certidao',
            html_template=(
                '<div>Certidão de Crédito — {{ processo }}</div>'
                '<div>Valor: {{ valor_total }}</div>'
            ),
            active=True,
        )

    def _gerar_credito(self):
        return self.client.post(
            reverse('projudi:certidao_credito_nova'),
            {
                'acao': 'gerar',
                'processo': self.numero,
                'data': '01/12/2026',
                'valor_total': '1.500,00',
                'valor_principal': '1.200,00',
                'honorarios': '300,00',
                'servidor': 'Ivan Guedes da Silva',
                'servidor_cargo': 'Secretário em Substituição',
                'evento_transito': '848',
                'proximo': 'detalhe',
            },
        )

    def test_gera_documento_e_registro_local(self):
        response = self._gerar_credito()
        self.assertEqual(response.status_code, 302)

        doc = GeneratedDocument.objects.order_by('-id').first()
        self.assertIsNotNone(doc)
        self.assertEqual(doc.template, self.modelo)
        self.assertIn('Certidão de Crédito', doc.html_content)

        registro = CertidaoRegistro.objects.order_by('-id').first()
        self.assertIsNotNone(registro)
        self.assertEqual(registro.tipo_prazo, 'certidao_credito')
        self.assertEqual(registro.status, 'gerada')
        self.assertEqual(registro.generated_document_id, doc.id)

        preview = self.client.get(response.url)
        self.assertEqual(preview.status_code, 200)
        self.assertContains(preview, 'Juntar certidão + intimar exequente')
        self.assertContains(preview, 'Certidão de Crédito — execução arquivada')

    def test_junta_e_intima_exequente_em_cinco_dias(self):
        response = self._gerar_credito()
        doc = GeneratedDocument.objects.order_by('-id').first()

        with patch(
            'projudi.movimentacao_service.MovimentacaoService',
            FakeMovimentacaoService,
        ):
            resposta = self.client.post(
                reverse('projudi:certidao_peticao_juntar_intimar'),
                {
                    'documento_id': doc.id,
                    'acao': 'juntar_intimar',
                    'processo_url': self.processo.projudi_url,
                },
            )

        self.assertEqual(resposta.status_code, 302)
        fake = FakeMovimentacaoService.last
        self.assertEqual(len(fake.importar_calls), 1)
        self.assertEqual(len(fake.intimar_calls), 1)
        intimacao = fake.intimar_calls[0]
        self.assertEqual(intimacao['polo_intimacao'], 'autores')
        self.assertEqual(intimacao['prazo_intimacao'], '2')
        self.assertIn('exequente/promovente', intimacao['observacao'])

        doc.refresh_from_db()
        self.assertTrue(doc.exported_to_projudi)

    def test_apos_juntada_permite_apenas_intimar(self):
        response = self._gerar_credito()
        doc = GeneratedDocument.objects.order_by('-id').first()
        doc.exported_to_projudi = True
        doc.save(update_fields=['exported_to_projudi'])

        with patch(
            'projudi.movimentacao_service.MovimentacaoService',
            FakeMovimentacaoService,
        ):
            resposta = self.client.post(
                reverse('projudi:certidao_peticao_juntar_intimar'),
                {
                    'documento_id': doc.id,
                    'acao': 'intimar',
                    'processo_url': self.processo.projudi_url,
                },
            )

        self.assertEqual(resposta.status_code, 302)
        fake = FakeMovimentacaoService.last
        self.assertEqual(fake.importar_calls, [])
        self.assertEqual(len(fake.intimar_calls), 1)
        self.assertEqual(fake.intimar_calls[0]['prazo_intimacao'], '2')
