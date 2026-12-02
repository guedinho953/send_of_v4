"""Testes das telas de modelos de certidão e RAGs de certidão."""

from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from accounts.models import Tenant
from processes.models import DocumentTemplate, Process, RAGExample
from projudi.management.commands.prazo_djen import Command


class CertidaoModelosTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant modelos', cnpj='66.666.666/0001-66')
        self.user = get_user_model().objects.create_user(
            email='teste-modelos@local', password='x', first_name='Teste',
            tenant=self.tenant,
        )
        self.client.force_login(self.user)
        cache.clear()
        self.processo = Process.objects.create(
            number='0000001-11.2026.8.05.0191',
            number_normalized='00000011120268050191',
            tenant=self.tenant,
        )
        self.modelo = DocumentTemplate.objects.create(
            name='Certidão de Teste',
            template_type='certidao',
            description='Modelo de teste',
            html_template='<p>Certifico {{ processo }}.</p>',
        )
        self.rag = RAGExample.objects.create(
            process=self.processo,
            tenant=self.tenant,
            despacho_ato='Mero expediente',
            despacho_observacao='Certifique-se a tempestividade.',
            tipo_certidao='impugnacao_embargos_execucao',
            active=True,
        )
        self.rag.suggested_templates.add(self.modelo)

    def test_lista_modelos(self):
        resposta = self.client.get(reverse('projudi:certidao_modelos'))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Certidão de Teste')
        self.assertContains(resposta, 'Novo modelo')

    def test_cria_modelo_vinculado_a_rag(self):
        resposta = self.client.post(
            reverse('projudi:certidao_modelo_novo'),
            {
                'name': 'Modelo vinculado',
                'description': 'Teste',
                'html_template': '<p>Certifico.</p>',
                'active': '1',
                'rag_ids': [str(self.rag.pk)],
            },
        )
        self.assertEqual(resposta.status_code, 302)
        modelo = DocumentTemplate.objects.get(name='Modelo vinculado')
        self.assertIn(self.rag, modelo.rag_examples.all())

    def test_preview_modelo(self):
        resposta = self.client.get(reverse(
            'projudi:certidao_modelo_preview', args=[self.modelo.pk]))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Certifico')
        self.assertContains(resposta, '0000000-00.0000.8.05.0191')

    @patch('projudi.arquivo_texto.escrever_certidao')
    def test_certidao_renderiza_peticao_e_datas(self, escrever):
        modelo = DocumentTemplate.objects.create(
            name='Modelo com petição',
            template_type='certidao',
            html_template=(
                '<p>{% if peticao %}Petição evento nº {{ peticao }} / '
                '{% endif %}intimação {{ evento_intimacao }} / '
                '{{ data_intimacao }} / {{ ultimo_dia }} / '
                '{{ data_decurso }} / {{ prazo_dias }}.</p>'
            ),
            active=True,
        )
        res = SimpleNamespace(
            prazo_dias=10,
            data_disponibilizacao=date(2026, 12, 5),
            data_publicacao=date(2026, 12, 7),
            data_inicio_contagem=date(2026, 12, 9),
            ultimo_dia=date(2026, 12, 14),
            data_decurso=date(2026, 12, 15),
        )
        options = {
            'processo': '0000001-11.2026.8.05.0191',
            'parte': '',
            'servidor': 'SERVIDOR',
            'servidor_cargo': 'Cargo',
            'evento_origem': '10',
            'evento_intimacao': '11',
            'evento_recurso': '77',
            'evento_peticao': '77',
            'template_id': modelo.pk,
            'saida': '',
            'tipo': 'contrarrazoes_inominado',
        }
        Command()._gerar_html(
            res,
            protocolo=None,
            options=options,
            info={'transito': False, 'label': 'Contrarrazões'},
            texto_certidao='Texto da certidão.',
        )
        pagina = escrever.call_args.args[1]
        self.assertIn('Petição evento nº 77', pagina)
        self.assertIn('intimação 11', pagina)
        self.assertIn('05/12/2026', pagina)
        self.assertIn('14/12/2026', pagina)
        self.assertIn('15/12/2026', pagina)
        self.assertIn('10', pagina)

        escrever.reset_mock()
        options['evento_peticao'] = ''
        Command()._gerar_html(
            res,
            protocolo=None,
            options=options,
            info={'transito': False, 'label': 'Contrarrazões'},
            texto_certidao='Texto da certidão.',
        )
        pagina_sem = escrever.call_args.args[1]
        self.assertNotIn('Petição evento nº', pagina_sem)
        self.assertIn('intimação 11', pagina_sem)

    def test_cria_rag_somente_observacao_sem_modelo(self):
        resposta = self.client.post(
            reverse('projudi:rag_certidao_nova'),
            {
                'processo': '0000004-44.2026.8.05.0191',
                'ato': 'DESPACHO',
                'texto_despacho': 'DESPACHO Intime-se.',
                'tipo_certidao': 'impugnacao_embargos_execucao',
                'modo_saida': 'observacao_11383',
                'observacao_tempestiva': 'Certifico a tempestividade.',
                'observacao_intempestiva': 'Certifico a intempestividade.',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        rag = RAGExample.objects.get(
            process__number='0000004-44.2026.8.05.0191')
        self.assertEqual(rag.modo_saida, 'observacao_11383')
        self.assertEqual(
            rag.observacao_tempestiva, 'Certifico a tempestividade.')
        self.assertFalse(rag.suggested_templates.exists())

    @patch('projudi.services.ProjudiService._get_session_from_cookies',
           return_value=(object(), {}))
    @patch('processes.movimentacoes_service.buscar_cumprimentos_similares')
    @patch('projudi.certidao_sugestao._texto_documento',
           return_value='DESPACHO. Verificar resultado da pesquisa CNP.')
    def test_rag_vazia_bloqueia_execucao(
            self, _texto, buscar, _sessao):
        from projudi.certidao_sugestao import sugerir_certidao

        bloqueio = RAGExample.objects.create(
            process=self.processo,
            tenant=self.tenant,
            despacho_ato='SEM MOVIMENTAÇÃO - VERIFICAR RESULTADO CNP',
            despacho_observacao='Não executar nada neste caso.',
            tipo_certidao='',
            sequencia_cumprimento=[],
            active=True,
        )
        buscar.return_value = [{
            'id': bloqueio.id,
            'jaccard': 1.0,
            'excesso': 0,
            'similaridade': 10,
        }]
        dados = sugerir_certidao(
            self.user, self.processo.number, 'https://projudi/doc.pdf')
        self.assertTrue(dados['bloqueado'])
        self.assertEqual(dados['rag_id'], bloqueio.id)
        self.assertEqual(dados['tipo_certidao'], '')
        self.assertIn('NÃO EXECUTAR', dados['mensagem'])
        self.assertIsNone(dados['template_id'])

    def test_rag_vazia_e_reconhecida_como_bloqueio(self):
        from processes.rag_movimentacao import rag_e_bloqueio

        vazia = RAGExample.objects.create(
            process=self.processo,
            tenant=self.tenant,
            despacho_ato='SEM MOVIMENTAÇÃO',
            tipo_certidao='',
            sequencia_cumprimento=[],
            active=True,
        )
        self.assertTrue(rag_e_bloqueio(vazia))
        self.assertFalse(rag_e_bloqueio(self.rag))

    @patch('processes.movimentacoes_service.buscar_cumprimentos_similares')
    @patch('projudi.certidao_sugestao._texto_documento')
    @patch('projudi.services.ProjudiService')
    def test_sugestao_prefere_rag_do_mesmo_processo(
            self, projudi_service, texto_documento, buscar):
        from processes.models import Process, RAGExample
        from projudi.certidao_sugestao import sugerir_certidao

        projudi_service.return_value._get_session_from_cookies.return_value = (
            object(), {})
        texto_documento.return_value = (
            'DESPACHO Certifique-se o decurso do prazo de 5 dias.')
        outro_processo = Process.objects.create(
            number='0009999-99.2026.8.05.0191',
            number_normalized='00099999920268050191',
            tenant=self.tenant,
        )
        outra = RAGExample.objects.create(
            process=outro_processo,
            tenant=self.tenant,
            despacho_ato='DESPACHO',
            despacho_observacao='Certifique-se o decurso do prazo.',
            tipo_certidao='decurso_manifestacao_adjudicacao',
            active=True,
        )
        buscar.return_value = [
            {'id': outra.id, 'jaccard': 0.8, 'excesso': 0,
             'similaridade': 9},
            {'id': self.rag.id, 'jaccard': 0.8, 'excesso': 0,
             'similaridade': 9},
        ]
        resultado = sugerir_certidao(
            self.user, self.processo.number, 'https://projudi/doc.pdf')
        self.assertEqual(resultado['rag_id'], self.rag.id)
        self.assertEqual(
            resultado['tipo_certidao'],
            'impugnacao_embargos_execucao',
        )

    def test_lista_rags_de_certidao(self):
        resposta = self.client.get(reverse('projudi:rag_certidoes'))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'RAGs de Certidão')
        self.assertContains(resposta, '#%d' % self.rag.pk)
        self.assertContains(resposta, 'Impugnação/Embargos à Execução')

    def test_formulario_rag_de_certidao(self):
        resposta = self.client.get(reverse('projudi:rag_certidao_nova'))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Nova RAG de Certidão')
        self.assertContains(resposta, 'Texto da certidão')
        self.assertContains(resposta, '{{ prazo_dias }}')
        self.assertContains(resposta, '{{ data_decurso }}')

    def test_rag_carrega_texto_de_modelo_existente(self):
        resposta = self.client.get(
            reverse('projudi:rag_certidao_nova')
            + f'?modelo_base={self.modelo.pk}')
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Certifico {{ processo }}.')
        self.assertContains(resposta, 'Certidão de Teste (cópia)')

    @patch('projudi.certidao_views._texto_do_evento')
    def test_cria_rag_por_processo_e_evento(self, texto_evento):
        from datetime import date
        texto_evento.return_value = (
            'DESPACHO Certifique-se a tempestividade.', date(2026, 11, 28))

        resposta = self.client.post(
            reverse('projudi:rag_certidao_nova'),
            {
                'processo': '0000003-33.2026.8.05.0191',
                'evento_despacho': '28',
                'ato': 'DESPACHO',
                'tipo_certidao': 'impugnacao_embargos_execucao',
                'texto_certidao': '<p>Certifico.</p>',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        rag = RAGExample.objects.get(
            process__number='0000003-33.2026.8.05.0191')
        self.assertEqual(rag.evento_despacho, '28')
        self.assertIn('Certifique-se a tempestividade', rag.despacho_observacao)
        self.assertEqual(rag.despacho_data, '28/11/2026')

    def test_carregar_modelo_nao_perde_processo_e_evento(self):
        resposta = self.client.post(
            reverse('projudi:rag_certidao_nova'),
            {
                'acao': 'carregar_modelo',
                'processo': '0000009-99.2026.8.05.0191',
                'evento_despacho': '102',
                'modelo_base': str(self.modelo.pk),
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, '0000009-99.2026.8.05.0191')
        self.assertContains(resposta, 'value="102"')
        self.assertContains(resposta, 'Certifico {{ processo }}.')

    def test_rag_carrega_dados_de_rag_existente(self):
        resposta = self.client.get(
            reverse('projudi:rag_certidao_nova')
            + f'?rag_base={self.rag.pk}')
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(
            resposta, self.processo.number)
        self.assertContains(
            resposta, 'Certifico {{ processo }}.')
        self.assertContains(
            resposta, 'Impugnação/Embargos à Execução')

    def test_cria_rag_e_modelo_de_certidao(self):
        resposta = self.client.post(
            reverse('projudi:rag_certidao_nova'),
            {
                'processo': '0000002-22.2026.8.05.0191',
                'ato': 'DESPACHO',
                'texto_despacho': 'DESPACHO Certifique-se a tempestividade.',
                'tipo_certidao': 'impugnacao_embargos_execucao',
                'prazo_dias': '7',
                'nome_modelo': 'Modelo criado pela tela',
                'texto_certidao': (
                    '<p>Certifico {{ processo }} para {{ parte }}.</p>'),
                'fluxo_juntar': 'on',
                'fluxo_intimar': 'on',
                'fluxo_mp': 'on',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        rag = RAGExample.objects.get(
            process__number='0000002-22.2026.8.05.0191')
        self.assertEqual(rag.acoes_fluxo, ['juntar', 'intimar', 'mp'])
        self.assertEqual(rag.prazo_dias, 7)
        modelo = rag.suggested_templates.get(
            name='Modelo criado pela tela')
        self.assertEqual(modelo.template_type, 'certidao')


class AssinanteCargoTest(TestCase):
    def test_cargo_pode_ser_escolhido_separadamente(self):
        from projudi.assinantes_certidao import resolver_assinante

        nome, cargo = resolver_assinante(
            'mauro', '', 'Secretário em Substituição')
        self.assertEqual(nome, 'MAURO EMÍLIO VIANA DA SILVA MOREIRA')
        self.assertEqual(cargo, 'Secretário em Substituição')

    def test_sem_cargo_usa_o_padrao_do_assinante(self):
        from projudi.assinantes_certidao import resolver_assinante

        nome, cargo = resolver_assinante('ivan', '', '')
        self.assertEqual(nome, 'IVAN GUEDES DA SILVA')
        self.assertEqual(cargo, 'Secretário em Substituição')
