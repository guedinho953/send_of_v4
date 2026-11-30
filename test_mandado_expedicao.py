"""Testes da fila de expedição de mandados (parser do CumprimentoCartorio)."""

from datetime import date
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, TestCase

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
    def __init__(self):
        self.last_url = ''

    def get(self, url, *args, **kwargs):
        self.last_url = url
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

    def test_lista_carta_adjudicacao_usa_url_e_prefixo_proprios(self):
        service = MandadoService(Mock())
        service.projudi_service = Mock()
        session = FakeSession()
        service.projudi_service._get_session_from_cookie_jar.return_value = (
            session)

        itens = service.listar_pendentes_projudi(tipo='cartaAdju')

        self.assertIn('tipo=cartaAdju', session.last_url)
        self.assertEqual(itens[0]['numero_mandado'], 'CA-987654')
        self.assertEqual(itens[0]['tipo_cumprimento'], 'cartaAdju')


class FakeProcessPage:
    status_code = 200
    text = '<html>processo</html>'


class FakeProcessSession:
    def get(self, *args, **kwargs):
        return FakeProcessPage()


class FakeParser:
    soup = None

    def __init__(self, html):
        pass

    def extrair_movimentacoes(self):
        return ([{
            'evento': '126',
            'ato': 'DECISÃO - COMPLEMENTAÇÃO DA SEGURANÇA DO JUÍZO',
            'observacao': (
                'Converto o feito em diligência para determinar a '
                'intimação da parte embargante para complementar a '
                'segurança do Juízo no valor de R$ 771,66.'),
            'data_obj': date(2026, 11, 30),
            'data_texto': '30/11/26',
            'autor': 'MARTINHO FERRAZ DA NOBREGA JUNIOR',
            'documentos': [
                {'nome': 'Petição inicial', 'url': 'http://x/doc1'},
                {'nome': 'Planilha de cálculos', 'url': 'http://x/doc2'},
                {'nome': 'Documento ignorado', 'url': 'http://x/doc3'},
            ],
        }], [])

    def extrair_partes(self, soup):
        return [{
            'nome': 'FULANO DE TAL',
            'tipo': 'EXECUTADO',
            'logradouro': 'Rua das Flores',
            'numero': '100',
            'bairro': 'Centro',
            'cidade': 'Paulo Afonso',
            'uf': 'BA',
            'cep': '48600-000',
            'email': 'fulano@example.com',
            'tel': '(75) 99999-9999',
        }]


class MandadoPreviewServiceTest(TestCase):
    def setUp(self):
        from processes.models import DocumentTemplate

        self.template = DocumentTemplate.objects.create(
            name='Mandado — cópia da decisão (teste)',
            template_type='mandado',
            html_template=(
                '<div>{{ processo }}|{{ decisao }}|{{ despacho_autor }}'
                '|{{ parte.nome }}|{{ parte.endereco }}'
                '|{{ servidor_nome }}'
                '{% for d in documentos %}|{{ d.titulo }}:{{ d.texto }}'
                '{% endfor %}</div>'
            ),
            active=True,
        )

    def test_monta_mandado_com_ultimo_despacho_e_endereco(self):
        from processes.models import DocumentTemplate

        service = MandadoService(Mock())
        service.projudi_service = Mock()
        service.projudi_service._get_session_from_cookies.return_value = (
            FakeProcessSession(), {})

        def fake_texto(session, url):
            if url.endswith('doc1'):
                return 'DOCUMENTO UM — petição inicial.'
            if url.endswith('doc2'):
                return 'DOCUMENTO DOIS — planilha de cálculos.'
            return 'DOCUMENTO QUE NÃO DEVE ENTRAR.'

        service._texto_documento = fake_texto

        user = Mock()
        user.get_full_name.return_value = 'IVAN GUEDES'
        item = {
            'url_processo': (
                'https://projudi.tjba.jus.br/projudi/listagens/'
                'DadosProcesso?numeroProcesso=41020260000001'),
            'numero_processo_cnj': '0000001-11.2026.8.05.0191',
            'parte_nome': 'FULANO DE TAL',
        }

        with patch(
                'projudiProcessNavigator.ProcessoParser', FakeParser):
            dados = service.montar_mandado_da_fila(item, user)

        self.assertIn('0000001-11.2026.8.05.0191', dados['html'])
        self.assertIn('R$ 771,66', dados['html'])
        self.assertIn('MARTINHO FERRAZ', dados['html'])
        self.assertIn('FULANO DE TAL', dados['html'])
        self.assertIn('Rua das Flores', dados['html'])
        self.assertIn('IVAN GUEDES', dados['html'])
        self.assertIn('DOCUMENTO UM', dados['html'])
        self.assertIn('DOCUMENTO DOIS', dados['html'])
        self.assertNotIn('DOCUMENTO QUE NÃO DEVE ENTRAR', dados['html'])
        self.assertEqual(len(dados['documentos']), 2)
