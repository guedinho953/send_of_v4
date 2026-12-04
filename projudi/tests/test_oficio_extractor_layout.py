"""Testes do extrator de ofícios nos layouts antigo e atual do Projudi."""

from types import SimpleNamespace

from django.test import SimpleTestCase

from exemplo_refatoracao_oo import OficioExtractor
from projudi.oficio_service import OficioService


class OficioExtractorLayoutTest(SimpleTestCase):
    def test_extrai_layout_atual_times_new_roman(self):
        html = """
        <div style="font-family:'Times New Roman',serif; font-size:12pt;
                    max-width:750px; margin:0 auto;">
          <div>Ofício nº 265 - SEC</div>
          <div>Ref. ao Proc. nº 0000969-04.2026.8.05.0191 (nosso)</div>
          <div>E-mail: <strong>vcrim.serratalhada@tjpe.jus.br</strong></div>
          <div>Documento assinado eletronicamente</div>
        </div>
        """
        oficio = OficioExtractor().extrair_de_html(
            html=html,
            processo='41020261520929',
            urls={'url_oficio': 'https://exemplo/oficio'},
            processo_cnj='0000969-04.2026.8.05.0191',
        )
        self.assertIsNotNone(oficio)
        self.assertEqual(oficio.numero_oficio, '265/2026- SEC')
        self.assertEqual(
            oficio.email_destino, 'vcrim.serratalhada@tjpe.jus.br')
        self.assertIn('Ofício nº 265', oficio.texto_html)

    def test_extrai_layout_antigo_650_tahoma(self):
        html = """
        <div style="width: 650px; font-family: Tahoma;">
          <div>Ofício nº 242/2026 - SEC</div>
          <div>E-mail: ciap.pauloafonso@seap.ba.gov.br</div>
          <div>Documento assinado eletronicamente</div>
        </div>
        """
        oficio = OficioExtractor().extrair_de_html(
            html=html,
            processo='41020263745029',
            urls={'url_oficio': 'https://exemplo/oficio'},
            processo_cnj='0002422-34.2026.8.05.0191',
        )
        self.assertIsNotNone(oficio)
        self.assertEqual(oficio.numero_oficio, '242/2026- SEC')
        self.assertEqual(
            oficio.email_destino, 'ciap.pauloafonso@seap.ba.gov.br')


class VerificacaoJuntadaTest(SimpleTestCase):
    def _verificar(self, url, texto, status=200):
        resposta = SimpleNamespace(
            url=url, text=texto, status_code=status)
        return OficioService._verificar_sucesso_juntada(None, resposta)

    def test_sessao_expirada_nao_e_sucesso(self):
        ok, motivo, _ = self._verificar(
            'https://projudi/acoes/VerCumprimento',
            '<html>Sua sessão expirou. Faça login novamente.</html>',
        )
        self.assertFalse(ok)
        self.assertIn('sessao expirada', motivo.lower())

    def test_pagina_neutra_sem_confirmacao_nao_e_sucesso(self):
        ok, motivo, _ = self._verificar(
            'https://projudi/acoes/VerCumprimento',
            '<html><body>Página sem formulário e sem mensagem.</body></html>',
        )
        self.assertFalse(ok)
        self.assertIn('não foi possível confirmar', motivo.lower())

    def test_confirmacao_positiva_e_sucesso(self):
        ok, motivo, _ = self._verificar(
            'https://projudi/acoes/VerCumprimento',
            '<html>Movimentação incluída com sucesso.</html>',
        )
        self.assertTrue(ok)
        self.assertIn('movimentação incluída', motivo.lower())

    def test_redirect_para_processo_e_sucesso(self):
        ok, _, _ = self._verificar(
            'https://projudi/listagens/DadosProcesso?numeroProcesso=1',
            '<html></html>',
        )
        self.assertTrue(ok)
