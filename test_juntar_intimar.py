"""Testes do plano (dry-run) de juntar/intimar."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from projudi.models import MovimentacaoRecord, PrazoDjenRecord


class JuntarIntimarPlanTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(
            email='teste-juntar@local', password='x', first_name='Teste')
        self.client.force_login(self.user)

        self.preview = (
            Path(settings.BASE_DIR) / 'var' / 'teste_juntar_intimar.html')
        self.preview.write_text(
            '<html><body><div class="folha">'
            '<p>Certidão teste</p></div></body></html>',
            encoding='utf-8',
        )
        self.addCleanup(lambda: self.preview.unlink(missing_ok=True))

        self.registro = PrazoDjenRecord.objects.create(
            processo='0000001-11.2026.8.05.0191',
            origem='peticao',
            tipo_prazo='inominado',
            prazo_dias=10,
            tempestivo=True,
            preparo_status='completo',
            parte='Recorrente: FULANO DE TAL',
            evento_recurso='55',
            certidao_path=str(self.preview),
        )

    def test_get_mostra_simulacao(self):
        resposta = self.client.get(
            reverse('projudi:certidao_juntar_intimar',
                    args=[self.registro.id]))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'CONFIRMAÇÃO')
        self.assertContains(resposta, 'FULANO DE TAL')
        self.assertContains(resposta, 'Certidão de Recurso Inominado (COJE)')

    @patch('projudiProcessNavigator.ProcessoParser.extrair_partes')
    @patch('projudi.services.ProjudiService._get_session_from_cookies')
    @patch('projudi.processo_lookup.localizar_processo')
    def test_plano_identifica_polo_do_recorrido_no_projudi(
            self, localizar, sessao_cls, extrair_partes):
        from projudi.juntar_service import montar_plano

        localizar.return_value = {
            'numero': self.registro.processo,
            'numero_interno': '12345678901234',
            'url': (
                'https://projudi.tjba.jus.br/projudi/listagens/'
                'DadosProcesso?numeroProcesso=12345678901234'),
        }
        sessao_cls.return_value = (
            SimpleNamespace(get=lambda *args, **kwargs: SimpleNamespace(
                status_code=200, text='<html></html>')),
            {},
        )
        extrair_partes.return_value = [
            {'nome': 'FULANO DE TAL', 'papel': 'PROMOVIDO'},
        ]
        plano = montar_plano(self.registro, self.user)
        # Recorrente é réu; a intimação de contrarrazões é do recorrido
        # (polo ativo).
        self.assertEqual(plano['polo'], 'autores')
        self.assertIn('recorrido', plano['observacao_intimacao'])

    @patch('projudi.processo_lookup.localizar_processo')
    def test_plano_localiza_url_quando_nao_cadastrada(self, localizar):
        from projudi.juntar_service import montar_plano

        localizar.return_value = {
            'numero': '0000001-11.2026.8.05.0191',
            'numero_interno': '12345678901234',
            'url': (
                'https://projudi.tjba.jus.br/projudi/listagens/'
                'DadosProcesso?numeroProcesso=12345678901234'),
        }
        plano = montar_plano(self.registro, self.user)
        self.assertEqual(plano['proc_projudi'], '12345678901234')
        self.assertIn('numeroProcesso=12345678901234', plano['processo_url'])
        localizar.assert_called_once()

    def test_renuncia_recursal_ignora_procuracao(self):
        from projudi.transito_julgado_service import (
            _texto_tem_renuncia_recursal,
        )

        procuracao = (
            'PROCURAÇÃO HÍBRIDA. Poderes especiais para renunciar ao '
            'direito sobre o qual se funda a ação e para interpor '
            'recurso. A parte não renuncia ao prazo recursal.')
        self.assertFalse(_texto_tem_renuncia_recursal(procuracao))

        renuncia = (
            'A parte BANCO PAN S A renuncia expressamente ao prazo de '
            'recurso da sentença.')
        self.assertTrue(_texto_tem_renuncia_recursal(renuncia))

    def test_sentenca_considera_embargos_declaracao_nao_acolhidos(self):
        from projudi.transito_julgado_service import TransitoJulgadoService

        svc = TransitoJulgadoService(self.user)
        movs = [
            {
                'evento': '32',
                'texto': 'Julgada procedente em parte a ação',
                'categoria': 'sentenca',
                'data': None,
                'data_djen': None,
            },
            {
                'evento': '45',
                'texto': 'Embargos de Declaração Não-acolhidos',
                'categoria': 'embargos',
                'data': None,
                'data_djen': None,
            },
        ]
        self.assertEqual(svc._sentenca(movs)['evento'], '45')

    def test_observacao_juntada_inominado_usa_recorrente_e_texto(self):
        from projudi.juntar_service import montar_plano

        corpo = (
            'Certifico, para os devidos fins, que o recurso inominado '
            'interposto no evento 31 afigura-se TEMPESTIVO. Não houve o '
            'PREPARO, em razão do pedido de assistência judiciária gratuita.')
        self.registro.texto_certidao = corpo
        self.registro.processo_url = (
            'https://projudi.tjba.jus.br/projudi/listagens/'
            'DadosProcesso?numeroProcesso=12345678901234')
        self.registro.save(update_fields=['texto_certidao', 'processo_url'])
        plano = montar_plano(self.registro, self.user)
        self.assertEqual(
            plano['observacao_juntada'],
            'Recorrente: FULANO DE TAL - ' + corpo,
        )

    def test_simular_monta_plano_sem_executar(self):
        resposta = self.client.post(
            reverse('projudi:certidao_juntar_intimar',
                    args=[self.registro.id]),
            {
                'acao': 'simular',
                'processo_url': (
                    'https://projudi.tjba.jus.br/projudi/listagens/'
                    'DadosProcesso?numeroProcesso=12345678901234'),
                'polo': 'res',
                'prazo': '10',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Nada foi enviado ao Projudi')
        self.assertContains(resposta, 'Intime(m)-se')
        self.assertContains(resposta, '12345678901234')

    @patch('projudi.juntar_views.executar_juntada')
    def test_juntar_executa_com_confirmacao(self, executar):
        executar.return_value = (True, SimpleNamespace(id=99))
        resposta = self.client.post(
            reverse('projudi:certidao_juntar_intimar',
                    args=[self.registro.id]),
            {
                'acao': 'juntar',
                'processo_url': (
                    'https://projudi.tjba.jus.br/projudi/listagens/'
                    'DadosProcesso?numeroProcesso=12345678901234'),
                'polo': 'res',
                'prazo': '10',
                'confirmo': 'on',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Juntada concluída no Projudi')
        executar.assert_called_once()

    @patch('projudi.juntar_views.executar_juntada_e_intimacao')
    def test_inominado_com_preparo_junta_e_intima_recorrido(self, executar):
        executar.return_value = (True, SimpleNamespace(id=124), True, '')
        resposta = self.client.post(
            reverse('projudi:certidao_juntar_intimar',
                    args=[self.registro.id]),
            {
                'acao': 'juntar_intimar',
                'processo_url': (
                    'https://projudi.tjba.jus.br/projudi/listagens/'
                    'DadosProcesso?numeroProcesso=12345678901234'),
                'polo': 'res',
                'prazo': '10',
                'confirmo': 'on',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(
            resposta, 'recorrido (contrarrazões) intimado(a)')
        executar.assert_called_once()
        plano = executar.call_args.kwargs['plano']
        self.assertEqual(plano['situacao'], 'preparo')
        self.assertEqual(plano['polo'], 'res')
        self.assertEqual(plano['prazo'], '10')
        self.assertIn('recorrido', plano['observacao_intimacao'])

    @patch('projudi.juntar_views.executar_intimacao')
    def test_inominado_ja_juntado_apenas_intima_recorrido(self, intimar):
        intimar.return_value = (True, '')
        MovimentacaoRecord.objects.create(
            processo=self.registro.processo,
            descricao_movimentacao='Certidão de Recurso Inominado (COJE)',
            status='cumprido',
            user=self.user,
        )
        resposta = self.client.post(
            reverse('projudi:certidao_juntar_intimar',
                    args=[self.registro.id]),
            {
                'acao': 'intimar',
                'processo_url': (
                    'https://projudi.tjba.jus.br/projudi/listagens/'
                    'DadosProcesso?numeroProcesso=12345678901234'),
                'polo': 'res',
                'prazo': '10',
                'confirmo': 'on',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(
            resposta, 'recorrido (contrarrazões) intimado(a)')
        intimar.assert_called_once()
        plano = intimar.call_args.args[2]
        self.assertTrue(plano['ja_juntada'])
        self.assertTrue(plano['pode_intimar'])

    @patch('projudi.juntar_views.executar_juntada_e_intimacao')
    def test_embargos_tempestivos_junta_e_intima_embargado(self, executar):
        registro = PrazoDjenRecord.objects.create(
            processo='0000002-22.2026.8.05.0191',
            origem='movimentacao',
            tipo_prazo='impugnacao_embargos_execucao',
            prazo_dias=15,
            tempestivo=True,
            seguranca_juizo='integral',
            evento_recurso='88',
            certidao_path=str(self.preview),
        )
        executar.return_value = (True, SimpleNamespace(id=123), True, '')
        resposta = self.client.post(
            reverse('projudi:certidao_juntar_intimar',
                    args=[registro.id]),
            {
                'acao': 'juntar_intimar',
                'processo_url': (
                    'https://projudi.tjba.jus.br/projudi/listagens/'
                    'DadosProcesso?numeroProcesso=12345678901234'),
                'polo': 'autores',
                'prazo': '15',
                'confirmo': 'on',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'embargado(a) intimado(a)')
        executar.assert_called_once()

    def test_observacao_juntada_decurso_usa_dados_da_certidao(self):
        from datetime import date
        from projudi.juntar_service import _observacao_juntada

        registro = PrazoDjenRecord.objects.create(
            processo='0003626-16.2026.8.05.0191',
            origem='movimentacao',
            tipo_prazo='decurso_cumprimento_liminar',
            prazo_dias=5,
            evento_intimacao='16',
            data_disponibilizacao=date(2026, 11, 18),
            data_publicacao=date(2026, 11, 19),
            data_inicio_contagem=date(2026, 11, 23),
            ultimo_dia=date(2026, 11, 27),
            data_decurso=date(2026, 11, 28),
        )
        texto = _observacao_juntada(registro, 'Certidão de Prazo')
        self.assertIn(
            'decurso do prazo para cumprimento da Decisão Liminar (5 dias).',
            texto)
        self.assertIn('INTIMAÇÃO - evento 16', texto)
        self.assertIn('DISPONIBILIZAÇÃO - 18/11/2026', texto)
        self.assertIn('PUBLICAÇÃO - 19/11/2026', texto)
        self.assertIn('INÍCIO DO PRAZO - 23/11/2026', texto)
        self.assertIn('ÚLTIMO DIA - 27/11/2026', texto)
        self.assertIn('DECURSO - 28/11/2026', texto)
        self.assertNotIn('Juntada da Certidão de Prazo', texto)

    @patch('projudi.juntar_service._polo_recorrente', return_value='autores')
    def test_plano_inominado_intempestivo_nao_intima(self, _polo):
        from projudi.juntar_service import montar_plano

        registro = PrazoDjenRecord.objects.create(
            processo='0000007-77.2026.8.05.0191',
            origem='peticao',
            tipo_prazo='inominado',
            prazo_dias=10,
            tempestivo=False,
            preparo_status='completo',
            parte='Recorrente: FULANO DE TAL',
            evento_recurso='55',
            certidao_path=str(self.preview),
        )
        plano = montar_plano(
            registro,
            self.user,
            processo_url=(
                'https://projudi.tjba.jus.br/projudi/listagens/'
                'DadosProcesso?numeroProcesso=12345678901234'),
        )
        self.assertFalse(plano['pode_intimar'])
        self.assertEqual(plano['observacao_intimacao'], '')
        self.assertEqual(plano['prazo'], '')

    @patch('projudi.juntar_service._polo_recorrente', return_value='autores')
    def test_plano_inominado_preparo_incompleto_usa_48h(self, _polo):
        from projudi.juntar_service import montar_plano

        registro = PrazoDjenRecord.objects.create(
            processo='0000008-88.2026.8.05.0191',
            origem='peticao',
            tipo_prazo='inominado',
            prazo_dias=10,
            tempestivo=True,
            preparo_status='incompleto',
            parte='Recorrente: FULANO DE TAL',
            evento_recurso='55',
            certidao_path=str(self.preview),
        )
        plano = montar_plano(
            registro,
            self.user,
            processo_url=(
                'https://projudi.tjba.jus.br/projudi/listagens/'
                'DadosProcesso?numeroProcesso=12345678901234'),
        )
        self.assertTrue(plano['pode_intimar'])
        self.assertEqual(plano['polo'], 'autores')
        self.assertEqual(plano['prazo'], '2')
        self.assertEqual(plano['prazo_codigo'], '1')
        self.assertEqual(plano['partes_intimar'], ['FULANO DE TAL'])
        self.assertIn('FULANO DE TAL', plano['observacao_intimacao'])
        self.assertIn('REALIZE/COMPLEMENTE O PREPARO RECURSAL',
                      plano['observacao_intimacao'])
        self.assertIn('48 (quarenta e oito) horas',
                      plano['observacao_intimacao'])
        self.assertIn('art. 42, § 1º', plano['observacao_intimacao'])
        self.assertIn('deserção', plano['observacao_intimacao'])

    @patch('projudi.juntar_service._polo_recorrente', return_value='autores')
    def test_plano_inominado_preparo_individual_so_intima_irregular(
            self, _polo):
        from projudi.juntar_service import montar_plano

        registro = PrazoDjenRecord.objects.create(
            processo='0000009-99.2026.8.05.0191',
            origem='peticao',
            tipo_prazo='inominado',
            prazo_dias=10,
            tempestivo=True,
            preparo_status='completo',
            parte='Recorrente: FULANO DE TAL / BELTRANO DE TAL',
            evento_recurso='55',
            certidao_path=str(self.preview),
            prazo_info={
                'preparo_por_recorrente': [
                    {'nome': 'FULANO DE TAL', 'preparo': 'completo'},
                    {'nome': 'BELTRANO DE TAL', 'preparo': 'incompleto'},
                ],
            },
        )
        plano = montar_plano(
            registro,
            self.user,
            processo_url=(
                'https://projudi.tjba.jus.br/projudi/listagens/'
                'DadosProcesso?numeroProcesso=12345678901234'),
        )
        self.assertTrue(plano['pode_intimar'])
        self.assertEqual(plano['polo'], 'autores')
        self.assertEqual(plano['prazo'], '2')
        self.assertEqual(plano['prazo_codigo'], '1')
        self.assertEqual(plano['partes_intimar'], ['BELTRANO DE TAL'])
        self.assertIn('BELTRANO DE TAL', plano['observacao_intimacao'])
        self.assertNotIn('FULANO DE TAL', plano['observacao_intimacao'])

    @patch('projudi.juntar_service._polo_recorrente', return_value='autores')
    def test_executar_intimacao_modo_teste_nao_conclui(self, _polo):
        from projudi.juntar_service import (
            executar_intimacao, montar_plano,
        )

        registro = PrazoDjenRecord.objects.create(
            processo='0000010-10.2026.8.05.0191',
            origem='peticao',
            tipo_prazo='inominado',
            prazo_dias=10,
            tempestivo=True,
            preparo_status='incompleto',
            parte='Recorrente: FULANO DE TAL',
            evento_recurso='55',
            certidao_path=str(self.preview),
        )
        plano = montar_plano(
            registro,
            self.user,
            processo_url=(
                'https://projudi.tjba.jus.br/projudi/listagens/'
                'DadosProcesso?numeroProcesso=12345678901234'),
        )
        with patch(
                'projudi.movimentacao_service.MovimentacaoService') as svc:
            svc.return_value.executar_com_intimacao.return_value = True
            ok, erro = executar_intimacao(
                registro, self.user, plano, nao_concluir=True)
        self.assertTrue(ok)
        self.assertEqual(erro, '')
        kwargs = svc.return_value.executar_com_intimacao.call_args.kwargs
        self.assertTrue(kwargs['nao_concluir'])
        self.assertFalse(kwargs['fallback_ar'])
        self.assertFalse(kwargs['expedir_ar'])
        self.assertEqual(kwargs['polo_intimacao'], 'autores')
        self.assertEqual(kwargs['prazo_intimacao'], '1')

    def test_plano_embargos_tempestivos_intima_embargado(self):
        from projudi.juntar_service import montar_plano

        registro = PrazoDjenRecord.objects.create(
            processo='0000003-33.2026.8.05.0191',
            origem='movimentacao',
            tipo_prazo='impugnacao_embargos_execucao',
            prazo_dias=15,
            tempestivo=True,
            seguranca_juizo='integral',
            evento_recurso='88',
            tipo_localizador='15286',
            localizador='1',
            tipo_conclusao='18',
            juiz_conclusao='41201',
            certidao_path=str(self.preview),
        )
        plano = montar_plano(
            registro,
            self.user,
            processo_url=(
                'https://projudi.tjba.jus.br/projudi/listagens/'
                'DadosProcesso?numeroProcesso=12345678901234'),
        )
        self.assertEqual(plano['situacao'], 'embargos_tempestivos')
        self.assertEqual(plano['tipo_localizador'], '15286')
        self.assertEqual(plano['localizador'], '1')
        self.assertEqual(plano['tipo_conclusao'], '18')
        self.assertEqual(plano['juiz_conclusao'], '41201')
        self.assertEqual(
            plano['observacao_juntada'],
            'Certifico a TEMPESTIVIDADE dos Embargos/Impugnação à Execução '
            '(evento 88) e a SEGURANÇA INTEGRAL DO JUÍZO - Intimação '
            'eletrônica (DJEN) - prazo de 15 dias.',
        )
        self.assertTrue(plano['pode_intimar'])
        self.assertEqual(plano['polo'], 'autores')
        self.assertEqual(plano['prazo'], '15')
        self.assertEqual(plano['prazo_codigo'], '4')
        self.assertIn('embargado(a)', plano['observacao_intimacao'])
        self.assertIn(
            'impugnação/manifestação/contrarrazões aos embargos',
            plano['observacao_intimacao'])

    def test_plano_embargos_tempestivos_deposito_parcial(self):
        from projudi.juntar_service import montar_plano

        registro = PrazoDjenRecord.objects.create(
            processo='0000006-66.2026.8.05.0191',
            origem='movimentacao',
            tipo_prazo='impugnacao_embargos_execucao',
            prazo_dias=15,
            tempestivo=True,
            seguranca_juizo='parcial',
            evento_recurso='86',
            certidao_path=str(self.preview),
        )
        plano = montar_plano(
            registro,
            self.user,
            processo_url=(
                'https://projudi.tjba.jus.br/projudi/listagens/'
                'DadosProcesso?numeroProcesso=12345678901234'),
        )
        self.assertEqual(
            plano['observacao_juntada'],
            'Certifico a TEMPESTIVIDADE dos Embargos/Impugnação à Execução '
            '(evento 86) e que HOUVE DEPÓSITO PARCIAL, MAS NÃO HOUVE '
            'SEGURANÇA INTEGRAL DO JUÍZO - Intimação eletrônica (DJEN) - '
            'prazo de 15 dias.',
        )

    def test_plano_embargos_intempestivos_nao_intima(self):
        from projudi.juntar_service import montar_plano

        registro = PrazoDjenRecord.objects.create(
            processo='0000004-44.2026.8.05.0191',
            origem='movimentacao',
            tipo_prazo='impugnacao_embargos_execucao',
            prazo_dias=15,
            tempestivo=False,
            seguranca_juizo='nenhuma',
            certidao_path=str(self.preview),
        )
        plano = montar_plano(
            registro,
            self.user,
            processo_url=(
                'https://projudi.tjba.jus.br/projudi/listagens/'
                'DadosProcesso?numeroProcesso=12345678901234'),
        )
        self.assertEqual(plano['situacao'], 'embargos_intempestivos')
        self.assertFalse(plano['pode_intimar'])
        self.assertEqual(plano['observacao_intimacao'], '')
        self.assertEqual(
            plano['observacao_juntada'],
            'Certifico a INTEMPESTIVIDADE dos Embargos/Impugnação à '
            'Execução - sem intimação.',
        )

    @patch(
        'projudi.movimentacao_service.MovimentacaoService.executar_com_intimacao',
        return_value=True,
    )
    @patch(
        'projudi.juntar_service.executar_juntada',
        return_value=(True, SimpleNamespace(id=11)),
    )
    def test_executar_juntada_e_intimacao_inominado(self, juntar, intimar):
        from projudi.juntar_service import executar_juntada_e_intimacao

        registro = SimpleNamespace(
            processo='0000005-55.2026.8.05.0191',
            tipo_prazo='inominado',
        )
        plano = {
            'pode_intimar': True,
            'ja_juntada': False,
            'observacao_intimacao': (
                'Intime(m)-se o(s) recorrido(s) para contrarrazões.'),
            'proc_projudi': '12345678901234',
            'prazo_codigo': '3',
            'motivo_intimacao': '3',
            'polo': 'res',
        }
        ok, record, intimacao_ok, erro = executar_juntada_e_intimacao(
            registro, self.user, plano=plano)
        self.assertTrue(ok)
        self.assertEqual(record.id, 11)
        self.assertTrue(intimacao_ok)
        self.assertEqual(erro, '')
        juntar.assert_called_once()
        intimar.assert_called_once()
        kwargs = intimar.call_args.kwargs
        self.assertEqual(kwargs['prazo_intimacao'], '3')
        self.assertEqual(kwargs['polo_intimacao'], 'res')
        self.assertIn('recorrido', kwargs['observacao'])

    @patch(
        'projudi.movimentacao_service.MovimentacaoService.executar_com_intimacao',
        return_value=True,
    )
    @patch(
        'projudi.juntar_service.executar_juntada',
        return_value=(True, SimpleNamespace(id=10)),
    )
    def test_executar_juntada_e_intimacao(self, juntar, intimar):
        from projudi.juntar_service import executar_juntada_e_intimacao

        registro = SimpleNamespace(
            processo='0000005-55.2026.8.05.0191',
            tipo_prazo='impugnacao_embargos_execucao',
        )
        plano = {
            'pode_intimar': True,
            'ja_juntada': False,
            'observacao_intimacao': (
                'Intime-se o(a) embargado(a) para manifestação.'),
            'proc_projudi': '12345678901234',
            'prazo_codigo': '4',
            'motivo_intimacao': '3',
            'polo': 'autores',
            'enviar_mp': True,
            'cod_nucleo_mp': '31',
            'tipo_parecer_mp': '6',
            'prazo_mp': '5',
        }
        ok, record, intimacao_ok, erro = executar_juntada_e_intimacao(
            registro, self.user, plano=plano)
        self.assertTrue(ok)
        self.assertEqual(record.id, 10)
        self.assertTrue(intimacao_ok)
        self.assertEqual(erro, '')
        juntar.assert_called_once()
        intimar.assert_called_once()
        kwargs = intimar.call_args.kwargs
        self.assertEqual(kwargs['prazo_intimacao'], '4')
        self.assertEqual(kwargs['polo_intimacao'], 'autores')
        self.assertEqual(kwargs['proc_projudi'], '12345678901234')
        self.assertTrue(kwargs['envia_mp'])
        self.assertEqual(kwargs['cod_nucleo_mp'], '31')
        self.assertEqual(kwargs['tipo_parecer_mp'], '6')
        self.assertEqual(kwargs['prazo_mp'], '5')

    @patch('projudi.juntar_views.executar_juntada')
    def test_juntar_localizador(self, juntar):
        registro = PrazoDjenRecord.objects.create(
            processo='0000014-14.2026.8.05.0191',
            origem='movimentacao',
            tipo_prazo='impugnacao_embargos_execucao',
            prazo_dias=15,
            seguranca_juizo='parcial',
            tipo_localizador='15286',
            localizador='1',
            certidao_path=str(self.preview),
        )
        juntar.return_value = (True, SimpleNamespace(id=600))
        resposta = self.client.post(
            reverse('projudi:certidao_juntar_intimar',
                    args=[registro.id]),
            {
                'acao': 'juntar_localizador',
                'processo_url': (
                    'https://projudi.tjba.jus.br/projudi/listagens/'
                    'DadosProcesso?numeroProcesso=12345678901234'),
                'polo': 'autores',
                'prazo': '15',
                'confirmo': 'on',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'juntada com localizador')
        juntar.assert_called_once()

    @patch('projudi.juntar_views.executar_juntada')
    def test_juntar_contadoria(self, juntar):
        registro = PrazoDjenRecord.objects.create(
            processo='0000015-15.2026.8.05.0191',
            origem='movimentacao',
            tipo_prazo='impugnacao_embargos_execucao',
            prazo_dias=15,
            seguranca_juizo='parcial',
            certidao_path=str(self.preview),
        )
        juntar.return_value = (True, SimpleNamespace(id=700))
        resposta = self.client.post(
            reverse('projudi:certidao_juntar_intimar',
                    args=[registro.id]),
            {
                'acao': 'juntar_contadoria',
                'processo_url': (
                    'https://projudi.tjba.jus.br/projudi/listagens/'
                    'DadosProcesso?numeroProcesso=12345678901234'),
                'polo': 'autores',
                'prazo': '15',
                'confirmo': 'on',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'autos remetidos à contadoria')
        self.assertTrue(juntar.call_args.kwargs.get('enviar_contador'))

    @patch('projudi.juntar_views.executar_conclusao')
    @patch('projudi.juntar_views.executar_juntada')
    def test_juntar_conclusao(self, juntar, conclusao):
        registro = PrazoDjenRecord.objects.create(
            processo='0000016-16.2026.8.05.0191',
            origem='movimentacao',
            tipo_prazo='impugnacao_embargos_execucao',
            prazo_dias=15,
            seguranca_juizo='parcial',
            certidao_path=str(self.preview),
        )
        juntar.return_value = (True, SimpleNamespace(id=800))
        conclusao.return_value = (True, SimpleNamespace(id=801))
        resposta = self.client.post(
            reverse('projudi:certidao_juntar_intimar',
                    args=[registro.id]),
            {
                'acao': 'juntar_conclusao',
                'processo_url': (
                    'https://projudi.tjba.jus.br/projudi/listagens/'
                    'DadosProcesso?numeroProcesso=12345678901234'),
                'polo': 'autores',
                'prazo': '15',
                'tipo_conclusao': '18',
                'confirmo': 'on',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'conclusão ao Juiz')
        conclusao.assert_called_once()

    @patch('projudi.juntar_views.executar_juntada')
    def test_so_certificar_nao_envia_ao_projudi(self, executar):
        registro = PrazoDjenRecord.objects.create(
            processo='0000013-13.2026.8.05.0191',
            origem='movimentacao',
            tipo_prazo='impugnacao_embargos_execucao',
            prazo_dias=15,
            tempestivo=True,
            seguranca_juizo='parcial',
            certidao_path=str(self.preview),
        )
        resposta = self.client.post(
            reverse('projudi:certidao_juntar_intimar',
                    args=[registro.id]),
            {
                'acao': 'so_certificar',
                'processo_url': (
                    'https://projudi.tjba.jus.br/projudi/listagens/'
                    'DadosProcesso?numeroProcesso=12345678901234'),
                'polo': 'autores',
                'prazo': '15',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'mantida apenas no controle interno')
        executar.assert_not_called()

    @patch('projudi.juntar_views.agendar_pos_intimacao')
    @patch('projudi.juntar_views.executar_juntada_e_intimacao')
    def test_agenda_acoes_depois_da_intimacao(self, juntar, agendar):
        from datetime import date

        registro = PrazoDjenRecord.objects.create(
            processo='0000006-66.2026.8.05.0191',
            origem='movimentacao',
            tipo_prazo='impugnacao_embargos_execucao',
            prazo_dias=15,
            tempestivo=True,
            seguranca_juizo='integral',
            tipo_localizador='15286',
            localizador='1',
            certidao_path=str(self.preview),
        )
        juntar.return_value = (True, SimpleNamespace(id=200), True, '')
        agendar.return_value = (
            date(2026, 12, 24),
            [SimpleNamespace(get_tipo_display=lambda: 'Localizador')],
        )
        resposta = self.client.post(
            reverse('projudi:certidao_juntar_intimar',
                    args=[registro.id]),
            {
                'acao': 'juntar_intimar',
                'processo_url': (
                    'https://projudi.tjba.jus.br/projudi/listagens/'
                    'DadosProcesso?numeroProcesso=12345678901234'),
                'polo': 'autores',
                'prazo': '15',
                'agendar_localizador': 'on',
                'agendar_contadoria': 'on',
                'fazer_conclusao': 'on',
                'tipo_conclusao': '18',
                'juiz_conclusao': '41201',
                'confirmo': 'on',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'agendada(s) para 24/12/2026')
        agendar.assert_called_once()
        args, kwargs = agendar.call_args
        self.assertEqual(
            args[2], ['localizador', 'contadoria', 'conclusao'])
        self.assertEqual(kwargs['tipo_localizador'], '15286')
        self.assertEqual(kwargs['localizador'], '1')
        self.assertEqual(kwargs['tipo_conclusao'], '18')
        self.assertEqual(kwargs['juiz_conclusao'], '41201')

    @patch('projudi.juntar_views.agendar_pos_intimacao')
    @patch('projudi.juntar_views.executar_juntada_e_intimacao')
    def test_agenda_somente_conclusao(self, juntar, agendar):
        from datetime import date

        registro = PrazoDjenRecord.objects.create(
            processo='0000012-12.2026.8.05.0191',
            origem='movimentacao',
            tipo_prazo='impugnacao_embargos_execucao',
            prazo_dias=15,
            tempestivo=True,
            seguranca_juizo='parcial',
            certidao_path=str(self.preview),
        )
        juntar.return_value = (True, SimpleNamespace(id=500), True, '')
        agendar.return_value = (
            date(2027, 1, 26),
            [SimpleNamespace(get_tipo_display=lambda: 'Conclusão ao Juiz')],
        )
        resposta = self.client.post(
            reverse('projudi:certidao_juntar_intimar',
                    args=[registro.id]),
            {
                'acao': 'juntar_intimar',
                'processo_url': (
                    'https://projudi.tjba.jus.br/projudi/listagens/'
                    'DadosProcesso?numeroProcesso=12345678901234'),
                'polo': 'autores',
                'prazo': '15',
                'fazer_conclusao': 'on',
                'tipo_conclusao': '18',
                'confirmo': 'on',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        args, _kwargs = agendar.call_args
        self.assertEqual(args[2], ['conclusao'])

    @patch('projudi.acoes_agendadas.data_decurso_intimacao')
    def test_agendar_pos_intimacao_cria_acoes(self, data_decurso):
        from datetime import date
        from projudi.acoes_agendadas import agendar_pos_intimacao
        from projudi.models import AcaoCertidaoAgendada

        data_decurso.return_value = date(2026, 12, 24)
        registro = PrazoDjenRecord.objects.create(
            processo='0000009-99.2026.8.05.0191',
            origem='movimentacao',
            tipo_prazo='impugnacao_embargos_execucao',
            prazo_dias=15,
            tempestivo=True,
        )
        data_ag, acoes = agendar_pos_intimacao(
            registro,
            self.user,
            ['localizador', 'contadoria', 'conclusao'],
            tipo_localizador='15286',
            localizador='1',
            tipo_conclusao='18',
            juiz_conclusao='41201',
        )
        self.assertEqual(data_ag, date(2026, 12, 24))
        self.assertEqual(len(acoes), 3)
        self.assertEqual(
            set(AcaoCertidaoAgendada.objects.filter(
                registro=registro).values_list('tipo', flat=True)),
            {'localizador', 'contadoria', 'conclusao'},
        )
        loc = AcaoCertidaoAgendada.objects.get(
            registro=registro, tipo='localizador')
        self.assertEqual(loc.tipo_localizador, '15286')
        self.assertEqual(loc.data_agendada, date(2026, 12, 24))

    @patch('projudi.acoes_agendadas._processo_url',
           return_value='https://projudi/processo')
    @patch('projudi.movimentacao_service.MovimentacaoService')
    def test_executar_contadoria_usa_11383(self, service_cls, _url):
        from datetime import date
        from projudi.acoes_agendadas import executar_acao
        from projudi.models import AcaoCertidaoAgendada

        registro = PrazoDjenRecord.objects.create(
            processo='0000011-11.2026.8.05.0191',
            origem='movimentacao',
            tipo_prazo='impugnacao_embargos_execucao',
            prazo_dias=15,
        )
        acao = AcaoCertidaoAgendada.objects.create(
            registro=registro,
            tipo='contadoria',
            data_agendada=date(2026, 12, 24),
            user=self.user,
        )
        service = service_cls.return_value
        service.importar.return_value = SimpleNamespace(id=400)
        service.executar_requests.return_value = True
        ok = executar_acao(acao, self.user)
        self.assertTrue(ok)
        acao.refresh_from_db()
        self.assertEqual(acao.status, 'executada')
        kwargs = service.importar.call_args.kwargs
        self.assertEqual(kwargs['codigo_movimentacao'], '11383')
        self.assertTrue(
            service.executar_requests.call_args.kwargs['enviar_contador'])

    @patch('projudi.movimentacao_service.MovimentacaoService')
    def test_executar_conclusao_chama_11383(self, service_cls):
        from projudi.juntar_service import executar_conclusao

        service = service_cls.return_value
        service.importar.return_value = SimpleNamespace(id=300)
        service.executar_requests.return_value = True
        registro = SimpleNamespace(
            processo='0000007-77.2026.8.05.0191')
        plano = {
            'processo_url': (
                'https://projudi.tjba.jus.br/projudi/listagens/'
                'DadosProcesso?numeroProcesso=12345678901234'),
        }
        ok, record = executar_conclusao(
            registro, self.user, plano, tipo_conclusao='18')
        self.assertTrue(ok)
        self.assertEqual(record.id, 300)
        kwargs = service.importar.call_args.kwargs
        self.assertEqual(kwargs['codigo_movimentacao'], '11383')
        self.assertEqual(kwargs['descricao_movimentacao'], 'Conclusão')
        self.assertEqual(
            service.executar_requests.call_args.kwargs['conclusao'], '18')
        self.assertEqual(
            service.executar_requests.call_args.kwargs[
                'login_conclusao_pessoal'], '41201')

    @patch('projudi.juntar_views.executar_juntada')
    def test_juntar_sem_confirmacao_nao_executa(self, executar):
        resposta = self.client.post(
            reverse('projudi:certidao_juntar_intimar',
                    args=[self.registro.id]),
            {
                'acao': 'juntar',
                'processo_url': (
                    'https://projudi.tjba.jus.br/projudi/listagens/'
                    'DadosProcesso?numeroProcesso=12345678901234'),
                'polo': 'res',
                'prazo': '10',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Marque a confirmação')
        executar.assert_not_called()

    @patch('projudi.juntar_views.executar_juntada')
    def test_ja_juntada_bloqueia_nova_execucao(self, executar):
        MovimentacaoRecord.objects.create(
            processo=self.registro.processo,
            descricao_movimentacao='Certidão de Recurso Inominado (COJE)',
            status='cumprido',
        )
        resposta = self.client.post(
            reverse('projudi:certidao_juntar_intimar',
                    args=[self.registro.id]),
            {
                'acao': 'juntar',
                'processo_url': (
                    'https://projudi.tjba.jus.br/projudi/listagens/'
                    'DadosProcesso?numeroProcesso=12345678901234'),
                'polo': 'res',
                'prazo': '10',
                'confirmo': 'on',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'já juntada')
        executar.assert_not_called()


class MovimentacaoFluxoObservacaoTest(TestCase):
    """A 11383 de previsão exige a escolha explícita do fluxo."""

    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(
            email='teste-fluxo@local', password='x', first_name='Teste')
        self.client.force_login(self.user)
        self.record = MovimentacaoRecord.objects.create(
            processo='0000002-22.2026.8.05.0191',
            numero_processo_cnj='0000002-22.2026.8.05.0191',
            act_verb='certifique-se',
            categoria='registro',
            origem='movimentacao',
            codigo_movimentacao='11383',
            descricao_movimentacao=(
                'Observação de Previsão de Trânsito em Julgado'),
            observacao='Certifico a previsão do trânsito.',
            status='pendente',
            user=self.user,
        )
        self.url = reverse(
            'projudi:movimentacao_executar', args=[self.record.id])

    def test_11383_previsao_exige_fluxo(self):
        self.assertTrue(self.record.permite_fluxo_observacao)
        with patch(
                'projudi.movimentacao_views.MovimentacaoService') as svc:
            self.client.post(self.url, {})
            svc.return_value.executar_requests.assert_not_called()
            svc.return_value.executar.assert_not_called()

    def test_fluxo_somente_observacao(self):
        with patch(
                'projudi.movimentacao_views.MovimentacaoService') as svc:
            svc.return_value.executar_requests.return_value = True
            self.client.post(self.url, {'fluxo': 'observacao'})
            kwargs = svc.return_value.executar_requests.call_args.kwargs
            self.assertNotIn('intimar', kwargs)
            self.assertNotIn('conclusao', kwargs)

    def test_fluxo_observacao_e_conclusao(self):
        with patch(
                'projudi.movimentacao_views.MovimentacaoService') as svc:
            svc.return_value.executar_requests.return_value = True
            self.client.post(self.url, {'fluxo': 'conclusao'})
            kwargs = svc.return_value.executar_requests.call_args.kwargs
            self.assertEqual(kwargs['conclusao'], '18')
            self.assertEqual(
                kwargs['login_conclusao_pessoal'], '41201')

    @patch('projudi.transito_julgado_service.TransitoJulgadoService.analisar')
    def test_fluxo_intimacao_so_eletronicas(self, analisar):
        analisar.return_value = {
            'partes': [
                {'nome': 'AUTOR ELETRONICO', 'eletronico': True},
                {'nome': 'REU SEM EMAIL', 'eletronico': False},
            ],
        }
        with patch(
                'projudi.movimentacao_views.MovimentacaoService') as svc:
            svc.return_value.executar_requests.return_value = True
            self.client.post(self.url, {'fluxo': 'intimar'})
            kwargs = svc.return_value.executar_requests.call_args.kwargs
            self.assertTrue(kwargs['intimar'])
            self.assertEqual(
                kwargs['partes_intimar'], ['AUTOR ELETRONICO'])
