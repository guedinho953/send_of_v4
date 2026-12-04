"""Teste da certidão de contrarrazões ao recurso inominado."""

from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import Tenant
from base.utils import normalize_process_number
from processes.models import DocumentTemplate, GeneratedDocument, Process
from projudi.models import CertidaoRegistro, MovimentacaoRecord


class DataFixa(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 3)


class CertidaoContrarrazoesTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant Contrarrazões',
            cnpj='66.666.666/0001-66',
        )
        self.user = get_user_model().objects.create_user(
            email='contrarrazoes-teste@local',
            password='x',
            first_name='Servidor',
            tenant=self.tenant,
        )
        self.client.force_login(self.user)
        self.numero = '0002416-27.2026.8.05.0191'
        self.processo = Process.objects.create(
            number=self.numero,
            number_normalized=normalize_process_number(self.numero),
            tenant=self.tenant,
            status='analyzing',
            projudi_url=(
                'https://projudi.tjba.jus.br/projudi/listagens/'
                'DadosProcesso?numeroProcesso=41020263740707'
            ),
        )
        DocumentTemplate.objects.create(
            name='Certidão de Prazo',
            template_type='certidao',
            html_template=(
                '<div>{{ processo }}</div>'
                '<div>PROMOVIDO(A)(S): {{ parte }}</div>'
                '<div>RECORRENTE: {{ recorrente }}</div>'
                '<div>{{ observacao_prazo }}</div>'
            ),
            active=True,
        )
        DocumentTemplate.objects.create(
            name=(
                'RECORRENTE ESPECÍFICO - DECURSO DO PRAZO PARA '
                'CONTRARRAZÕES AO RECURSO'
            ),
            template_type='certidao',
            html_template=(
                '<div>CERTIDÃO DE DECURSO</div>'
                '<div>PARTE: {{ parte }}</div>'
                '<div>DECURSO: {{ data_decurso }}</div>'
            ),
            active=True,
        )

    def test_certidao_vinculada_ao_recorrente_sem_promovido(self):
        intimacao = {
            'evento': '42',
            'data': date(2026, 11, 18),
            'meio': 'intimacao',
            'texto': 'Intimar recorridas para contrarrazões.',
            'parte': '',
            'recorrente': 'BRAZA BANK S A BANCO DE CAMBIO',
            'recorrido': 'BANCO BRADESCO S A',
        }
        with patch(
            'projudi.certidao_peticao_views.date',
            DataFixa,
        ), patch(
            'projudi.evento_processo_service.'
            'localizar_intimacao_do_processo',
            return_value=intimacao,
        ):
            response = self.client.post(
                reverse('projudi:certidao_peticao_gerar'),
                {
                    'tipo': 'tempestividade_contrarrazoes',
                    'processo': self.numero,
                    'processo_url': self.processo.projudi_url,
                    'evento_intimacao': '42',
                },
            )

        self.assertEqual(response.status_code, 200)
        doc = GeneratedDocument.objects.order_by('-id').first()
        self.assertIsNotNone(doc)
        self.assertIn('BRAZA BANK S A BANCO DE CAMBIO', doc.html_content)
        self.assertNotIn('BANCO BRADESCO S A', doc.html_content)
        self.assertNotIn('não identificado', doc.html_content)
        self.assertEqual(
            doc.html_content.count('Aguarde-se o prazo para contrarrazões'),
            1,
        )

        registro = CertidaoRegistro.objects.filter(
            generated_document=doc,
        ).first()
        self.assertIsNotNone(registro)
        self.assertEqual(
            registro.tipo_prazo, 'tempestividade_contrarrazoes')
        self.assertEqual(
            registro.parte, 'BRAZA BANK S A BANCO DE CAMBIO')
        self.assertIsNotNone(registro.ultimo_dia)
        self.assertIsNotNone(registro.data_decurso)

    def test_certifica_contrarrazoes_tempestivas(self):
        intimacao = {
            'evento': '42',
            'data': date(2026, 11, 18),
            'meio': 'intimacao',
            'texto': 'Intimar recorridas para contrarrazões.',
            'parte': '',
            'recorrente': 'BRAZA BANK S A BANCO DE CAMBIO',
            'recorrido': 'BANCO BRADESCO S A',
        }
        with patch(
            'projudi.evento_processo_service.'
            'localizar_intimacao_do_processo',
            return_value=intimacao,
        ):
            response = self.client.post(
                reverse('projudi:certidao_peticao_gerar'),
                {
                    'tipo': 'tempestividade_contrarrazoes',
                    'processo': self.numero,
                    'processo_url': self.processo.projudi_url,
                    'evento_intimacao': '42',
                    'data_envio': '26/11/2026',
                },
            )

        self.assertEqual(response.status_code, 200)
        doc = GeneratedDocument.objects.order_by('-id').first()
        self.assertIn(
            'foram apresentadas em 26/11/2026, tempestivas',
            doc.html_content,
        )
        self.assertIn('termo final em 03/12/2026', doc.html_content)
        self.assertIn('decurso em 04/12/2026', doc.html_content)

    def test_decurso_em_curso_cria_observacao(self):
        intimacao = {
            'evento': '42',
            'data': date(2026, 11, 18),
            'meio': 'intimacao',
            'texto': 'Intimar recorridas para contrarrazões.',
            'parte': '',
            'recorrente': 'BRAZA BANK S A BANCO DE CAMBIO',
            'recorrido': 'BANCO BRADESCO S A',
        }
        with patch(
            'projudi.certidao_peticao_views.date',
            DataFixa,
        ), patch(
            'projudi.evento_processo_service.'
            'localizar_intimacao_do_processo',
            return_value=intimacao,
        ):
            response = self.client.post(
                reverse('projudi:certidao_peticao_gerar'),
                {
                    'tipo': 'decurso_contrarrazoes',
                    'processo': self.numero,
                    'processo_url': self.processo.projudi_url,
                    'evento_intimacao': '42',
                    'documento_texto': 'Mero expediente',
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertIn('/movimentacoes/', response.url)
        record = MovimentacaoRecord.objects.order_by('-id').first()
        self.assertIsNotNone(record)
        self.assertIn(
            'Aguarde-se o prazo para as contrarrazões',
            record.observacao,
        )
        self.assertNotIn('Mero expediente', record.observacao)
        self.assertIn('(10 dias) do BANCO BRADESCO S A', record.observacao)
        self.assertIn(
            'tendo como recorrente BRAZA BANK S A BANCO DE CAMBIO',
            record.observacao,
        )
        self.assertIn('conforme intimação - evento 42', record.observacao)
        self.assertIn('03/12/2026', record.observacao)
        self.assertIn('04/12/2026', record.observacao)
        self.assertEqual(record.codigo_movimentacao, '11383')
        self.assertEqual(GeneratedDocument.objects.count(), 0)

    def test_decurso_usa_parte_do_evento_de_intimacao(self):
        intimacao = {
            'evento': '46',
            'data': date(2026, 11, 18),
            'meio': 'intimacao',
            'texto': 'Juntada de Outros Tipos de Documentos Para WAGNER.',
            'parte': 'WAGNER WANTUY DE BARROS ALVES',
            'recorrente': 'BRAZA BANK S A BANCO DE CAMBIO',
            'recorrido': 'BANCO BRADESCO S A',
        }
        with patch(
            'projudi.certidao_peticao_views.date',
            DataFixa,
        ), patch(
            'projudi.evento_processo_service.'
            'localizar_intimacao_do_processo',
            return_value=intimacao,
        ):
            response = self.client.post(
                reverse('projudi:certidao_peticao_gerar'),
                {
                    'tipo': 'decurso_contrarrazoes',
                    'processo': self.numero,
                    'processo_url': self.processo.projudi_url,
                    'evento_intimacao': '46',
                },
            )

        self.assertEqual(response.status_code, 302)
        record = MovimentacaoRecord.objects.order_by('-id').first()
        self.assertIn(
            'do WAGNER WANTUY DE BARROS ALVES',
            record.observacao,
        )
        self.assertNotIn('BANCO BRADESCO S A', record.observacao)

    def test_decurso_decorrido_cria_certidao(self):
        intimacao = {
            'evento': '42',
            'data': date(2026, 1, 10),
            'meio': 'intimacao',
            'texto': 'Intimar recorridas para contrarrazões.',
            'parte': '',
            'recorrente': 'BRAZA BANK S A BANCO DE CAMBIO',
            'recorrido': 'BANCO BRADESCO S A',
        }
        with patch(
            'projudi.evento_processo_service.'
            'localizar_intimacao_do_processo',
            return_value=intimacao,
        ):
            response = self.client.post(
                reverse('projudi:certidao_peticao_gerar'),
                {
                    'tipo': 'decurso_contrarrazoes',
                    'processo': self.numero,
                    'processo_url': self.processo.projudi_url,
                    'evento_intimacao': '42',
                },
            )

        self.assertEqual(response.status_code, 200)
        doc = GeneratedDocument.objects.order_by('-id').first()
        self.assertIsNotNone(doc)
        self.assertEqual(
            doc.template.name,
            'RECORRENTE ESPECÍFICO - DECURSO DO PRAZO PARA '
            'CONTRARRAZÕES AO RECURSO',
        )
        self.assertIn('BRAZA BANK S A BANCO DE CAMBIO', doc.html_content)
        self.assertNotIn('BANCO BRADESCO S A', doc.html_content)
        registro = CertidaoRegistro.objects.filter(
            generated_document=doc,
        ).first()
        self.assertEqual(registro.tipo_prazo, 'decurso_contrarrazoes')
