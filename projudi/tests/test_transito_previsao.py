"""Teste da previsão de trânsito e da serialização do prazo_info."""

from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import Tenant
from base.utils import normalize_process_number
from processes.models import DocumentTemplate, GeneratedDocument, Process
from projudi.models import CertidaoRegistro


class FakeTransitoService:
    def __init__(self, user):
        self.user = user

    def analisar(self, processo):
        return {
            'processo': processo,
            'url': (
                'https://projudi.tjba.jus.br/projudi/listagens/'
                'DadosProcesso?numeroProcesso=41020250749851'
            ),
            'partes': [
                {
                    'nome': 'Autor A',
                    'papel': 'AUTOR',
                    'status': 'TRANSITADO',
                    'data_intimacao': date(2026, 11, 1),
                    'ultimo_dia': date(2026, 11, 10),
                    'decurso': date(2026, 11, 11),
                },
                {
                    'nome': 'Réu B',
                    'papel': 'RÉU',
                    'status': 'PRAZO EM CURSO',
                    'data_intimacao': date(2026, 11, 10),
                    'ultimo_dia': date(2026, 11, 20),
                    'decurso': date(2026, 11, 23),
                },
            ],
            'sentenca': {
                'evento': '123',
                'data': date(2026, 10, 1),
                'texto': 'Sentença',
            },
            'recurso': None,
        }


class TransitoPrevisaoTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant Trânsito',
            cnpj='88.888.888/0001-88',
        )
        self.user = get_user_model().objects.create_user(
            email='transito-teste@local',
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
        DocumentTemplate.objects.create(
            name='Certidão de Prazo',
            template_type='certidao',
            html_template='<div>{{ processo }}</div>',
            active=True,
        )

    def test_previsao_inclui_data_e_prazo_info_serializavel(self):
        with patch(
            'projudi.transito_julgado_views.TransitoJulgadoService',
            FakeTransitoService,
        ):
            response = self.client.post(
                reverse('projudi:transito_julgado_certidao'),
                {'processo': self.numero, 'escopo': 'todos'},
            )

        self.assertEqual(response.status_code, 302)
        doc = GeneratedDocument.objects.order_by('-id').first()
        self.assertIsNotNone(doc)
        self.assertIn('23/11/2026', doc.html_content)
        self.assertIn('Réu B', doc.html_content)

        registro = CertidaoRegistro.objects.filter(
            generated_document=doc,
        ).first()
        self.assertIsNotNone(registro)
        self.assertEqual(
            registro.prazo_info.get('previsao'),
            '2026-11-23',
        )
        self.assertEqual(
            registro.prazo_info['transito'][1]['decurso'],
            '2026-11-23',
        )
