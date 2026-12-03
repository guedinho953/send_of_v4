"""Teste da parte/embargante na certidão de embargos à execução."""

from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import Tenant
from processes.models import GeneratedDocument
from projudi.prazo_service import ResultadoPrazo


class CertidaoEmbargosParteTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant Embargos',
            cnpj='66.666.666/0001-66',
        )
        self.user = get_user_model().objects.create_user(
            email='embargos-teste@local',
            password='x',
            first_name='Servidor',
            tenant=self.tenant,
        )
        self.client.force_login(self.user)
        self.processo = '0003247-12.2025.8.05.0191'
        self.processo_url = (
            'https://projudi.tjba.jus.br/projudi/listagens/'
            'DadosProcesso?numeroProcesso=41020253996244'
        )

    def test_parte_vem_da_intimacao_e_rotulo_e_embargante(self):
        resultado = ResultadoPrazo(
            data_inicio=date(2026, 12, 1),
            prazo_dias=15,
            ultimo_dia=date(2026, 12, 22),
            data_decurso=date(2026, 12, 23),
            dias_contados=[
                date(2026, 12, 2),
                date(2026, 12, 3),
                date(2026, 12, 4),
            ],
            modo='uteis',
            data_publicacao=date(2026, 12, 1),
            data_inicio_contagem=date(2026, 12, 2),
        )
        intimacao = {
            'evento': '292',
            'data': date(2026, 12, 1),
            'meio': 'intimacao',
            'texto': (
                '292 Intimação (Para EMBARGANTE TESTE) '
                'Prazo: 15 dias'
            ),
            'parte': 'EMBARGANTE TESTE',
        }

        with patch(
            'projudi.certidao_peticao_views.CumprimentoService.'
            'contar_prazo_por_fluxo',
            return_value=resultado,
        ), patch(
            'projudi.evento_processo_service.'
            'localizar_intimacao_do_processo',
            return_value=intimacao,
        ):
            response = self.client.post(
                reverse('projudi:certidao_peticao_gerar'),
                {
                    'tipo': 'tempestividade_embargos_execucao',
                    'processo': self.processo,
                    'processo_url': self.processo_url,
                    'evento_impugnacao': '293',
                    'evento_intimacao': '292',
                    'data_protocolo': '01/12/2026',
                    'seguranca_juizo': 'integral',
                    'meio_intimacao': 'intimacao',
                },
            )

        self.assertEqual(response.status_code, 200)
        doc = GeneratedDocument.objects.order_by('-id').first()
        self.assertIsNotNone(doc)
        self.assertIn('EVENTO DA INTIMAÇÃO', doc.html_content)
        self.assertIn(
            '<strong>EMBARGANTE</strong> - EMBARGANTE TESTE',
            doc.html_content,
        )
        self.assertNotIn('PARTE - parte', doc.html_content)
