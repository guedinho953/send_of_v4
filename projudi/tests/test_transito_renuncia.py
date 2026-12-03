"""Testes do registro manual de renúncia e da certidão de renúncia."""

from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import Tenant
from base.utils import normalize_process_number
from processes.models import DocumentTemplate, GeneratedDocument, Process
from projudi.models import CertidaoRegistro, TransitoRenuncia
from projudi.transito_julgado_service import TransitoJulgadoService


class FakeTransito:
    status = 'PRAZO EM CURSO'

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
                    'nome': 'Réu B',
                    'papel': 'RÉU',
                    'status': self.status,
                    'data_renuncia': (
                        date(2026, 12, 1)
                        if self.status == 'RENÚNCIA/DISPENSA'
                        else None
                    ),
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
            'status_geral': (
                'TRANSITADO'
                if self.status == 'RENÚNCIA/DISPENSA'
                else 'NÃO TRANSITADO'
            ),
        }


class TransitoRenunciaTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant Renúncia',
            cnpj='77.777.777/0001-77',
        )
        self.user = get_user_model().objects.create_user(
            email='renuncia-teste@local',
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

    def test_registra_renuncia_e_atualiza_previa(self):
        with patch(
            'projudi.transito_julgado_views.TransitoJulgadoService',
            FakeTransito,
        ):
            response = self.client.post(
                reverse('projudi:transito_julgado'),
                {
                    'processo': self.numero,
                    'acao': 'renuncia',
                    'parte_nome': 'Réu B',
                    'data': '2026-12-01',
                },
            )

        self.assertEqual(response.status_code, 200)
        renuncia = TransitoRenuncia.objects.get(
            process=self.processo,
            parte_nome='Réu B',
        )
        self.assertEqual(renuncia.data, date(2026, 12, 1))
        self.assertContains(response, 'RENÚNCIA/DISPENSA')
        self.assertContains(response, 'Renúncia: 01/12/2026')

    def test_gera_certidao_de_renuncia(self):
        TransitoRenuncia.objects.create(
            process=self.processo,
            parte_nome='Réu B',
            data=date(2026, 12, 1),
            user=self.user,
        )
        with patch(
            'projudi.transito_julgado_views.TransitoJulgadoService',
            FakeTransito,
        ):
            FakeTransito.status = 'RENÚNCIA/DISPENSA'
            response = self.client.post(
                reverse('projudi:transito_julgado_certidao'),
                {
                    'processo': self.numero,
                    'escopo': 'certidao_renuncia',
                    'parte_nome': 'Réu B',
                },
            )
            FakeTransito.status = 'PRAZO EM CURSO'

        self.assertEqual(response.status_code, 302)
        doc = GeneratedDocument.objects.order_by('-id').first()
        self.assertIn('RENÚNCIA AO PRAZO RECURSAL', doc.html_content)
        self.assertIn('Réu B', doc.html_content)
        registro = CertidaoRegistro.objects.filter(
            generated_document=doc,
        ).first()
        self.assertIsNotNone(registro)
        self.assertEqual(registro.tipo_prazo, 'renuncia_prazo')

    def test_status_usa_renuncia_local(self):
        renuncia = TransitoRenuncia.objects.create(
            process=self.processo,
            parte_nome='Réu B',
            data=date(2026, 12, 1),
            user=self.user,
        )
        service = TransitoJulgadoService(self.user)
        service._renuncias = {'REUB': renuncia}
        status, info = service._status_parte(
            {'nome': 'Réu B'},
            None,
            None,
            set(),
            [],
        )
        self.assertEqual(status, 'RENÚNCIA/DISPENSA')
        self.assertEqual(info['data_renuncia'], date(2026, 12, 1))

    def test_sentenca_prefere_decisao_dos_embargos_de_declaracao(self):
        service = TransitoJulgadoService(self.user)
        movs = [
            {
                'evento': '59',
                'texto': (
                    '59 Julgada procedente a ação 13/05/26 '
                    'MARTINHO FERRAZ DA NOBREGA JUNIOR'
                ),
            },
            {
                'evento': '67',
                'texto': (
                    '67 Embargos de Declaração Não Acolhidos '
                    '20/05/26 MARTINHO FERRAZ DA NOBREGA JUNIOR'
                ),
            },
        ]
        sentenca = service._sentenca(movs)
        self.assertEqual(sentenca['evento'], '67')
        self.assertIn('Embargos de Declaração', sentenca['texto'])

    def test_sentenca_mantem_julgamento_sem_embargos(self):
        service = TransitoJulgadoService(self.user)
        movs = [
            {'evento': '59', 'texto': '59 Julgada procedente a ação'},
            {
                'evento': '60',
                'texto': '60 Intimação da sentença - referente ao evento 59',
            },
        ]
        sentenca = service._sentenca(movs)
        self.assertEqual(sentenca['evento'], '59')
