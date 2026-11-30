"""Testes dos tokens de polo em `partes_intimar`."""

from django.test import SimpleTestCase

from projudi.movimentacao_service import expandir_partes_intimar


class ExpandirPartesIntimarTest(SimpleTestCase):
    def test_token_autoras_expande_para_todos_os_autores(self):
        self.assertEqual(
            expandir_partes_intimar(
                ['__AUTORAS__', 'INBURSA'],
                ['MARIA', 'JOSE'],
                ['BANCO X'],
            ),
            ['MARIA', 'JOSE', 'INBURSA'],
        )

    def test_token_exequentes_expande_para_todos_os_exequentes(self):
        self.assertEqual(
            expandir_partes_intimar(
                ['__EXEQUENTES__'],
                ['EXEQUENTE 1', 'EXEQUENTE 2'],
                [],
            ),
            ['EXEQUENTE 1', 'EXEQUENTE 2'],
        )

    def test_token_reus_expande_para_todos_os_reus(self):
        self.assertEqual(
            expandir_partes_intimar(
                ['__REUS__'],
                [],
                ['REU A', 'REU B'],
            ),
            ['REU A', 'REU B'],
        )

    def test_nome_comum_nao_eh_alterado(self):
        self.assertEqual(
            expandir_partes_intimar(['INBURSA'], ['MARIA'], ['BANCO X']),
            ['INBURSA'],
        )

    def test_remove_duplicados(self):
        self.assertEqual(
            expandir_partes_intimar(
                ['__AUTORAS__', 'MARIA'],
                ['MARIA'],
                [],
            ),
            ['MARIA'],
        )

    def test_none_continua_none(self):
        self.assertIsNone(
            expandir_partes_intimar(None, ['MARIA'], ['REU']))
