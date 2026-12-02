"""Testes da fila de petições com escolha manual da certidão/ação."""

from datetime import date
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from projudi.models import PrazoDjenRecord

FALSA = [{
    'processo': '0000001-11.2026.8.05.0191',
    'processo_url': 'https://projudi/processo',
    'data_envio': date(2026, 11, 25),
    'tipo': 'Juntada de Petição de Recurso Inominado',
    'tipo_sugerido_label': 'Recurso Inominado',
    'tipo_prazo_sugerido': 'inominado',
    'peticao': {'nome': 'recurso.pdf', 'url': 'https://projudi/recurso.pdf'},
    'preparo_docs': [],
}]


def resultado_decurso():
    return {
        'processo': '0000001-11.2026.8.05.0191',
        'url': 'https://projudi/processo',
        'executado': 'FULANO DE TAL',
        'parte_papel': 'PROMOVIDO',
        'evento_despacho': '10',
        'despacho_auto': False,
        'despacho_trecho': 'pagamento em 15 dias',
        'evento_intimacao': '11',
        'data_intimacao': date(2026, 12, 2),
        'data_inicio': date(2026, 12, 4),
        'ultimo_dia': date(2026, 12, 24),
        'data_decurso': date(2026, 12, 25),
        'meio': 'eletronico',
        'meio_label': 'DJEN / domicílio eletrônico',
        'dias': 15,
        'decorrido': True,
        'prazo_info': {
            'data_publicacao': '2026-12-03',
            'ultimo_dia': '2026-12-24',
            'data_decurso': '2026-12-25',
        },
    }


class PeticaoFilaViewsTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(
            email='teste-fila-peticoes@local',
            password='x',
            first_name='Teste',
        )
        self.client.force_login(self.user)
        cache.clear()

    @patch('projudi.peticoes_views.carregar_fila', return_value=FALSA)
    def test_fila_lista_peticoes(self, _carregar):
        resposta = self.client.get(reverse('projudi:certidao_peticoes_fila'))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, '0000001-11.2026.8.05.0191')
        self.assertContains(resposta, 'Recurso Inominado')
        self.assertContains(resposta, 'Impugnação/Embargos à Execução')
        self.assertContains(resposta, 'Segurança do juízo')

    @patch('projudi.peticoes_views.carregar_fila', return_value=FALSA)
    def test_fila_peticoes_usa_cache_e_refresh_forca(self, carregar):
        primeira = self.client.get(reverse('projudi:certidao_peticoes_fila'))
        segunda = self.client.get(reverse('projudi:certidao_peticoes_fila'))
        self.assertEqual(carregar.call_count, 1)
        self.assertContains(segunda, 'Fila carregada do cache')
        self.assertContains(primeira, 'Fila consultada no Projudi')

        self.client.get(
            reverse('projudi:certidao_peticoes_fila') + '?refresh=1')
        self.assertEqual(carregar.call_count, 2)

    def test_extrai_processo_quando_link_vem_sem_texto(self):
        from bs4 import BeautifulSoup

        from projudi.services import ProjudiService

        html = (
            '<table><tr>'
            '<td>27/11/2026</td>'
            '<td align="center">Despacho</td>'
            '<td><a href="DadosProcesso?numeroProcesso=123">'
            '<img src="processo.png"></a> '
            '0000001-11.2026.8.05.0191</td>'
            '<td><a href="DownloadArquivo?arquivo=1">documento</a></td>'
            '</tr></table>'
        )
        itens = ProjudiService._extrair_links_movimentacoes(
            BeautifulSoup(html, 'html.parser'))
        self.assertEqual(len(itens), 1)
        self.assertEqual(itens[0]['processo'], '0000001-11.2026.8.05.0191')
        self.assertIn('numeroProcesso=123', itens[0]['link_processo'])
        self.assertIn('DownloadArquivo', itens[0]['link_documento'])

    @patch('projudi.views.ProjudiService.list_movimentacoes')
    def test_pagina_unica_do_projudi_mostra_a_quantidade_recebida(
            self, listar):
        listar.return_value = [
            {
                'processo': f'000{i:04d}-11.2026.8.05.0191',
                'tipo': 'Mero expediente',
                'data': '02/12/2026',
                'link_processo': 'https://projudi/processo',
                'link_documento': 'https://projudi/despacho.pdf',
            }
            for i in range(3)
        ]
        resposta = self.client.get(reverse('projudi:movimentacoes'))
        self.assertEqual(len(resposta.context['movimentacoes']), 3)
        self.assertEqual(resposta.context['page_obj'].paginator.per_page, 3)

    @patch('projudi.views.ProjudiService.list_movimentacoes')
    def test_todas_pagina_28_por_pagina(self, listar):
        listar.return_value = [
            {
                'processo': f'000{i:04d}-11.2026.8.05.0191',
                'tipo': 'Mero expediente',
                'data': '02/12/2026',
                'link_processo': 'https://projudi/processo',
                'link_documento': 'https://projudi/despacho.pdf',
            }
            for i in range(30)
        ]
        url = reverse('projudi:movimentacoes')
        primeira = self.client.get(url + '?todas=1')
        self.assertEqual(len(primeira.context['movimentacoes']), 28)
        self.assertContains(primeira, '28 por página')

        segunda = self.client.get(url + '?todas=1&page=2')
        self.assertEqual(len(segunda.context['movimentacoes']), 2)
        self.assertEqual(listar.call_count, 1)

    @patch('projudi.views.ProjudiService.list_movimentacoes')
    def test_fila_movimentacoes_usa_cache_e_refresh_forca(self, listar):
        listar.return_value = [{
            'processo': '0000001-11.2026.8.05.0191',
            'tipo': 'Juntada de Petição',
            'data': '27/11/2026',
            'link_processo': 'https://projudi/processo',
            'link_documento': 'https://projudi/despacho.pdf',
        }]
        url = reverse('projudi:movimentacoes')
        primeira = self.client.get(url)
        segunda = self.client.get(url)
        self.assertEqual(listar.call_count, 1)
        self.assertContains(primeira, 'Lista consultada no Projudi')
        self.assertContains(segunda, 'Lista carregada do cache')

        self.client.get(url + '?refresh=1')
        self.assertEqual(listar.call_count, 2)

    @patch('projudi.peticoes_views.call_command')
    def test_gerar_inominado_chama_comando(self, comando):
        registro = PrazoDjenRecord.objects.create(
            processo='0000001-11.2026.8.05.0191',
            origem='peticao',
            tipo_prazo='inominado',
            prazo_dias=10,
        )
        resposta = self.client.post(
            reverse('projudi:certidao_peticoes_fila_gerar'),
            {
                'processo': '0000001-11.2026.8.05.0191',
                'processo_url': 'https://projudi/processo',
                'peticao_url': 'https://projudi/recurso.pdf',
                'peticao_documento': 'recurso.pdf',
                'data_envio': '25/11/2026',
                'tipo_prazo': 'inominado',
                'preparo': 'completo',
                'assinante': 'ivan',
                'acao': 'gerar',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        self.assertRedirects(
            resposta,
            reverse('projudi:certidao_detail', args=[registro.id]),
            fetch_redirect_response=False,
        )
        comando.assert_called_once()
        args, kwargs = comando.call_args
        self.assertEqual(args[0], 'certidao_inominado')
        self.assertEqual(kwargs['preparo'], 'completo')
        self.assertEqual(kwargs['data_protocolo'], '25/11/2026')
        self.assertEqual(kwargs['servidor_cargo'], 'Secretário em Substituição')

    @patch('projudi.peticoes_views.call_command')
    def test_inominado_sem_preparo_nao_gera(self, comando):
        resposta = self.client.post(
            reverse('projudi:certidao_peticoes_fila_gerar'),
            {
                'processo': '0000001-11.2026.8.05.0191',
                'data_envio': '25/11/2026',
                'tipo_prazo': 'inominado',
                'preparo': '',
                'acao': 'gerar',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        comando.assert_not_called()

    @patch('projudi.peticoes_views.localizar_intimacao_do_processo')
    @patch('projudi.peticoes_views.call_command')
    def test_contrarrazoes_localiza_intimacao_pelo_evento(
            self, comando, localizar):
        localizar.return_value = {
            'evento': '56',
            'data': date(2026, 12, 5),
            'meio': 'eletronico',
        }
        resposta = self.client.post(
            reverse('projudi:certidao_peticoes_fila_gerar'),
            {
                'processo': '0000001-11.2026.8.05.0191',
                'processo_url': 'https://projudi/processo',
                'data_envio': '10/12/2026',
                'tipo_prazo': 'contrarrazoes_inominado',
                'evento_origem': '55',
                'parte': 'FULANO DE TAL',
                'assinante': 'ivan',
                'acao': 'gerar',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        comando.assert_called_once()
        args, kwargs = comando.call_args
        self.assertEqual(args[0], 'prazo_djen')
        self.assertEqual(kwargs['disponibilizacao'], '05/12/2026')
        self.assertEqual(kwargs['evento_intimacao'], '56')
        self.assertEqual(kwargs['evento_recurso'], '55')
        self.assertEqual(kwargs['evento_peticao'], '55')
        self.assertEqual(kwargs['servidor_cargo'], 'Secretário em Substituição')
        localizar.assert_called_once()

    @patch('projudi.peticoes_views.localizar_intimacao_do_processo')
    @patch('projudi.peticoes_views.call_command')
    def test_contrarrazoes_prioriza_evento_da_peticao(
            self, comando, localizar):
        localizar.return_value = {
            'evento': '56',
            'data': date(2026, 12, 5),
            'meio': 'eletronico',
        }
        resposta = self.client.post(
            reverse('projudi:certidao_peticoes_fila_gerar'),
            {
                'processo': '0000001-11.2026.8.05.0191',
                'processo_url': 'https://projudi/processo',
                'data_envio': '10/12/2026',
                'tipo_prazo': 'contrarrazoes_inominado',
                'evento_origem': '55',
                'evento_peticao': '77',
                'parte': 'FULANO DE TAL',
                'assinante': 'ivan',
                'acao': 'gerar',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        comando.assert_called_once()
        _args, kwargs = comando.call_args
        self.assertEqual(kwargs['evento_recurso'], '77')
        self.assertEqual(kwargs['evento_peticao'], '77')

    @patch('projudi.peticoes_views.call_command')
    def test_impugnacao_embargos_passa_seguranca_e_evento(self, comando):
        registro = PrazoDjenRecord.objects.create(
            processo='0000001-11.2026.8.05.0191',
            origem='peticao',
            tipo_prazo='impugnacao_embargos_execucao',
            prazo_dias=15,
        )
        resposta = self.client.post(
            reverse('projudi:certidao_peticoes_fila_gerar'),
            {
                'processo': '0000001-11.2026.8.05.0191',
                'processo_url': 'https://projudi/processo',
                'data_envio': '10/12/2026',
                'tipo_prazo': 'impugnacao_embargos_execucao',
                'data_intimacao': '05/12/2026',
                'evento_impugnacao': '88',
                'seguranca_juizo': 'parcial',
                'parte': 'FULANO DE TAL',
                'acao': 'gerar',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        self.assertRedirects(
            resposta,
            reverse('projudi:certidao_detail', args=[registro.id]),
            fetch_redirect_response=False,
        )
        comando.assert_called_once()
        args, kwargs = comando.call_args
        self.assertEqual(args[0], 'prazo_djen')
        self.assertEqual(
            kwargs['tipo'], 'impugnacao_embargos_execucao')
        self.assertEqual(kwargs['disponibilizacao'], '05/12/2026')
        self.assertEqual(kwargs['protocolo'], '10/12/2026')
        self.assertEqual(kwargs['evento_recurso'], '88')
        self.assertEqual(kwargs['evento_peticao'], '88')
        self.assertEqual(kwargs['seguranca_juizo'], 'parcial')

    @patch('projudi.peticoes_views.call_command')
    def test_impugnacao_embargos_sem_seguranca_nao_gera(self, comando):
        resposta = self.client.post(
            reverse('projudi:certidao_peticoes_fila_gerar'),
            {
                'processo': '0000001-11.2026.8.05.0191',
                'data_envio': '10/12/2026',
                'tipo_prazo': 'impugnacao_embargos_execucao',
                'data_intimacao': '05/12/2026',
                'seguranca_juizo': '',
                'acao': 'gerar',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        comando.assert_not_called()

    @patch('projudi.peticoes_views.localizar_intimacao_do_processo',
           return_value=None)
    @patch('projudi.peticoes_views.call_command')
    def test_contrarrazoes_sem_intimacao_e_sem_data_nao_gera(
            self, comando, _localizar):
        resposta = self.client.post(
            reverse('projudi:certidao_peticoes_fila_gerar'),
            {
                'processo': '0000001-11.2026.8.05.0191',
                'processo_url': 'https://projudi/processo',
                'data_envio': '10/12/2026',
                'tipo_prazo': 'contrarrazoes_inominado',
                'evento_origem': '55',
                'acao': 'gerar',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        comando.assert_not_called()

    @patch('projudi.peticoes_views.call_command')
    def test_acao_nao_implementada_nao_gera(self, comando):
        resposta = self.client.post(
            reverse('projudi:certidao_peticoes_fila_gerar'),
            {
                'processo': '0000001-11.2026.8.05.0191',
                'data_envio': '25/11/2026',
                'tipo_prazo': 'inominado',
                'preparo': 'completo',
                'acao': 'juntar',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        comando.assert_not_called()

    @patch('projudi.peticoes_views.DecursoPagamentoService.analisar')
    def test_decurso_gera_na_propria_fila(self, analisar):
        analisar.return_value = resultado_decurso()
        resposta = self.client.post(
            reverse('projudi:certidao_peticoes_fila_gerar'),
            {
                'processo': '0000001-11.2026.8.05.0191',
                'processo_url': 'https://projudi/processo',
                'tipo_prazo': 'decurso_pagamento',
                'evento_despacho': '10',
                'executado': 'FULANO DE TAL',
                'assinante': 'ivan',
                'acao': 'gerar',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        registro = PrazoDjenRecord.objects.get(
            tipo_prazo='decurso_pagamento')
        self.addCleanup(
            lambda: Path(registro.certidao_path).unlink(missing_ok=True))
        self.assertRedirects(
            resposta,
            reverse('projudi:certidao_detail', args=[registro.id]),
            fetch_redirect_response=False,
        )
        self.assertEqual(registro.origem, 'movimentacao')
        self.assertEqual(registro.evento_origem, '10')
        self.assertEqual(registro.parte, 'FULANO DE TAL')
        analisar.assert_called_once()

    @patch('projudi.views.ProjudiService.list_movimentacoes')
    def test_fila_movimentacoes_mostra_formulario_de_geracao(self, listar):
        listar.return_value = [{
            'processo': '0000001-11.2026.8.05.0191',
            'tipo': 'Juntada de Petição',
            'data': '27/11/2026',
            'link_processo': 'https://projudi/processo',
            'link_documento': 'https://projudi/despacho.pdf',
        }]
        resposta = self.client.get(reverse('projudi:movimentacoes'))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(
            resposta,
            reverse('projudi:certidao_movimentacao_fila_gerar'),
        )
        self.assertContains(resposta, 'Gerar certidão daqui')
        self.assertContains(resposta, 'Só RAGs')
        self.assertContains(resposta, 'mostrar todas as certidões')
        self.assertContains(resposta, 'Gerar RAG')
        self.assertContains(resposta, 'Impugnação/Embargos à Execução')
        self.assertContains(resposta, 'Decurso de Pagamento Voluntário')
        self.assertContains(resposta, 'Processo')
        self.assertContains(resposta, 'Tipo')
        self.assertContains(resposta, 'Data')
        self.assertContains(resposta, 'Link')
        self.assertContains(resposta, 'Certidão sugerida (RAG)')
        self.assertContains(resposta, 'Similaridade')
        self.assertContains(resposta, 'Executável')
        self.assertContains(resposta, 'Certidão')
        self.assertContains(
            resposta, '0000001-11.2026.8.05.0191')

    @patch('projudi.peticoes_views.localizar_intimacao_do_processo')
    @patch('projudi.peticoes_views.call_command')
    def test_movimentacao_impugnacao_gera_com_origem_movimentacao(
            self, comando, localizar):
        localizar.return_value = {
            'evento': '31',
            'data': date(2026, 11, 2),
            'meio': 'eletronico',
        }
        registro = PrazoDjenRecord.objects.create(
            processo='0002156-47.2026.8.05.0191',
            origem='movimentacao',
            tipo_prazo='impugnacao_embargos_execucao',
            prazo_dias=15,
        )
        resposta = self.client.post(
            reverse('projudi:certidao_movimentacao_fila_gerar'),
            {
                'processo': '0002156-47.2026.8.05.0191',
                'processo_url': 'https://projudi/processo',
                'data_envio': '19/11/2026',
                'tipo_prazo': 'impugnacao_embargos_execucao',
                'evento_origem': '28',
                'evento_impugnacao': '32',
                'seguranca_juizo': 'parcial',
                'parte': 'BANCO MERCANTIL DO BRASIL SA',
                'tipo_localizador': '15286',
                'localizador': '1',
                'tipo_conclusao': '18',
                'juiz_conclusao': '41201',
                'prazo_dias': '7',
                'acao': 'gerar',
                'fluxo_juntar': 'on',
                'fluxo_intimar': 'on',
                'fluxo_localizador': 'on',
                'fluxo_contadoria': 'on',
                'fluxo_conclusao': 'on',
                'fluxo_mp': 'on',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        self.assertRedirects(
            resposta,
            reverse('projudi:certidao_detail', args=[registro.id]),
            fetch_redirect_response=False,
        )
        registro.refresh_from_db()
        self.assertEqual(
            registro.acoes_fluxo,
            ['juntar', 'intimar', 'localizador', 'contadoria',
             'conclusao', 'mp'],
        )
        comando.assert_called_once()
        args, kwargs = comando.call_args
        self.assertEqual(args[0], 'prazo_djen')
        self.assertEqual(kwargs['origem'], 'movimentacao')
        self.assertEqual(kwargs['disponibilizacao'], '02/11/2026')
        self.assertEqual(kwargs['protocolo'], '19/11/2026')
        self.assertEqual(kwargs['evento_recurso'], '32')
        self.assertEqual(kwargs['evento_origem'], '28')
        self.assertEqual(kwargs['seguranca_juizo'], 'parcial')
        self.assertEqual(kwargs['tipo_localizador'], '15286')
        self.assertEqual(kwargs['localizador'], '1')
        self.assertEqual(kwargs['prazo'], 7)

    def test_filtro_rag_movimentacao_simples(self):
        from processes.rag_movimentacao import (
            sequencia_movimentacao_simples,
        )

        self.assertTrue(sequencia_movimentacao_simples([{
            'tipo': 'movimentacao',
            'observacao': 'Certifique-se o decurso.',
            'codigo_mov': '581',
        }]))
        self.assertTrue(sequencia_movimentacao_simples([{
            'tipo': 'localizar',
            'codigo_mov': '581',
            'tipo_localizador': '22614',
            'localizador': '1',
        }]))
        self.assertFalse(sequencia_movimentacao_simples([{
            'tipo': 'mandado', 'template_id': 9,
        }]))
        self.assertFalse(sequencia_movimentacao_simples([{
            'tipo': 'movimentacao', 'fallback_ar': True,
        }]))
        intima = [{
            'tipo': 'intimacao_eletronica',
            'polo': 'res',
            'codigo_mov': '581',
        }]
        self.assertFalse(sequencia_movimentacao_simples(intima))
        self.assertTrue(sequencia_movimentacao_simples(
            intima, incluir_intimacao=True))

    def test_intimacao_eletronica_avalia_polo_destinatario(self):
        from processes.management.commands.importar_rags_movimentacao import (
            _intimacoes_alvo_eletronicas,
        )

        partes = [
            {
                'name': 'AUTOR SEM EMAIL', 'role': 'autor',
                'receives_email_intimation': 0,
                'has_domicilio_cnj': 0, 'has_lawyer': 0,
            },
            {
                'name': 'REU ELETRONICO', 'role': 'reu',
                'receives_email_intimation': 1,
                'has_domicilio_cnj': 1, 'has_lawyer': 1,
            },
        ]
        self.assertTrue(_intimacoes_alvo_eletronicas(
            [{'tipo': 'intimacao_eletronica', 'polo': 'res'}], partes))
        self.assertFalse(_intimacoes_alvo_eletronicas(
            [{'tipo': 'intimacao_eletronica', 'polo': 'autores'}], partes))
        self.assertTrue(_intimacoes_alvo_eletronicas(
            [{'tipo': 'intimacao_eletronica',
              'parte': 'REU ELETRONICO'}], partes))

    def test_limpar_texto_despacho_remove_cabecalho_e_assinatura(self):
        from projudi.certidao_sugestao import limpar_texto_despacho

        texto = (
            'PODER JUDICIÁRIO DO ESTADO DA BAHIA 2ª VARA ... '
            'DESPACHO Existindo comando judicial a ser executado, '
            'intimem-se as partes. Paulo Afonso-BA, data da assinatura '
            'eletrônica. MARTINHO FERRAZ DA NOBREGA JUNIOR JUIZ DE '
            'DIREITO Documento Assinado Eletronicamente Código de '
            'validação do documento: abc123.'
        )
        limpo = limpar_texto_despacho(texto)
        self.assertTrue(limpo.startswith('DESPACHO Existindo comando judicial'))
        self.assertNotIn('PODER JUDICIÁRIO', limpo)
        self.assertNotIn('MARTINHO', limpo)
        self.assertNotIn('Documento Assinado', limpo)
        self.assertIn('intimem-se as partes', limpo)

    @patch('projudi.services.ProjudiService._get_session_from_cookies',
           return_value=(object(), {}))
    @patch('projudi.certidao_sugestao._texto_documento', return_value=(
        'Certifique-se a tempestividade dos embargos à execução e a '
        'segurança do Juízo.'))
    def test_criar_rag_a_partir_da_movimentacao(self, _texto, _sessao):
        from accounts.models import Tenant
        from processes.models import RAGExample

        tenant = Tenant.objects.create(
            name='Tenant RAG movimento', cnpj='88.888.888/0001-88')
        self.user.tenant = tenant
        self.user.save(update_fields=['tenant'])

        resposta = self.client.post(
            reverse('projudi:movimentacao_criar_rag'),
            {
                'processo': '0000001-11.2026.8.05.0191',
                'tipo': 'Mero expediente',
                'data': '28/11/2026',
                'link_processo': 'https://projudi/processo',
                'link_documento': 'https://projudi/despacho.pdf',
                'texto_movimentacao': 'Mero expediente 28/11/2026',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        rag = RAGExample.objects.get(
            despacho_ato='Mero expediente')
        self.assertEqual(
            rag.tipo_certidao, 'impugnacao_embargos_execucao')
        self.assertIn('Certifique-se', rag.despacho_observacao)

    @patch('projudi.services.ProjudiService._get_session_from_cookies',
           return_value=(object(), {}))
    @patch('projudi.certidao_sugestao._texto_documento', return_value=(
        'DESPACHO Intimem-se as partes para manifestação no prazo legal.'))
    def test_criar_rag_movimentacao_com_base(self, _texto, _sessao):
        from accounts.models import Tenant
        from processes.models import Process, RAGExample

        tenant = Tenant.objects.create(
            name='Tenant RAG base movimento',
            cnpj='55.555.555/0001-55')
        process = Process.objects.create(
            number='0000555-55.2026.8.05.0191',
            number_normalized='00005555520268050191',
            tenant=tenant,
            status='analyzing',
        )
        base = RAGExample.objects.create(
            process=process,
            tenant=tenant,
            despacho_ato='Despacho antigo',
            despacho_observacao='Texto antigo da RAG base.',
            sequencia_cumprimento=[{
                'tipo': 'movimentacao',
                'observacao': 'Certifique-se o decurso.',
                'codigo_mov': '581',
            }],
            active=True,
        )
        self.user.tenant = tenant
        self.user.save(update_fields=['tenant'])
        resposta = self.client.post(
            reverse('projudi:movimentacao_criar_rag'),
            {
                'processo': process.number,
                'tipo': 'Mero expediente',
                'data': '28/11/2026',
                'link_documento': 'https://projudi/despacho.pdf',
                'texto_movimentacao': 'Mero expediente 28/11/2026',
                'modo': 'movimentacao',
                'rag_base_id': str(base.id),
            },
        )
        self.assertEqual(resposta.status_code, 302)
        nova = RAGExample.objects.exclude(id=base.id).get(
            process=process)
        self.assertEqual(nova.tipo_certidao, '')
        self.assertEqual(
            nova.sequencia_cumprimento, base.sequencia_cumprimento)
        self.assertEqual(nova.suggested_templates.count(), 0)
        self.assertIn('Intimem-se', nova.despacho_observacao)

    @patch('projudi.services.ProjudiService._get_session_from_cookies',
           return_value=(object(), {}))
    @patch('projudi.certidao_sugestao._texto_documento', return_value=(
        'Certifique-se a inexistência de custas da execução.'))
    def test_criar_rag_sem_tenant_usa_tenant_padrao(self, _texto, _sessao):
        from accounts.models import Tenant
        from processes.models import RAGExample

        tenant = Tenant.objects.create(
            name='Tenant padrão RAG', cnpj='77.777.777/0001-77')
        resposta = self.client.post(
            reverse('projudi:movimentacao_criar_rag'),
            {
                'processo': '0001224-59.2026.8.05.0191',
                'tipo': 'Mero expediente',
                'data': '28/11/2026',
                'link_documento': 'https://projudi/despacho.pdf',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        rag = RAGExample.objects.get(
            process__number='0001224-59.2026.8.05.0191')
        self.assertEqual(rag.tenant_id, tenant.id)

    @patch('projudi.peticoes_views.DecursoPagamentoService.analisar')
    def test_decurso_nao_gera_antes_do_prazo(self, analisar):
        resultado = resultado_decurso()
        resultado['decorrido'] = False
        analisar.return_value = resultado
        resposta = self.client.post(
            reverse('projudi:certidao_peticoes_fila_gerar'),
            {
                'processo': '0000001-11.2026.8.05.0191',
                'tipo_prazo': 'decurso_pagamento',
                'evento_despacho': '',
                'executado': '',
                'assinante': 'ivan',
                'acao': 'gerar',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        self.assertFalse(
            PrazoDjenRecord.objects.filter(
                tipo_prazo='decurso_pagamento').exists())

    @patch('projudi.movimentacao_service.MovimentacaoService.importar')
    def test_observacao_11383_cria_previas_sem_certidao(self, importar):
        from types import SimpleNamespace
        importar.return_value = SimpleNamespace(id=123)
        resposta = self.client.post(
            reverse('projudi:certidao_movimentacao_fila_gerar'),
            {
                'processo': '0002156-47.2026.8.05.0191',
                'processo_url': 'https://projudi/processo',
                'tipo_prazo': 'impugnacao_embargos_execucao',
                'evento_origem': '28',
                'parte': 'BANCO MERCANTIL DO BRASIL SA',
                'acao': 'gerar',
                'modo_saida': 'observacao_11383',
                'observacao_tempestiva': 'Certifico a tempestividade.',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        self.assertEqual(
            resposta.url,
            reverse('projudi:movimentacao_detail', kwargs={'pk': 123}),
        )
        importar.assert_called_once()
        kwargs = importar.call_args.kwargs
        self.assertEqual(kwargs['codigo_movimentacao'], '11383')
        self.assertEqual(kwargs['observacao'],
                         'Certifico a tempestividade.')
        self.assertFalse(
            PrazoDjenRecord.objects.filter(
                processo='0002156-47.2026.8.05.0191').exists())

    @patch('projudi.peticoes_views.PrazoService')
    @patch('projudi.peticoes_views.localizar_intimacao_do_processo')
    @patch('projudi.movimentacao_service.MovimentacaoService.importar')
    def test_observacao_preenche_placeholders_do_prazo(
            self, importar, localizar, prazo_cls):
        from types import SimpleNamespace
        importar.return_value = SimpleNamespace(id=125)
        localizar.return_value = {
            'evento': '93', 'data': date(2026, 8, 7), 'meio': 'eletronico',
        }
        prazo_cls.return_value.contar_prazo_djen.return_value = (
            SimpleNamespace(
                ultimo_dia=date(2026, 8, 19),
                data_decurso=date(2026, 8, 20),
            )
        )
        resposta = self.client.post(
            reverse('projudi:certidao_movimentacao_fila_gerar'),
            {
                'processo': '0002156-47.2026.8.05.0191',
                'processo_url': 'https://projudi/processo',
                'tipo_prazo': 'decurso_manifestacao_adjudicacao',
                'evento_origem': '102',
                'evento_intimacao': '93',
                'prazo_dias': '5',
                'acao': 'gerar',
                'modo_saida': 'observacao_11383',
                'observacao_tempestiva': (
                    'Prazo {{ prazo_dias }}; evento {{ evento_intimacao }}; '
                    'intimação {{ data_intimacao }}; último '
                    '{{ ultimo_dia }}; decurso {{ data_decurso }}.'
                ),
            },
        )
        self.assertEqual(resposta.status_code, 302)
        self.assertEqual(
            importar.call_args.kwargs['observacao'],
            'Prazo 5; evento 93; intimação 07/08/2026; '
            'último 19/08/2026; decurso 20/08/2026.',
        )

    @patch('projudi.movimentacao_service.MovimentacaoService.importar')
    def test_intimacao_581_cria_previa_pendente(self, importar):
        from types import SimpleNamespace
        importar.return_value = SimpleNamespace(id=124)
        resposta = self.client.post(
            reverse('projudi:certidao_movimentacao_fila_gerar'),
            {
                'processo': '0002156-47.2026.8.05.0191',
                'processo_url': 'https://projudi/processo',
                'tipo_prazo': 'impugnacao_embargos_execucao',
                'evento_origem': '28',
                'parte': 'BANCO MERCANTIL DO BRASIL SA',
                'acao': 'gerar',
                'modo_saida': 'intimacao_581',
                'observacao_intempestiva': 'Intime-se da observação.',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        kwargs = importar.call_args.kwargs
        self.assertEqual(kwargs['codigo_movimentacao'], '581')
        self.assertEqual(kwargs['categoria'], 'intimacao')
        self.assertEqual(kwargs['observacao'],
                         'Intime-se da observação.')


class ExecutarRagMovimentacaoTest(TestCase):
    def setUp(self):
        from accounts.models import Tenant
        from processes.models import Process, RAGExample

        self.tenant = Tenant.objects.create(
            name='Tenant exec RAG', cnpj='44.444.444/0001-44')
        self.user = get_user_model().objects.create_user(
            email='teste-exec-rag@local', password='x',
            first_name='Teste', tenant=self.tenant)
        self.client.force_login(self.user)
        self.processo = Process.objects.create(
            number='0000444-44.2026.8.05.0191',
            number_normalized='00004444420268050191',
            tenant=self.tenant,
            status='analyzing',
        )
        self.rag = RAGExample.objects.create(
            process=self.processo,
            tenant=self.tenant,
            despacho_ato='Mero expediente',
            despacho_observacao='Certifique-se o decurso.',
            sequencia_cumprimento=[{
                'tipo': 'movimentacao',
                'observacao': 'Certifique-se o decurso.',
                'codigo_mov': '581',
            }],
            active=True,
        )

    @patch('expedir_rapido._executar_sequencia_rapido')
    @patch('projudi.services.ProjudiService._get_session_from_cookies',
           return_value=(object(), {}))
    def test_executa_rag_movimentacao_simples(self, _sessao, executar):
        resposta = self.client.post(
            reverse('projudi:executar_rag_movimentacao'),
            {
                'rag_id': str(self.rag.id),
                'processo': self.processo.number,
                'link_processo': 'https://projudi/processo',
                'texto_movimentacao': 'Mero expediente',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        executar.assert_called_once()
        self.assertEqual(
            executar.call_args.args[0], self.rag.sequencia_cumprimento)

    @patch('expedir_rapido._executar_sequencia_rapido')
    @patch('projudi.services.ProjudiService._get_session_from_cookies',
           return_value=(object(), {}))
    def test_executa_intimacao_com_movimentar(self, _sessao, executar):
        executar.return_value = {'intimacao_falhou': False}
        self.rag.sequencia_cumprimento = [{
            'tipo': 'intimacao_eletronica',
            'polo': 'res',
            'codigo_mov': '581',
            'prazo_intimacao': '4',
            'motivo_intimacao': '3',
        }]
        self.rag.save(update_fields=['sequencia_cumprimento'])
        resposta = self.client.post(
            reverse('projudi:executar_rag_movimentacao'),
            {
                'rag_id': str(self.rag.id),
                'processo': self.processo.number,
                'link_processo': 'https://projudi/processo',
                'movimentar': (
                    'https://projudi/MovimentarAnalise?codAnalise=999'),
                'texto_movimentacao': 'Intime-se o executado.',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        executar.assert_called_once()
        mov = executar.call_args.args[1]
        self.assertEqual(
            mov['movimentar'],
            'https://projudi/MovimentarAnalise?codAnalise=999')
