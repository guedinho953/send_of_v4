"""Testes do importador de espelho do Projudi (PDF + HTML)."""

import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from projudi.processo_snapshot import (
    ler_html, ler_pdf, montar_snapshot, salvar_snapshot,
)


HTML = """<html><body>
<p>Processo nº 0000001-11.2026.8.05.0191</p>
<p>Classe: Procedimento do Juizado Especial Cível</p>
<p>Assunto: Indenização</p>
<table>
<tr><td>2</td><td>Distribuído</td><td>02/12/2026</td><td>SISTEMA</td></tr>
<tr><td>2</td><td>Distribuído por sorteio</td><td>02/12/2026</td><td>SISTEMA</td></tr>
<tr><td>1</td><td>Recebido</td><td>01/12/2026</td><td>SERVIDOR</td></tr>
</table>
<a href="/projudi/listagens/DownloadArquivo?arquivo=123">Petição</a>
</body></html>"""


class ProcessoSnapshotTest(SimpleTestCase):
    def test_html_extrai_eventos_e_documentos(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / 'espelho.html'
            caminho.write_text(HTML, encoding='utf-8')
            dados = ler_html(caminho)
        self.assertEqual(dados['processo'], '0000001-11.2026.8.05.0191')
        self.assertEqual(dados['classe'], 'Procedimento do Juizado Especial Cível')
        self.assertEqual(len(dados['eventos']), 2)
        self.assertEqual(dados['eventos'][0]['evento'], 2)
        self.assertIn('sorteio', dados['eventos'][0]['descricao'])
        self.assertEqual(dados['documentos'][0]['id'], '123')

    def test_pdf_extrai_metadados(self):
        import pymupdf

        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / 'processo.pdf'
            doc = pymupdf.open()
            pagina = doc.new_page()
            pagina.insert_text((72, 72), (
                'Processo nº 0000001-11.2026.8.05.0191\n'
                'Classe: Procedimento do Juizado Especial Cível\n'
                'Assunto: Indenização\n'
                'Data da Distribuição: 27/01/2016'
            ))
            doc.save(caminho)
            doc.close()
            dados = ler_pdf(caminho)
        self.assertEqual(dados['processo'], '0000001-11.2026.8.05.0191')
        self.assertEqual(dados['paginas'], 1)
        self.assertIn('Juizado Especial Cível', dados['classe'])

    def test_salva_snapshot(self):
        with tempfile.TemporaryDirectory() as pasta:
            html = Path(pasta) / 'espelho.html'
            html.write_text(HTML, encoding='utf-8')
            dados = montar_snapshot(html=html)
            destino = Path(pasta) / 'saida'
            caminhos = salvar_snapshot(dados, destino)
            self.assertTrue(Path(caminhos['snapshot']).is_file())
            self.assertTrue(Path(caminhos['eventos']).is_file())
            self.assertIn('evento;data;descricao', Path(
                caminhos['eventos']).read_text(encoding='utf-8-sig'))
