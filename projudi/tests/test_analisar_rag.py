"""Testes do analisar RAG: cache, bloqueio, importação e fila."""

import json
import tempfile
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase

from accounts.models import Tenant
from processes.models import Process, RAGExample
from processes.rag_movimentacao import rag_e_bloqueio
from projudi.services import ProjudiService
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

    def test_importar_somente_bloqueios_e_excluir_generica(self):
        payload = {
            'templates': [],
            'rags': [
                {
                    'import_key': 'teste:bloqueio',
                    'processo': '0000001-11.2026.8.05.0191',
                    'tipo_certidao': '',
                    'sequencia_cumprimento': [],
                    'despacho_ato': 'SEM MOVIMENTAÇÃO',
                },
                {
                    'import_key': 'teste:generica',
                    'processo': '0000001-11.2026.8.05.0191',
                    'tipo_certidao': '',
                    'sequencia_cumprimento': [],
                    'despacho_ato': 'MERO EXPEDIENTE',
                },
                {
                    'import_key': 'teste:certidao',
                    'processo': '0000001-11.2026.8.05.0191',
                    'tipo_certidao': 'inominado',
                    'sequencia_cumprimento': [],
                    'despacho_ato': 'CERTIDÃO',
                },
            ],
            'bens_eventos': [],
        }
        with tempfile.NamedTemporaryFile(
                'w', suffix='.json', delete=False) as arquivo:
            json.dump(payload, arquivo)
            nome = arquivo.name
        try:
            saida = StringIO()
            call_command(
                'importar_dados_rag',
                arquivo=nome,
                tenant_id=self.tenant.id,
                dry_run=True,
                somente_bloqueios=True,
                excluir_import_key=['teste:generica'],
                stdout=saida,
            )
        finally:
            Path(nome).unlink(missing_ok=True)
        texto = saida.getvalue()
        self.assertIn('teste:bloqueio', texto)
        self.assertNotIn('teste:generica', texto)
        self.assertNotIn('teste:certidao', texto)
        self.assertIn('DRY-RUN', texto)

    @patch('projudi.services.ProjudiService.list_movimentacoes')
    def test_fila_destaca_e_filtra_bloqueio(self, listar):
        from django.contrib.auth import get_user_model
        from django.urls import reverse

        user = get_user_model().objects.create_user(
            email='bloqueio-movs@local', password='x', first_name='Bloqueio')
        self.client.force_login(user)
        processo = '0000001-11.2026.8.05.0191'
        documento = 'https://projudi/documento'
        cache.set(
            _chave_cache_sugestao(user, processo, documento),
            {
                'rag_id': 99,
                'bloqueado': True,
                'similaridade_pct': 88,
                'tipo_certidao': '',
                'template_nome': '',
                'mensagem': 'RAG marcada como NÃO EXECUTAR.',
            },
            300,
        )
        listar.return_value = [{
            'processo': processo,
            'tipo': 'Mero expediente',
            'data': '02/12/2026',
            'link_processo': 'https://projudi/processo',
            'link_documento': documento,
        }]
        resposta = self.client.get(reverse('projudi:movimentacoes'))
        html = resposta.content.decode('utf-8')
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('Só bloqueios', html)
        self.assertIn('mov-bloqueado', html)
        self.assertIn('data-bloqueado="1"', html)
        self.assertIn('Não executar — RAG #99', html)

        resposta_tabela = self.client.get(
            reverse('projudi:movimentacoes'), {'view': 'tabela'})
        html_tabela = resposta_tabela.content.decode('utf-8')
        self.assertIn('mov-table', html_tabela)
        self.assertIn('Abrir cartão', html_tabela)
        self.assertIn('🚫 Não executar', html_tabela)

    def test_certidao_sem_tipo_nao_e_bloqueio(self):
        certidao = SimpleNamespace(
            modo_saida='certidao',
            tipo_certidao='',
            sequencia_cumprimento=[],
            despacho_ato='CERTIFIQUE-SE TEMPESTIVIDADE E SEGURANÇA DO JUÍZO',
        )
        self.assertFalse(rag_e_bloqueio(certidao))
        bloqueio = SimpleNamespace(
            modo_saida='certidao',
            tipo_certidao='',
            sequencia_cumprimento=[],
            despacho_ato='NÃO CUMPRIR - DILIGÊNCIAS PENDENTES',
        )
        self.assertTrue(rag_e_bloqueio(bloqueio))

    @patch('projudi.services.ProjudiService.list_movimentacoes')
    def test_ordena_pela_maior_similaridade_da_rag(self, listar):
        from django.contrib.auth import get_user_model
        from django.urls import reverse

        user = get_user_model().objects.create_user(
            email='ordem-movs@local', password='x', first_name='Ordem')
        self.client.force_login(user)
        dados = [
            ('0000001-11.2026.8.05.0191', 'alta', 90),
            ('0000002-22.2026.8.05.0191', 'baixa', 20),
            ('0000003-33.2026.8.05.0191', 'sem-rag', None),
        ]
        movs = []
        for processo, nome, similaridade in dados:
            documento = f'https://projudi/{nome}'
            if similaridade is not None:
                cache.set(
                    _chave_cache_sugestao(user, processo, documento),
                    {
                        'rag_id': similaridade,
                        'bloqueado': False,
                        'similaridade_pct': similaridade,
                        'tipo_certidao': 'inominado',
                        'template_nome': 'Modelo',
                    },
                    300,
                )
            movs.append({
                'processo': processo,
                'tipo': nome,
                'data': '02/12/2026',
                'link_processo': 'https://projudi/processo',
                'link_documento': documento,
            })
        listar.return_value = movs
        resposta = self.client.get(
            reverse('projudi:movimentacoes'), {'ordem': 'rag-desc'})
        html = resposta.content.decode('utf-8')
        self.assertLess(html.index('0000001-11'), html.index('0000002-22'))
        self.assertLess(html.index('0000002-22'), html.index('0000003-33'))

    def test_navegacao_entre_paginas_do_projudi(self):
        from django.contrib.auth import get_user_model
        from django.urls import reverse

        user = get_user_model().objects.create_user(
            email='paginas-movs@local', password='x', first_name='Páginas')
        self.client.force_login(user)
        cache.set(
            f'projudi:movs_list:{user.pk}::2',
            {
                'movs': [{
                    'processo': '0000001-11.2026.8.05.0191',
                    'tipo': 'Mero expediente',
                    'data': '02/12/2026',
                    'link_processo': 'https://projudi/processo',
                    'link_documento': 'https://projudi/documento',
                }],
                'pagina_atual': 2,
                'ultima_pagina': 3,
                'carregado_em': None,
                'ttl': 300,
            },
            300,
        )
        resposta = self.client.get(
            reverse('projudi:movimentacoes'), {'pagina': '2'})
        html = resposta.content.decode('utf-8')
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('Página 2 de 3', html)
        self.assertIn('← Anterior', html)
        self.assertIn('Próxima →', html)
        self.assertIn('pagina=3', html)

    def test_servico_busca_pagina_escolhida(self):
        class ClienteFalso:
            URL_MOVIMENTACOES = 'https://projudi/movimentacoes'

            def __init__(self):
                self.paginas = []

            def iniciar(self):
                pass

            def get_sopa(self, _url):
                return 'primeira'

            def obter_ultima_pagina(self, _soup):
                return 3

            def get_movimentacoes_pagina(self, pagina):
                self.paginas.append(pagina)
                return f'pagina-{pagina}'

            def extrair_links_movimentacoes(self, soup):
                return [{'pagina': soup}]

        cliente = ClienteFalso()
        service = ProjudiService(self.user)
        with patch.object(service, 'get_client', return_value=cliente):
            movs = service.list_movimentacoes(pagina='2')
        self.assertEqual(cliente.paginas, [2])
        self.assertEqual(movs, [{'pagina': 'pagina-2'}])
        self.assertEqual(service.pagina_atual, 2)
        self.assertEqual(service.ultima_pagina, 3)

        with patch.object(service, 'get_client', return_value=cliente):
            movs = service.list_movimentacoes(pagina='ultima')
        self.assertEqual(cliente.paginas, [2, 3])
        self.assertEqual(movs, [{'pagina': 'pagina-3'}])

    @patch('projudi.services.ProjudiService._get_session_from_cookies',
           return_value=(object(), {}))
    @patch('expedir_rapido._executar_sequencia_rapido')
    def test_execucao_usa_texto_completo_do_despacho(
            self, executar, _sessao):
        from django.contrib.auth import get_user_model
        from django.urls import reverse

        user = get_user_model().objects.create_user(
            email='executar-rag@local', password='x', first_name='Executar')
        self.client.force_login(user)
        rag = RAGExample.objects.create(
            process=self.processo,
            tenant=self.tenant,
            despacho_ato='Mero expediente',
            despacho_observacao=(
                'DESPACHO. Intime-se a parte autora para ciência e '
                'manifestação acerca do ventilado pela promovida no '
                'evento 46, no prazo de 05 dias.'
            ),
            tipo_certidao='',
            sequencia_cumprimento=[{
                'tipo': 'intimacao_eletronica',
                'codigo_mov': '581',
                'observacao': (
                    'Intime-se a parte autora para ciência e manifestação '
                    'acerca o alegado pela promovida {{evento}}, no prazo '
                    'de 05 dias'
                ),
            }],
            active=True,
        )
        executar.return_value = {'movimentacoes': 1}
        resposta = self.client.post(
            reverse('projudi:executar_rag_movimentacao'),
            {
                'rag_id': rag.id,
                'processo': self.processo.number,
                'link_processo': 'https://projudi/processo',
                'movimentar': 'https://projudi/analise?codAnalise=123',
                'texto_movimentacao': 'Mero expediente 02/12/2026',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        self.assertEqual(executar.call_count, 1)
        texto_usado = executar.call_args.args[3]
        self.assertIn('evento 46', texto_usado)

    def test_preenche_evento_do_despacho(self):
        from expedir_rapido import _preencher_observacao_eventos

        texto = (
            'DESPACHO. Intime-se a parte autora acerca do ventilado '
            'pela promovida no evento 46, no prazo de 05 dias.'
        )
        observacao = (
            'Intime-se a parte autora para ciência e manifestação acerca '
            'o alegado pela promovida {{evento}}, no prazo de 05 dias'
        )
        self.assertEqual(
            _preencher_observacao_eventos(observacao, texto),
            'Intime-se a parte autora para ciência e manifestação acerca '
            'o alegado pela promovida 46, no prazo de 05 dias',
        )

    def test_configura_intimacao_individual_por_nome(self):
        saida = StringIO()
        call_command(
            'configurar_rag_intimacao_simples',
            rag_id=self.bloqueio.id,
            polo='res',
            parte_nome='BANCO BRADESCO',
            prazo='4',
            motivo='3',
            descricao='Intimação',
            observacao='Intimem-se os executados.',
            dry_run=True,
            stdout=saida,
        )
        texto = saida.getvalue()
        self.assertIn('intimacao_individual', texto)
        self.assertIn('parte_nome', texto)
        self.assertIn('BANCO BRADESCO', texto)

    def test_cria_nova_rag_simples_a_partir_de_outra(self):
        from django.contrib.auth import get_user_model
        from django.urls import reverse

        user = get_user_model().objects.create_user(
            email='clonar-rag@local', password='x', first_name='Clonar')
        self.client.force_login(user)
        base = RAGExample.objects.create(
            process=self.processo,
            tenant=self.tenant,
            despacho_ato='Mero expediente',
            despacho_observacao='Despacho com evento 46 e prazo de 5 dias.',
            tipo_certidao='',
            sequencia_cumprimento=[{
                'tipo': 'intimacao_eletronica',
                'codigo_mov': '581',
                'observacao': (
                    'Intime-se a parte autora, no evento {{evento}}, '
                    'no prazo de 05 dias.'
                ),
                'polo': 'autores',
                'prazo_intimacao': '2',
                'motivo_intimacao': '3',
            }],
            similaridade_minima=55,
            active=True,
        )
        resposta = self.client.post(
            reverse('projudi:rag_movimentacao_nova'),
            {
                'base_id': base.id,
                'processo': self.processo.number,
                'despacho_ato': 'Novo ato',
                'despacho_observacao': 'Novo texto do despacho.',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        nova = RAGExample.objects.exclude(id=base.id).latest('id')
        self.assertEqual(nova.despacho_ato, 'Novo ato')
        self.assertEqual(nova.despacho_observacao, 'Novo texto do despacho.')
        self.assertEqual(
            nova.sequencia_cumprimento, base.sequencia_cumprimento)
        self.assertIsNot(
            nova.sequencia_cumprimento, base.sequencia_cumprimento)
        self.assertEqual(nova.similaridade_minima, 55)
        self.assertEqual(nova.tipo_certidao, '')
        self.assertEqual(nova.rag_base_id, base.id)

    def test_nao_cria_rag_simples_de_rag_de_certidao(self):
        from django.contrib.auth import get_user_model
        from django.urls import reverse

        user = get_user_model().objects.create_user(
            email='clonar-invalida@local', password='x', first_name='Inv')
        self.client.force_login(user)
        base = RAGExample.objects.create(
            process=self.processo,
            tenant=self.tenant,
            despacho_ato='Despacho',
            tipo_certidao='inominado',
            sequencia_cumprimento=[],
            active=True,
        )
        antes = RAGExample.objects.count()
        resposta = self.client.post(
            reverse('projudi:rag_movimentacao_nova'),
            {'base_id': base.id, 'processo': self.processo.number},
        )
        self.assertEqual(resposta.status_code, 302)
        self.assertEqual(RAGExample.objects.count(), antes)

    def test_pagina_nova_rag_simples_renderiza(self):
        from django.contrib.auth import get_user_model
        from django.urls import reverse

        user = get_user_model().objects.create_user(
            email='pagina-rag-simples@local', password='x', first_name='Pág')
        self.client.force_login(user)
        resposta = self.client.get(reverse('projudi:rag_movimentacao_nova'))
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('Nova RAG simples a partir de outra', resposta.content.decode('utf-8'))

    @patch('projudi.movimentacao_service.MovimentacaoService')
    def test_sequencia_contadoria_usa_codigo_11383(self, service_cls):
        from expedir_rapido import _executar_sequencia_rapido

        class FakeService:
            def __init__(self, user):
                self.kwargs = None

            def importar(self, **kwargs):
                self.kwargs = kwargs
                return SimpleNamespace(id=123)

            def executar(self, record):
                return True

        fake = FakeService(self.user)
        service_cls.return_value = fake
        _executar_sequencia_rapido(
            [{
                'tipo': 'contadoria',
                'codigo_mov': '11383',
                'descricao_mov': 'Remessa à Contadoria',
                'observacao': 'Remetam-se os autos à contadoria.',
            }],
            {'link_processo': 'https://projudi/processo'},
            '0000414-84.2026.8.05.0191',
            'Despacho de remessa à contadoria.',
            object(), {}, self.user,
        )
        self.assertEqual(fake.kwargs['codigo_movimentacao'], '11383')
        self.assertEqual(
            fake.kwargs['descricao_movimentacao'], 'Remessa à Contadoria')
        self.assertTrue(fake.kwargs['enviar_contador'])

    def test_preenche_prazo_condicional_do_despacho(self):
        from expedir_rapido import _preencher_observacao_eventos

        observacao = (
            'Remetam-se os autos à contadoria, no prazo de {{prazo}} dias. '
            '{{evento_condicional}}'
        )
        self.assertEqual(
            _preencher_observacao_eventos(
                observacao,
                'Despacho remete à contadoria, no prazo de 10 dias, '
                'conforme evento 46.',
            ),
            'Remetam-se os autos à contadoria, no prazo de 10 dias. '
            'Evento do despacho: 46.',
        )
        self.assertEqual(
            _preencher_observacao_eventos(
                observacao, 'Despacho remete à contadoria.'),
            'Remetam-se os autos à contadoria, no prazo de 5 dias.',
        )

    def test_evento_da_divergencia_nao_usa_o_primeiro_evento(self):
        from expedir_rapido import (
            _extrair_evento_divergencia, _preencher_observacao_eventos,
        )

        texto = (
            'Despacho: evento 46. Ante a divergência de valores apontada '
            'no evento 237, remetam-se os autos à contadoria.'
        )
        self.assertEqual(_extrair_evento_divergencia(texto), '237')
        self.assertEqual(
            _preencher_observacao_eventos(
                'Fim. {{evento_condicional}} '
                '{{evento_divergencia_condicional}}',
                texto,
            ),
            'Fim. Evento do despacho: 46. '
            'Evento da divergência de valores: 237.',
        )

    def test_evento_divergencia_usa_retro_sem_numero(self):
        from expedir_rapido import _preencher_observacao_eventos

        obs = 'Ante a divergência no evento {{evento_divergencia_ou_retro}}.'
        self.assertEqual(
            _preencher_observacao_eventos(
                obs, 'Ante a divergência no evento 237.'),
            'Ante a divergência no evento 237.',
        )
        self.assertEqual(
            _preencher_observacao_eventos(
                obs, 'Ante a divergência de valores.'),
            'Ante a divergência no evento retro.',
        )

    def test_prazo_comum_separado_do_prazo_da_contadoria(self):
        from expedir_rapido import _preencher_observacao_eventos

        texto = (
            'Remetam-se à contadoria, tendo prazo de 10 dias para resposta. '
            'Apresentada a memória, vista às partes no prazo comum de '
            '05 dias.'
        )
        self.assertEqual(
            _preencher_observacao_eventos(
                'Contadoria: {{prazo}} dias. Comum: {{prazo_comum}} dias.',
                texto,
            ),
            'Contadoria: 10 dias. Comum: 5 dias.',
        )

    @patch('projudi.services.ProjudiService._get_session_from_cookies',
           return_value=(object(), {}))
    @patch('expedir_rapido._executar_sequencia_rapido')
    @patch('projudi.certidao_sugestao._texto_documento',
           return_value=(
               'DESPACHO ATUAL. Ante a divergência de valores apontada no '
               'evento 286723, remetam-se os autos à contadoria, no prazo '
               'de 10 dias.'
           ))
    def test_execucao_usa_documento_atual_da_movimentacao(
            self, _texto_doc, executar, _sessao):
        from django.contrib.auth import get_user_model
        from django.urls import reverse

        user = get_user_model().objects.create_user(
            email='documento-atual@local', password='x', first_name='Doc')
        self.client.force_login(user)
        rag = RAGExample.objects.create(
            process=self.processo,
            tenant=self.tenant,
            despacho_ato='Remessa à Contadoria',
            despacho_observacao='Texto antigo com evento 103.',
            tipo_certidao='',
            sequencia_cumprimento=[{
                'tipo': 'contadoria',
                'codigo_mov': '11383',
                'observacao': (
                    'Ante a divergência no evento '
                    '{{evento_divergencia_ou_retro}}.'
                ),
            }],
            active=True,
        )
        executar.return_value = {'movimentacoes': 1}
        resposta = self.client.post(
            reverse('projudi:executar_rag_movimentacao'),
            {
                'rag_id': rag.id,
                'processo': self.processo.number,
                'link_processo': 'https://projudi/processo',
                'link_documento': 'https://projudi/documento-atual',
                'texto_movimentacao': 'Mero expediente 02/12/2026',
            },
        )
        self.assertEqual(resposta.status_code, 302)
        texto_usado = executar.call_args.args[3]
        self.assertIn('evento 286723', texto_usado)
        self.assertNotIn('evento 103', texto_usado)

    def test_evento_divergencia_multiplos_eventos(self):
        from expedir_rapido import (
            _extrair_evento_divergencia, _preencher_observacao_eventos,
        )

        texto = (
            'Ante a divergência de valores apontada nos eventos '
            '111/112 e 130, remetam-se os autos à contadoria.'
        )
        self.assertEqual(
            _extrair_evento_divergencia(texto), '111/112 e 130')
        self.assertEqual(
            _preencher_observacao_eventos(
                'Divergência {{evento_divergencia_citacao}}.',
                texto,
            ),
            'Divergência nos eventos 111/112 e 130.',
        )

    def test_evento_da_peticao_para_manifestacao(self):
        from expedir_rapido import (
            _extrair_evento_peticao, _preencher_observacao_eventos,
        )

        texto = (
            'Intime-se a parte autora para se manifestar sobre a petição '
            'do evento 29, no prazo de 05 dias.'
        )
        self.assertEqual(_extrair_evento_peticao(texto), '29')
        self.assertEqual(
            _preencher_observacao_eventos(
                'Manifeste-se sobre a petição do evento '
                '{{evento_peticao_ou_retro}}.',
                texto,
            ),
            'Manifeste-se sobre a petição do evento 29.',
        )

    def test_evento_peticao_multiplos_e_intervalos(self):
        from expedir_rapido import (
            _extrair_evento_peticao, _preencher_observacao_eventos,
        )

        casos = {
            'petição dos eventos 110 e 134': '110 e 134',
            'petição dos eventos 110/345': '110/345',
            'petição dos eventos 120 a 149': '120 a 149',
            'petição dos eventos 230 - 150': '230 - 150',
        }
        for trecho, esperado in casos.items():
            texto = f'Intime-se sobre a {trecho}, no prazo de 5 dias.'
            self.assertEqual(_extrair_evento_peticao(texto), esperado)
            self.assertIn(
                f'nos eventos {esperado}',
                _preencher_observacao_eventos(
                    'Petição {{evento_peticao_citacao}}.', texto),
            )
