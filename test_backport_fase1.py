"""Testes da Fase 1 do backport: normalização de RAG e parecer DEPOL."""

from types import SimpleNamespace

from django.contrib import admin
from django.test import TestCase

from accounts.models import Tenant
from processes.admin import RAGExampleAdmin
from processes.models import Process, RAGExample
from expedir_oficios_por_tipo import _limpar_parecer_mp


class RAGNormalizacaoTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant fase 1', cnpj='11.111.111/0001-11')
        self.processo = Process.objects.create(
            number='0000001-11.2026.8.05.0191',
            number_normalized='00000011120268050191',
            tenant=self.tenant,
        )

    def test_salva_sequencia_string_como_lista(self):
        rag = RAGExample.objects.create(
            process=self.processo,
            tenant=self.tenant,
            despacho_ato='Teste',
            sequencia_cumprimento=(
                '[{"tipo": "movimentacao", "observacao": "ok"}]'),
            intimacoes=None,
            acoes_fluxo=None,
        )
        rag.refresh_from_db()
        self.assertEqual(
            rag.sequencia_cumprimento,
            [{'tipo': 'movimentacao', 'observacao': 'ok'}])
        self.assertEqual(rag.intimacoes, [])
        self.assertEqual(rag.acoes_fluxo, [])

    def test_salva_sequencia_string_invalida_como_lista_vazia(self):
        rag = RAGExample.objects.create(
            process=self.processo,
            tenant=self.tenant,
            despacho_ato='Teste inválido',
            sequencia_cumprimento='não é json',
        )
        rag.refresh_from_db()
        self.assertEqual(rag.sequencia_cumprimento, [])

    def test_admin_resumo_aceita_string(self):
        model_admin = RAGExampleAdmin(RAGExample, admin.site)
        obj = SimpleNamespace(
            sequencia_cumprimento='[{"tipo": "intimacao_eletronica"}]')
        self.assertIn('1 passo', model_admin.resumo_sequencia(obj))
        self.assertIn('intimacao_eletronica',
                      model_admin.resumo_sequencia(obj))


class ParecerDepolTest(TestCase):
    def test_preserva_paragrafos_e_remove_assinatura(self):
        texto = (
            'PARECER DO MINISTÉRIO PÚBLICO\n\n'
            '1. Diligência um.\n'
            '2. Diligência dois.\n\n'
            'Paulo Afonso, 30 de novembro de 2026.\n'
            'Assinado eletronicamente por FULANO\n'
            'Código de validação: 123'
        )
        limpo = _limpar_parecer_mp(texto)
        self.assertIn('PARECER DO MINISTÉRIO PÚBLICO', limpo)
        self.assertIn('1. Diligência um.\n2. Diligência dois.', limpo)
        self.assertNotIn('Assinado eletronicamente', limpo)
        self.assertNotIn('Código de validação', limpo)
        self.assertIn('\n\n', limpo)
