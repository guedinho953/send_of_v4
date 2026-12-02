"""Testes do analisar RAG: cache e RAG de bloqueio."""

from types import SimpleNamespace
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase

from accounts.models import Tenant
from processes.models import Process, RAGExample
from projudi.certidao_sugestao import (
    _chave_cache_sugestao, sugerir_certidao, sugestao_em_cache,
)


class AnalisarRagTest(TestCase):
    def setUp(self):
        cache.clear()
        self.user = SimpleNamespace(pk=1)
        self.tenant = Tenant.objects.create(
            name='Tenant analisar RAG',
            cnpj='55.555.555/0001-55',
        )
        self.processo = Process.objects.create(
            number='0000001-11.2026.8.05.0191',
            number_normalized='00000011120268050191',
            tenant=self.tenant,
        )
        self.bloqueio = RAGExample.objects.create(
            process=self.processo,
            tenant=self.tenant,
            despacho_ato='SEM MOVIMENTAÇÃO - NÃO EXECUTAR',
            despacho_observacao='Não executar nada neste caso.',
            tipo_certidao='',
            sequencia_cumprimento=[],
            active=True,
        )

    def test_cache_de_sugestao(self):
        chave = _chave_cache_sugestao(
            self.user, '0000001-11.2026.8.05.0191',
            'https://projudi/documento',
        )
        cache.set(chave, {'rag_id': 10, 'bloqueado': False}, 30)
        self.assertEqual(
            sugestao_em_cache(
                self.user, '0000001-11.2026.8.05.0191',
                'https://projudi/documento',
            ),
            {'rag_id': 10, 'bloqueado': False},
        )

    @patch('projudi.services.ProjudiService.list_movimentacoes')
    def test_lista_de_movimentacoes_usa_cache(self, listar):
        from django.contrib.auth import get_user_model
        from django.urls import reverse

        user = get_user_model().objects.create_user(
            email='cache-movs@local', password='x', first_name='Cache')
        self.client.force_login(user)
        listar.return_value = [{
            'processo': '0000001-11.2026.8.05.0191',
            'tipo': 'Mero expediente',
            'data': '02/12/2026',
            'link_processo': 'https://projudi/processo',
            'link_documento': 'https://projudi/documento',
        }]
        self.client.get(reverse('projudi:movimentacoes'))
        self.client.get(reverse('projudi:movimentacoes'))
        self.assertEqual(listar.call_count, 1)

    @patch('projudi.services.ProjudiService._get_session_from_cookies',
           return_value=(object(), {}))
    @patch('projudi.certidao_sugestao._texto_documento',
           return_value=(
               'DESPACHO. Verificar resultado da pesquisa CNP. '
               'Não executar nada neste caso.'))
    @patch('processes.movimentacoes_service.buscar_cumprimentos_similares')
    def test_rag_vazia_bloqueia(self, buscar, _texto, _sessao):
        buscar.return_value = [{
            'id': self.bloqueio.id,
            'jaccard': 1.0,
            'excesso': 0,
            'similaridade': 10,
        }]
        dados = sugerir_certidao(
            self.user,
            self.processo.number,
            'https://projudi/documento',
        )
        self.assertTrue(dados['bloqueado'])
        self.assertEqual(dados['rag_id'], self.bloqueio.id)
        self.assertEqual(dados['modo_saida'], 'bloqueio')
        self.assertIn('NÃO EXECUTAR', dados['mensagem'])
