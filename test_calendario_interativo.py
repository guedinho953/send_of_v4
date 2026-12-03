"""Testes do calendário interativo e da calculadora de prazo."""

from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import Tenant
from projudi.models import Feriado, SuspensaoPrazo


class CalendarioInterativoTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant calendário',
            cnpj='66.666.666/0001-66',
        )
        self.user = get_user_model().objects.create_user(
            email='calendario@local',
            password='x',
            first_name='Calendário',
            tenant=self.tenant,
        )
        self.client.force_login(self.user)

    def test_pagina_calendario(self):
        resposta = self.client.get(reverse('projudi:calendario_forense'))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Calendário Forense')

    def test_dados_do_calendario(self):
        resposta = self.client.get(
            reverse('projudi:calendario_dados'),
            {'ano': 2026, 'mes': 10},
        )
        self.assertEqual(resposta.status_code, 200)
        dados = resposta.json()
        self.assertEqual(dados['ano'], 2026)
        self.assertEqual(dados['mes'], 10)
        self.assertIn('dias', dados)

    def test_calcular_prazo(self):
        resposta = self.client.post(
            reverse('projudi:calcular_prazo'),
            {
                'data_inicio': '2026-10-26',
                'dias': '5',
                'modo': 'uteis',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        dados = resposta.json()
        self.assertIn('ultimo_dia', dados)
        self.assertIn('data_decurso', dados)
        self.assertIn('relatorio', dados)
        self.assertGreaterEqual(dados['ultimo_dia'], '2026-10-26')

    def test_marcar_feriado(self):
        resposta = self.client.post(
            reverse('projudi:marcar_dia'),
            {
                'data': '2026-10-30',
                'tipo': 'feriado',
                'nome': 'Feriado de teste',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.json()['ok'])
        self.assertTrue(Feriado.objects.filter(
            tenant=self.tenant,
            data=date(2026, 10, 30),
        ).exists())

    def test_marcar_suspensao(self):
        resposta = self.client.post(
            reverse('projudi:marcar_dia'),
            {
                'data': '2026-11-03',
                'data_fim': '2026-11-05',
                'tipo': 'suspensao',
                'nome': 'Suspensão de teste',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.json()['ok'])
        self.assertTrue(SuspensaoPrazo.objects.filter(
            tenant=self.tenant,
            data_inicio=date(2026, 11, 3),
            data_fim=date(2026, 11, 5),
        ).exists())

    def test_remover_marcacao_feriado(self):
        resposta = self.client.post(
            reverse('projudi:marcar_dia'),
            {
                'data': '2026-10-30',
                'tipo': 'feriado',
                'nome': 'Feriado para remover',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        feriado = Feriado.objects.get(
            tenant=self.tenant, nome='Feriado para remover')
        resposta = self.client.post(
            reverse('projudi:remover_dia'),
            {'id': feriado.id, 'tipo': 'feriado'},
        )
        self.assertEqual(resposta.status_code, 200)
        feriado.refresh_from_db()
        self.assertFalse(feriado.is_active)
