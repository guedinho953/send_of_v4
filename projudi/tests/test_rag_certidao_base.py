"""Teste do clone de RAG de certidão a partir de outra RAG de certidão."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import Tenant
from base.utils import normalize_process_number
from processes.models import DocumentTemplate, Process, RAGExample


class RagCertidaoBaseTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant certidão base',
            cnpj='33.333.333/0001-33',
        )
        self.user = get_user_model().objects.create_user(
            email='teste-certidao-base@local',
            password='x',
            first_name='Teste',
            tenant=self.tenant,
        )
        self.client.force_login(self.user)
        numero = '0003626-16.2026.8.05.0191'
        self.proc = Process.objects.create(
            number=numero,
            number_normalized=normalize_process_number(numero),
            tenant=self.tenant,
        )
        self.template = DocumentTemplate.objects.create(
            name='Certidão Base de Teste',
            template_type='certidao',
            html_template='<p>{{ processo }}</p>',
            active=True,
        )
        self.base = RAGExample.objects.create(
            process=self.proc,
            tenant=self.tenant,
            despacho_ato='DECURSO BASE',
            despacho_observacao='Texto base diferente do novo despacho.',
            despacho_autor='JUIZ BASE',
            evento_peticao='20',
            evento_intimacao='31',
            intimacoes=[{'evento': '31', 'parte': 'FULANO'}],
            tipo_certidao='decurso_pagamento',
            tipo_localizador='SISBAJUD',
            localizador='22614',
            tipo_conclusao='1',
            juiz_conclusao='41201',
            seguranca_juizo='integral',
            similaridade_minima=55,
            prazo_dias=15,
            modo_saida='observacao_11383',
            observacao_tempestiva='Tempestivo base.',
            observacao_intempestiva='Intempestivo base.',
            acoes_fluxo=['juntar', 'intimar'],
            sequencia_cumprimento=[
                {'tipo': 'movimentacao', 'codigo_mov': '581'},
            ],
            active=True,
        )
        self.base.suggested_templates.add(self.template)

    def test_form_exibe_similaridade_minima(self):
        response = self.client.get(reverse('projudi:rag_certidao_nova'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="similaridade_minima"')

    @patch('projudi.rag_certidao_views._texto_documento')
    @patch('projudi.services.ProjudiService._get_session_from_cookies')
    def test_clona_configuracao_e_modelo_da_base(self, sessao, texto_doc):
        sessao.return_value = (object(), {})
        texto_doc.return_value = (
            'DESPACHO: certifique-se o decurso do prazo para pagamento '
            'voluntário, com intimação e manifestação da parte.'
        )
        resposta = self.client.post(
            reverse('projudi:movimentacao_criar_rag'),
            {
                'processo': self.proc.number,
                'tipo': 'Despacho',
                'data': '01/12/2026',
                'evento': '10',
                'link_documento': 'http://exemplo/doc',
                'modo': 'certidao',
                'rag_base_certidao_id': str(self.base.id),
            },
        )
        self.assertEqual(resposta.status_code, 302)
        nova = RAGExample.objects.filter(
            process=self.proc,
        ).exclude(id=self.base.id).order_by('-id').first()
        self.assertIsNotNone(nova)
        self.assertEqual(nova.tipo_certidao, 'decurso_pagamento')
        self.assertEqual(nova.tipo_localizador, 'SISBAJUD')
        self.assertEqual(nova.localizador, '22614')
        self.assertEqual(nova.tipo_conclusao, '1')
        self.assertEqual(nova.juiz_conclusao, '41201')
        self.assertEqual(nova.seguranca_juizo, 'integral')
        self.assertEqual(nova.similaridade_minima, 55)
        self.assertEqual(nova.prazo_dias, 15)
        self.assertEqual(nova.modo_saida, 'observacao_11383')
        self.assertEqual(nova.acoes_fluxo, ['juntar', 'intimar'])
        self.assertEqual(nova.despacho_autor, 'JUIZ BASE')
        self.assertEqual(nova.evento_peticao, '20')
        self.assertEqual(nova.evento_intimacao, '31')
        self.assertEqual(
            nova.intimacoes,
            [{'evento': '31', 'parte': 'FULANO'}],
        )
        self.assertEqual(
            nova.sequencia_cumprimento,
            [{'tipo': 'movimentacao', 'codigo_mov': '581'}],
        )
        self.assertIn(self.template, nova.suggested_templates.all())
