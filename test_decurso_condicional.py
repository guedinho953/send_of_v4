"""Testes do passo condicional de decurso (RAG de liminar)."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from accounts.models import Tenant
from expedir_rapido import _executar_condicao_decurso, _render_obs_decurso


class RenderObsDecursoTest(TestCase):
    def test_preenche_datas(self):
        texto = _render_obs_decurso(
            'Aguarde-se. Início {data_inicio}; último {ultimo_dia}; '
            'decurso {data_decurso}; {prazo_dias} dias.',
            {
                'data_inicio_contagem': '2026-12-01',
                'ultimo_dia': '2026-12-05',
                'data_decurso': '2026-12-06',
                'prazo_dias': 5,
            },
        )
        self.assertIn('Início 01/12/2026', texto)
        self.assertIn('último 05/12/2026', texto)
        self.assertIn('decurso 06/12/2026', texto)
        self.assertIn('5 dias', texto)


class CondicaoDecursoTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant decurso', cnpj='22.222.222/0001-22')
        self.user = get_user_model().objects.create_user(
            email='teste-decurso@local', password='x',
            first_name='Teste', tenant=self.tenant)

    def _step(self):
        return {
            'tipo': 'condicao_decurso',
            'polo_prazo': 'reu',
            'observacao': 'Aguarde-se. Último {ultimo_dia}; '
                          'decurso {data_decurso}.',
        }

    @patch('projudi.cumprimento_service.CumprimentoService'
           '.gerar_observacao_prazo')
    def test_dentro_do_prazo_registra_observacao_e_para(self, gerar):
        def fake(record):
            record.prazo_info = {
                'ultimo_dia': '2026-12-05',
                'data_decurso': '2026-12-06',
                'data_inicio_contagem': '2026-12-01',
                'prazo_dias': 5,
            }
            record.observacao_prazo = 'prazo em curso'
            return {'decurso_pendente': True, 'registrar_obs': True,
                    'status': 'pendente'}

        gerar.side_effect = fake
        with patch('projudi.movimentacao_service.MovimentacaoService') as ms:
            ms.return_value.importar.return_value = Mock(id=1)
            ms.return_value.executar.return_value = True
            res = _executar_condicao_decurso(
                self._step(), {}, '0003626-16.2026.8.05.0191',
                'texto', self.user, None)

        self.assertTrue(res['abortado'])
        self.assertTrue(res['obs_registrada'])
        chamada = ms.return_value.importar.call_args.kwargs
        self.assertIn('05/12/2026', chamada['observacao'])
        self.assertIn('06/12/2026', chamada['observacao'])

    @patch('projudi.cumprimento_service.CumprimentoService'
           '.gerar_observacao_prazo')
    def test_depois_do_decurso_segue_para_intimacao(self, gerar):
        gerar.return_value = {'decurso_pendente': False, 'status': 'ok'}
        res = _executar_condicao_decurso(
            self._step(), {}, '0003626-16.2026.8.05.0191',
            'texto', self.user, None)
        self.assertFalse(res['abortado'])
        self.assertEqual(res['status'], 'ok')
