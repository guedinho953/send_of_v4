"""Testes da importação de processo offline pela interface."""

import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from projudi.processo_snapshot import ler_html


HTML = """<html><body>
<p>Processo nº 0000001-11.2026.8.05.0191</p>
<p>Classe: Procedimento do Juizado Especial Cível</p>
<p>Assunto: Indenização</p>
<table>
<tr><td>2</td><td>Distribuído</td><td>02/12/2026</td><td>SISTEMA</td></tr>
<tr><td>1</td><td>Recebido</td><td>01/12/2026</td><td>SERVIDOR</td></tr>
</table>
</body></html>"""


class ImportarProcessoViewTest(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.override = override_settings(BASE_DIR=self.tmp.name)
        self.override.enable()
        self.addCleanup(self.override.disable)
        User = get_user_model()
        self.user = User.objects.create_user(
            email='offline@local', password='x')
        self.client.force_login(self.user)

    def test_pagina_importar_abre(self):
        resposta = self.client.get(reverse('projudi:importar_processo'))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Importar processo')

    def test_importa_html_e_mostra_reconstrucao(self):
        arquivo = SimpleUploadedFile(
            'espelho.htm', HTML.encode('utf-8'), content_type='text/html')
        resposta = self.client.post(
            reverse('projudi:importar_processo'), {'html': arquivo})
        self.assertEqual(resposta.status_code, 302)
        self.assertIn(
            '0000001-11.2026.8.05.0191', resposta['Location'])

        detalhe = self.client.get(resposta['Location'])
        self.assertEqual(detalhe.status_code, 200)
        self.assertContains(detalhe, '0000001-11.2026.8.05.0191')
        self.assertContains(detalhe, 'Linha do tempo')
        self.assertContains(detalhe, 'Distribuído')

        html = self.client.get(
            reverse('projudi:processo_importado_html',
                    args=['0000001-11.2026.8.05.0191']))
        self.assertEqual(html.status_code, 200)
        self.assertIn('reconstruído offline', html.content.decode())

    def test_html_extrai_eventos(self):
        caminho = Path(self.tmp.name) / 'espelho.htm'
        caminho.write_text(HTML, encoding='utf-8')
        dados = ler_html(caminho)
        self.assertEqual(len(dados['eventos']), 2)
