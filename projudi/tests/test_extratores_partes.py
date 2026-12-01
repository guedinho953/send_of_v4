"""Testes unitários dos extratores de partes do Projudi."""

from django.test import SimpleTestCase

from projudi.evento_processo_service import (
    extrair_parte_intimada, extrair_recorrente_movs,
    extrair_recorrido_movs,
)


class ExtratoresPartesTest(SimpleTestCase):
    def test_extrai_parte_de_intimacao_expedida(self):
        texto = (
            'Intimação expedido(a) (P/ Advgs. de BANCO BRADESCO S A) '
            'Prazo: 10 dias;'
        )
        self.assertEqual(
            extrair_parte_intimada(texto),
            'BANCO BRADESCO S A',
        )

    def test_extrai_parte_de_disponibilizacao_djen(self):
        texto = (
            'Disponibilização no Diário da Justiça Eletrônico em '
            '(20/11/26) para BANCO BRADESCO S A *Referente ao evento '
            'Juntada de Intimação 18/11/26'
        )
        self.assertEqual(
            extrair_parte_intimada(texto),
            'BANCO BRADESCO S A',
        )

    def test_extrai_recorrente_e_recorrido(self):
        movs = [
            {
                'texto': (
                    'Recurso Inominado interposto pela recorrente '
                    'BRAZA BANK S A BANCO DE CAMBIO, se apresenta '
                    'tempestivo.'
                ),
            },
            {
                'texto': (
                    'Intimação expedido(a) (Para WAGNER WANTUY DE BARROS '
                    'ALVES) Prazo: 10 dias;'
                ),
            },
            {
                'texto': (
                    'Intimação expedido(a) (P/ Advgs. de BANCO BRADESCO S A) '
                    'Prazo: 10 dias;'
                ),
            },
            {
                'texto': (
                    'Disponibilização no Diário da Justiça Eletrônico em '
                    '(20/11/26) para BANCO BRADESCO S A'
                ),
            },
        ]
        recorrente = extrair_recorrente_movs(movs)
        self.assertEqual(recorrente, 'BRAZA BANK S A BANCO DE CAMBIO')
        self.assertEqual(
            extrair_recorrido_movs(movs, recorrente),
            'BANCO BRADESCO S A',
        )
