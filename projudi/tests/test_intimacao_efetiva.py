"""Testes de intimação efetiva e prazo do recurso inominado."""

from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from accounts.models import Tenant
from projudi.evento_processo_service import localizar_intimacao_do_processo
from projudi.peticao_service import (
    PeticaoQueueService, _intimacao_efetiva,
)


class IntimacaoEfetivaTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant Intimação', cnpj='44.444.444/0001-44')
        self.user = get_user_model().objects.create_user(
            email='intimacao@local', password='x', tenant=self.tenant)

    def test_solicitacao_e_expedicao_pendente_nao_sao_efetivas(self):
        self.assertFalse(_intimacao_efetiva(
            '41 Solicitada a Expedição de Intimação (Para WAGNER) '
            '16/11/26'
        ))
        self.assertFalse(_intimacao_efetiva(
            '42 Intimação expedido(a) (P/ Advgs. de PARTE) '
            'Aguardando disponibilização no DJEN 16/11/26'
        ))
        self.assertFalse(_intimacao_efetiva(
            '44 Juntada de Outros Tipos de Documentos Para WAGNER '
            '16/11/26'
        ))

    def test_leitura_djen_e_ar_sao_efetivas(self):
        self.assertTrue(_intimacao_efetiva(
            'Intimação lido(a) (Para WAGNER) em 20/11/26'
        ))
        self.assertTrue(_intimacao_efetiva(
            'Disponibilização no Diário da Justiça Eletrônico - DJEN '
            'Disponibilização em (18/11/26) para WAGNER'
        ))
        self.assertTrue(_intimacao_efetiva(
            'Juntada de AR - Aviso de Recebimento 20/11/26'
        ))

    def test_evento_solicitado_nao_localiza_intimacao(self):
        movs = [
            {
                'evento': '41',
                'texto': (
                    '41 Solicitada a Expedição de Intimação '
                    '(Para WAGNER WANTUY DE BARROS ALVES) 16/11/26'
                ),
                'data': date(2026, 11, 16),
            },
            {
                'evento': '43',
                'texto': (
                    '43 Disponibilização no Diário da Justiça Eletrônico '
                    '- DJEN em (18/11/26) para OTICA VISAO LTDA'
                ),
                'data': date(2026, 11, 18),
            },
        ]
        with patch(
            'projudi.evento_processo_service.carregar_movimentacoes',
            return_value=movs,
        ):
            achado = localizar_intimacao_do_processo(
                self.user, 'https://exemplo/processo', '41',
                parte='WAGNER WANTUY DE BARROS ALVES',
            )
        self.assertIsNone(achado)

    def test_queue_nao_usa_intimacao_de_outra_parte(self):
        html = """
        <table>
          <tr><td>20</td><td>20 Intimação realizada em Cartório para
            WAGNER WANTUY DE BARROS ALVES</td><td>09/09/26</td></tr>
          <tr><td>39</td><td>39 Extinto o processo por inadmissibilidade
            do procedimento sumaríssimo</td><td>16/11/26</td></tr>
          <tr><td>41</td><td>41 Solicitada a Expedição de Intimação
            (Para WAGNER WANTUY DE BARROS ALVES)</td><td>16/11/26</td></tr>
          <tr><td>43</td><td>43 Disponibilização no DJEN em (18/11/26)
            para OTICA VISAO LTDA</td><td>18/11/26</td></tr>
        </table>
        """
        session = SimpleNamespace(
            get=lambda *args, **kwargs: SimpleNamespace(
                status_code=200, text=html,
            )
        )
        service = PeticaoQueueService(self.user)
        resultado = service._intimacao_da_sentenca(
            session,
            'https://exemplo/processo',
            date(2026, 12, 4),
            recorrente='WAGNER WANTUY DE BARROS ALVES',
        )
        self.assertEqual(resultado, {})
