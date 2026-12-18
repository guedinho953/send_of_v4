"""Testes de exportação/importação do calendário e contador de prazo."""

import json
import tempfile
from datetime import date
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase

from accounts.models import Tenant
from projudi.models import Feriado, SuspensaoPrazo


class CalendarioExportTest(TestCase):
    def setUp(self):
        self.origem = Tenant.objects.create(
            name='Tenant Origem Calendario', cnpj='55.555.555/0001-55')
        self.destino = Tenant.objects.create(
            name='Tenant Destino Calendario', cnpj='66.666.666/0001-66')
        self.feriado = Feriado.objects.create(
            tenant=self.origem,
            nome='Feriado Municipal Teste',
            tipo='unico',
            escopo='comarca',
            data=date(2026, 8, 10),
        )
        self.suspensao = SuspensaoPrazo.objects.create(
            tenant=self.origem,
            nome='Suspensão Teste',
            tipo='ponto_facultativo',
            escopo='comarca',
            data_inicio=date(2026, 6, 29),
            data_fim=date(2026, 6, 30),
        )

    def test_exporta_e_importa_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            arquivo = Path(tmp) / 'calendario.json'
            call_command(
                'exportar_calendario_prazo',
                tenant_id=self.origem.id,
                saida=str(arquivo),
                stdout=StringIO(),
            )
            dados = json.loads(arquivo.read_text(encoding='utf-8'))
            self.assertEqual(len(dados['feriados']), 1)
            self.assertEqual(len(dados['suspensoes']), 1)

            call_command(
                'importar_calendario_prazo',
                arquivo=str(arquivo),
                tenant_id=self.destino.id,
                stdout=StringIO(),
            )
            self.assertTrue(Feriado.objects.filter(
                tenant=self.destino,
                nome='Feriado Municipal Teste',
                data=date(2026, 8, 10),
            ).exists())
            self.assertTrue(SuspensaoPrazo.objects.filter(
                tenant=self.destino,
                nome='Suspensão Teste',
                data_inicio=date(2026, 6, 29),
                data_fim=date(2026, 6, 30),
            ).exists())

    def test_gera_html_offline_com_calendario_e_contador(self):
        with tempfile.TemporaryDirectory() as tmp:
            arquivo = Path(tmp) / 'calendario.html'
            call_command(
                'exportar_calendario_prazo_offline',
                tenant_id=self.origem.id,
                saida=str(arquivo),
                stdout=StringIO(),
            )
            html = arquivo.read_text(encoding='utf-8')
            self.assertIn('Calendário Forense e Contador de Prazo', html)
            self.assertIn('Contador de prazo', html)
            self.assertIn('Configurar feriados e suspensões', html)
            self.assertIn('Feriado Municipal Teste', html)
            self.assertIn('Suspensão Teste', html)
            self.assertIn('const DADOS =', html)
            self.assertIn('configuracao_calendario_prazo.json', html)
