"""Testes do botão de movimentações simples em Cumprimentos."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.http import HttpResponseRedirect
from django.test import TestCase
from django.urls import reverse


class CumprimentoMovimentacaoSimplesTest(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email='teste-cumprimento-simples@local',
            password='x',
            first_name='Teste',
        )
        self.client.force_login(self.user)

    @patch('projudi.mandado_views.RastrearExpedirView._executar_script')
    def test_botao_roda_somente_movimentacoes_simples(self, executar):
        executar.return_value = HttpResponseRedirect(
            reverse('projudi:cumprimento_dashboard'))
        resposta = self.client.post(
            reverse('projudi:rastrear_movimentacoes_simples'))
        self.assertEqual(resposta.status_code, 302)
        executar.assert_called_once()
        self.assertEqual(
            executar.call_args.args[2], ['--mov-simples-only'])
