"""Testes do polo do recorrente nas certidões de recurso inominado."""

from django.contrib.auth import get_user_model
from django.test import TestCase

from accounts.models import Tenant
from processes.models import Party, Process
from projudi.certidao_peticao_views import _polo_recorrente_processo


class PoloRecorrenteCertidaoTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant Polo', cnpj='33.333.333/0001-33')
        self.user = get_user_model().objects.create_user(
            email='polo@local', password='x', tenant=self.tenant)
        self.processo = Process.objects.create(
            number='0003443-45.2026.8.05.0191',
            number_normalized='00034434520268050191',
            tenant=self.tenant,
            status='analyzing',
        )

    def test_recorrente_no_polo_ativo_aponta_polo_passivo(self):
        Party.objects.create(
            process=self.processo,
            tenant=self.tenant,
            name='LUCIDELMA DO NASCIMENTO SILVA',
            role='exequente',
        )
        self.assertEqual(
            _polo_recorrente_processo(
                self.user, self.processo,
                'LUCIDELMA DO NASCIMENTO SILVA',
            ),
            'autores',
        )

    def test_recorrente_no_polo_passivo_aponta_polo_ativo(self):
        Party.objects.create(
            process=self.processo,
            tenant=self.tenant,
            name='CREFISA SA CREDITO FINANCIAMENTO E INVESTIMENTOS',
            role='executado',
        )
        self.assertEqual(
            _polo_recorrente_processo(
                self.user, self.processo,
                'CREFISA SA CREDITO FINANCIAMENTO E INVESTIMENTOS',
            ),
            'res',
        )
