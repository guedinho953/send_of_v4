"""Testes da ordenação das RAGs simples por compatibilidade."""

from types import SimpleNamespace

from django.test import SimpleTestCase

from projudi.views import (
    _ordenar_rags_por_compatibilidade, _preparar_rags_simples,
)


class OrdemRagsCompatibilidadeTest(SimpleTestCase):
    def _rag(self, pk, ato):
        return SimpleNamespace(
            id=pk,
            despacho_ato=ato,
            despacho_observacao='',
            cumprimentos=[],
            created_at=None,
        )

    def test_rag_mais_compativel_fica_primeiro(self):
        rags = [
            self._rag(1, 'Arquivem-se os autos'),
            self._rag(2, 'Intimação para pagar o débito em 15 dias'),
            self._rag(3, 'Intimação para apresentar contrarrazões'),
        ]
        preparadas = _preparar_rags_simples(rags)
        ordenadas = _ordenar_rags_por_compatibilidade(
            'Intimação para pagar o débito', preparadas)

        self.assertEqual(ordenadas[0]['id'], 2)
        self.assertGreater(ordenadas[0]['similaridade_pct'], 0)
        self.assertEqual([item['id'] for item in ordenadas], [2, 3, 1])

    def test_sem_compatibilidade_mantem_todas_as_rags(self):
        rags = [
            self._rag(1, 'Arquivem-se os autos'),
            self._rag(2, 'Publique-se a sentença'),
        ]
        preparadas = _preparar_rags_simples(rags)
        ordenadas = _ordenar_rags_por_compatibilidade(
            'Cite-se o réu', preparadas)

        self.assertEqual(len(ordenadas), 2)
        self.assertEqual(
            [item['id'] for item in ordenadas], [2, 1])
