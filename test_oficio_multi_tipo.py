"""Testes da expedição de ofícios com seleção múltipla de tipos."""

from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class OficioMultiTipoTest(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email='teste-oficio-multi@local',
            password='x',
            first_name='Teste',
        )
        self.client.force_login(self.user)
        self.url = reverse('projudi:oficio_expedir_por_tipo')

    @staticmethod
    def _resultado(returncode=0, stdout='', stderr=''):
        return Mock(returncode=returncode, stdout=stdout, stderr=stderr)

    def test_dashboard_mostra_selecao_multipla(self):
        resposta = self.client.get(reverse('projudi:oficio_dashboard'))

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Expedir selecionados')
        self.assertContains(resposta, 'name="tipos"', count=6)

    @patch('subprocess.run')
    def test_divide_limite_total_entre_tipos(self, run):
        run.return_value = self._resultado()

        resposta = self.client.post(self.url, {
            'tipos': ['CIAP', 'RPV'],
            'limite': '20',
            'assinante': 'ivan',
        })

        self.assertEqual(resposta.status_code, 302)
        self.assertEqual(run.call_count, 2)
        chamadas = [c.args[0] for c in run.call_args_list]
        self.assertEqual(
            [c[c.index('--tipo') + 1] for c in chamadas],
            ['CIAP', 'RPV'],
        )
        self.assertEqual(
            [c[c.index('--limite') + 1] for c in chamadas],
            ['10', '10'],
        )

    @patch('subprocess.run')
    def test_todos_executa_uma_vez_sem_tipo(self, run):
        run.return_value = self._resultado()

        resposta = self.client.post(self.url, {
            'tipos': ['__todos__'],
            'limite': '20',
        })

        self.assertEqual(resposta.status_code, 302)
        self.assertEqual(run.call_count, 1)
        cmd = run.call_args.args[0]
        self.assertNotIn('--tipo', cmd)
        self.assertEqual(cmd[cmd.index('--limite') + 1], '20')

    @patch('subprocess.run')
    def test_tipo_outro_entra_na_selecao(self, run):
        run.return_value = self._resultado()

        self.client.post(self.url, {
            'tipos': ['CIAP'],
            'tipo_outro': 'Ofício comum',
            'limite': '10',
        })

        self.assertEqual(run.call_count, 2)
        tipos = [
            c.args[0][c.args[0].index('--tipo') + 1]
            for c in run.call_args_list
        ]
        self.assertEqual(tipos, ['CIAP', 'Ofício comum'])

    @patch('subprocess.run')
    def test_sem_tipo_nao_executa(self, run):
        resposta = self.client.post(self.url, {'limite': '20'})

        self.assertEqual(resposta.status_code, 302)
        run.assert_not_called()

    @patch('subprocess.run')
    def test_limite_menor_que_tipos_nao_executa(self, run):
        resposta = self.client.post(self.url, {
            'tipos': ['CIAP', 'RPV', 'DEPOL'],
            'limite': '2',
        })

        self.assertEqual(resposta.status_code, 302)
        run.assert_not_called()

    @patch('subprocess.run')
    def test_erro_em_um_tipo_nao_impede_os_demais(self, run):
        run.side_effect = [
            self._resultado(returncode=0),
            self._resultado(returncode=2, stderr='falha'),
        ]

        self.client.post(self.url, {
            'tipos': ['CIAP', 'RPV'],
            'limite': '3',
        })

        self.assertEqual(run.call_count, 2)
        self.assertEqual(
            [c.args[0][c.args[0].index('--limite') + 1]
             for c in run.call_args_list],
            ['2', '1'],
        )

    @patch('subprocess.run')
    def test_sessao_expirada_interrompe(self, run):
        run.return_value = self._resultado(stdout='SESSAO_EXPIRADA')

        self.client.post(self.url, {
            'tipos': ['CIAP', 'RPV'],
            'limite': '20',
        })

        self.assertEqual(run.call_count, 1)
