"""Testes da carta de adjudicação (parser de bens e documento)."""

from unittest.mock import Mock

from django.template.loader import render_to_string
from django.test import SimpleTestCase, TestCase

from projudi.carta_adjudicacao_service import (
    CartaAdjudicacaoService,
    _limpar_nome,
    _numero_processo_exibicao,
    bens_para_texto,
    parse_bens,
    parse_total,
)


BENS = """02; Ar Condicionado Split Gree 12000, 220w, pouco usado; 2.800,00
01; Mesa Diretor office com armário lateral, semi-novo; 1.000,00
03; Ventiladores cor preta, marca Ventisol, bom estado; 750,00
"""


class CartaAdjudicacaoBensTest(SimpleTestCase):
    def test_parse_bens_formato_manual(self):
        itens = parse_bens(BENS)
        self.assertEqual(len(itens), 3)
        self.assertEqual(itens[0]['quantidade'], 2)
        self.assertEqual(itens[0]['valor'], 2800.0)
        self.assertEqual(
            sum(i['valor'] for i in itens), 4550.0)
        self.assertEqual(itens[2]['valor_fmt'], '750,00')

    def test_parse_bens_aceita_linha_de_pdf(self):
        itens = parse_bens(
            '02 Ar Condicionado Split Gree 12000 R$ 2.800,00\n')
        self.assertEqual(len(itens), 1)
        self.assertEqual(itens[0]['quantidade'], 2)
        self.assertEqual(itens[0]['valor'], 2800.0)

    def test_parse_bens_multilinha_e_total_do_documento(self):
        texto = (
            '02 Ar Condicionado Split Gree 12000,\n'
            '220w, pouco usado\n'
            'R$ 2.800,00\n'
            '01 Mesa Diretor office\n'
            'R$ 1.000,00\n'
            'Valor total da AVALIAÇÃO do(s) bem(ns): R$ 4.550,00\n'
        )
        itens = parse_bens(texto)
        self.assertEqual(len(itens), 2)
        self.assertEqual(itens[0]['descricao'],
                         'Ar Condicionado Split Gree 12000, 220w, pouco usado')
        self.assertEqual(parse_total(texto), 4550.0)

    def test_bens_para_texto_roundtrip(self):
        itens = parse_bens(BENS)
        texto = bens_para_texto(itens)
        self.assertIn('02; Ar Condicionado', texto)
        self.assertEqual(len(parse_bens(texto)), 3)

    def test_limpa_sufixo_processos_distribuidos(self):
        self.assertEqual(
            _limpar_nome('JOSE LEONICIO RODRIGUES LIMA'
                         'Processo(s) Distribuído(s)'),
            'JOSE LEONICIO RODRIGUES LIMA',
        )

    def test_documento_renderiza_bens_e_valores(self):
        html = render_to_string(
            'projudi/carta_adjudicacao_documento.html',
            {
                'processo': '0001870-06.2025.8.05.0191',
                'exequente': 'JOSE LEONICIO RODRIGUES LIMA',
                'executado': 'UNIVERSO ASSOCIACAO',
                'bens': parse_bens(BENS),
                'valor_total': '4.550,00',
                'valor_extenso': 'Quatro mil, quinhentos e cinquenta reais',
                'cidade': 'Paulo Afonso',
                'data': '30/11/2026',
                'juiz': 'MARTINHO FERRAZ DA NÓBREGA JUNIOR',
                'destinatario': 'JOSE LEONICIO RODRIGUES LIMA',
                'endereco': 'Rua Veneza, 572, Paulo Afonso/BA',
            },
        )
        self.assertIn('CARTA DE ADJUDICAÇÃO', html)
        self.assertIn('Ar Condicionado Split', html)
        self.assertIn('R$ 4.550,00', html)
        self.assertIn('JOSE LEONICIO', html)

    def test_mandado_entrega_reutiliza_bens_da_carta(self):
        bens = parse_bens(BENS)
        html = render_to_string(
            'projudi/mandado_entrega_documento.html',
            {
                'processo': '0001870-06.2025.8.05.0191',
                'exequente': 'JOSE LEONICIO RODRIGUES LIMA',
                'executado': 'UNIVERSO ASSOCIACAO',
                'bens': bens,
                'valor_total': '4.550,00',
                'valor_extenso': 'Quatro mil, quinhentos e cinquenta reais',
                'cidade': 'Paulo Afonso',
                'data': '30/11/2026',
                'juiz': 'MARTINHO FERRAZ DA NÓBREGA JUNIOR',
                'destinatario': 'UNIVERSO ASSOCIACAO',
                'endereco': 'Avenida Augusto Maynard, 475, Aracaju/SE',
            },
        )
        self.assertIn('MANDADO DE ENTREGA', html)
        self.assertIn('Ar Condicionado Split', html)
        self.assertIn('R$ 4.550,00', html)
        self.assertIn('UNIVERSO ASSOCIACAO', html)

    def test_usa_ultimo_valor_quando_linha_tem_unitario_e_total(self):
        itens = parse_bens(
            '02 Ar Condicionado valor unitário R$ 1.400,00 '
            'valor total R$ 2.800,00')
        self.assertEqual(len(itens), 1)
        self.assertEqual(itens[0]['valor'], 2800.0)

    def test_numero_processo_so_digitos_vira_cnj(self):
        self.assertEqual(
            _numero_processo_exibicao('00000011120268050191'),
            '0000001-11.2026.8.05.0191',
        )


class BensPorProcessoTest(TestCase):
    def test_escolhe_cache_mais_completo_do_processo(self):
        from projudi.models import BensEventoAdjudicacao

        numero = '0001870-06.2025.8.05.0191'
        BensEventoAdjudicacao.objects.create(
            processo=numero,
            evento='1',
            pagina=1,
            bens_texto='01; Item único; 100,00',
            valor_total='100,00',
        )
        BensEventoAdjudicacao.objects.create(
            processo=numero,
            evento='72',
            pagina=28,
            bens_texto=BENS,
            valor_total='4.550,00',
        )
        service = CartaAdjudicacaoService(Mock())
        dados = service.bens_do_processo(numero)
        self.assertEqual(len(dados['bens']), 3)
        self.assertEqual(dados['valor_total'], '4.550,00')
