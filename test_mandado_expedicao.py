"""Testes da fila de expedição de mandados (parser do CumprimentoCartorio)."""

from types import SimpleNamespace
from unittest.mock import Mock

from django.test import SimpleTestCase

from projudi.mandado_service import MandadoService


HTML = """
<html><body><table>
<tr class="tBranca">
  <td><input type="checkbox" disabled></td>
  <td>
    <a href="/projudi/listagens/DadosProcesso?numeroProcesso=41020260000001">
      0000001-11.2026.8.05.0191
    </a><br>JUIZ TESTE
  </td>
  <td>FULANO DE TAL</td>
  <td>Documento relativo</td>
  <td>Intimação Despacho</td>
  <td>30/11/26</td>
  <td>
    <form name="formCumprimento987654">
      <input type="hidden" name="codCumprimento" value="987654">
      <select name="codModelo">
        <option value="22822">CÍVEL - MANDADO - INTIMAÇÃO - DECISÃO</option>
      </select>
      <input type="hidden" name="gerarar" value="false">
    </form>
  </td>
</tr>
</table></body></html>
"""


class FakeResponse:
    status_code = 200
    text = HTML


class FakeSession:
    def get(self, *args, **kwargs):
        return FakeResponse()


class MandadoExpedicaoParserTest(SimpleTestCase):
    def test_lista_extrai_form_e_urls_de_expedicao(self):
        service = MandadoService(Mock())
        service.projudi_service = Mock()
        service.projudi_service._get_session_from_cookie_jar.return_value = (
            FakeSession())

        itens = service.listar_pendentes_projudi()

        self.assertEqual(len(itens), 1)
        item = itens[0]
        self.assertEqual(item['cod_cumprimento'], '987654')
        self.assertEqual(item['numero_mandado'], 'MAN-987654')
        self.assertEqual(
            item['numero_processo_cnj'], '0000001-11.2026.8.05.0191')
        self.assertEqual(item['processo'], '41020260000001')
        self.assertEqual(item['parte_nome'], 'FULANO DE TAL')
        self.assertEqual(item['tipo'], 'Intimação Despacho')
        self.assertIn('codCumprimento=987654', item['url_sem_ar'])
        self.assertIn('gerarar=false', item['url_sem_ar'])
        self.assertIn('gerarar=true', item['url_com_ar'])
