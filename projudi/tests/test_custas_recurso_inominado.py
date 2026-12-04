"""Testes da calculadora de custas do Recurso Inominado."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import Tenant
from projudi.custas_service import (
    calcular_preparo_recurso_inominado, detectar_fases_processo,
    faixa_por_valor_causa,
)


class CustasRecursoInominadoServiceTest(TestCase):
    def test_calcula_dois_dajes_para_causa_de_1000(self):
        r = calcular_preparo_recurso_inominado(Decimal('1000'))
        self.assertEqual(r['custas_processo'], Decimal('211.02'))
        self.assertEqual(r['recurso'], Decimal('616.30'))
        self.assertEqual(r['total'], Decimal('827.32'))
        self.assertEqual(r['codigo_custas'], '32069')
        self.assertEqual(r['codigo_recurso'], '40013')
        self.assertTrue(r['dois_dajes'])

    def test_calcula_causa_de_10000(self):
        r = calcular_preparo_recurso_inominado(Decimal('10000'))
        self.assertEqual(r['custas_processo'], Decimal('1310.32'))
        self.assertEqual(r['total'], Decimal('1926.62'))
        self.assertEqual(r['codigo_custas'], '32100')

    def test_calcula_faixa_final(self):
        r = calcular_preparo_recurso_inominado(Decimal('650000.01'))
        self.assertEqual(r['custas_processo'], Decimal('19506.88'))
        self.assertEqual(r['total'], Decimal('20123.18'))
        self.assertEqual(r['codigo_custas'], '32222')

    def test_gratuidade_zera_preparo(self):
        r = calcular_preparo_recurso_inominado(
            Decimal('10000'), gratuidade=True)
        self.assertTrue(r['gratuidade'])
        self.assertEqual(r['total'], Decimal('0.00'))
        self.assertFalse(r['dois_dajes'])

    def test_valor_invalido(self):
        with self.assertRaises(ValueError):
            calcular_preparo_recurso_inominado(Decimal('0'))

    def test_faixa_por_valor_limite(self):
        self.assertEqual(faixa_por_valor_causa(Decimal('1500.00')).codigo, '32069')
        self.assertEqual(faixa_por_valor_causa(Decimal('1500.01')).codigo, '32077')

    def test_deteccao_identifica_atos_cobraveis(self):
        from types import SimpleNamespace

        textos = [
            ('INTIMAÇÃO EXPEDIDO(A) PARA A PARTE', ''),
            ('JUNTADA DE AR - AVISO DE RECEBIMENTO', 'ar'),
            ('REMETIDOS OS AUTOS PARA VERIFICAR RETORNO DE AR', 'ar'),
            ('SOLICITADA A EXPEDIÇÃO DE MANDADO', 'mandado'),
            ('MANDADO EXPEDIDO(A) PENDENTE DE ASSINATURA', 'mandado'),
            ('MANDADO ASSINADO(A)', 'mandado'),
            ('MANDADO DEVOLVIDO - ENTREGUE AO DESTINATÁRIO', 'mandado'),
            ('AUTO DE PENHORA', ''),
            ('AVALIAÇÃO JUDICIAL', ''),
            ('CÁLCULO JUDICIAL', ''),
            ('PESQUISA SISBAJUD', ''),
            ('DESARQUIVAMENTO DOS AUTOS', ''),
            ('CARTA PRECATÓRIA EXPEDIDA', ''),
            ('ALVARÁ EXPEDIDO', ''),
            ('PUBLICAÇÃO DE EDITAL', ''),
            ('RESTAURAÇÃO DE AUTOS', ''),
            ('AUSÊNCIA DO AUTOR À AUDIÊNCIA', ''),
        ]
        movimentos = [
            SimpleNamespace(
                event_number=str(indice),
                act_description=texto,
                act_normalized='',
                observation='',
                communication_means=meio,
            )
            for indice, (texto, meio) in enumerate(textos, start=1)
        ]
        processo = SimpleNamespace(
            number='0000000-00.0000.8.05.0191',
            value=Decimal('10000'),
            movements=SimpleNamespace(all=lambda: movimentos),
        )

        detectado = detectar_fases_processo(processo)
        atos = detectado['atos']
        for chave in (
            'ar', 'mandado', 'penhora', 'avaliacao', 'calculo', 'pesquisa',
            'desarquivamento', 'carta_precatoria', 'alvara', 'edital',
            'restauracao',
        ):
            self.assertEqual(atos[chave], 1, chave)
        self.assertTrue(detectado['ausencia_autor'])

    def test_penhora_online_conta_como_pesquisa_e_nao_auto_penhora(self):
        from types import SimpleNamespace

        dados = [
            ('179', 'JUNTADA DE PENHORA ONLINE ORDENADA'),
            ('181', 'JUNTADA DE PENHORA ONLINE REALIZADA TOTAL'),
        ]
        movimentos = [
            SimpleNamespace(
                event_number=evento,
                act_description=texto,
                act_normalized='',
                observation='',
                communication_means='',
            )
            for evento, texto in dados
        ]
        processo = SimpleNamespace(
            number='0000000-00.0000.8.05.0191',
            value=Decimal('60720'),
            movements=SimpleNamespace(all=lambda: movimentos),
        )

        detectado = detectar_fases_processo(processo)
        self.assertEqual(detectado['atos']['penhora'], 0)
        self.assertEqual(detectado['atos']['pesquisa'], 1)

    def test_solicitacao_de_alvara_nao_cobra_expedicao(self):
        from types import SimpleNamespace

        dados = [
            ('214', 'DETERMINADA A EXPEDIÇÃO DO ALVARÁ DE LEVANTAMENTO'),
            ('219', 'DISPONIBILIZAÇÃO DJEN REFERENTE AO ALVARÁ'),
            ('243', 'JUNTADA DE PETIÇÃO DE SOLICITAÇÃO DE ALVARÁ'),
        ]
        movimentos = [
            SimpleNamespace(
                event_number=evento,
                act_description=texto,
                act_normalized='',
                observation='',
                communication_means='',
            )
            for evento, texto in dados
        ]
        processo = SimpleNamespace(
            number='0000000-00.0000.8.05.0191',
            value=Decimal('60720'),
            movements=SimpleNamespace(all=lambda: movimentos),
        )

        detectado = detectar_fases_processo(processo)
        self.assertEqual(detectado['atos']['alvara'], 0)

    def test_recurso_contra_decisao_dos_embargos_exige_decisao(self):
        from types import SimpleNamespace

        dados = [
            ('1', 'EMBARGOS DE EXECUÇÃO JULGADOS IMPROCEDENTES'),
            ('2', 'JUNTADA DE PETIÇÃO DE RECURSO INOMINADO'),
        ]
        movimentos = [
            SimpleNamespace(
                event_number=evento,
                act_description=texto,
                act_normalized='',
                observation='',
                communication_means='',
            )
            for evento, texto in dados
        ]
        processo = SimpleNamespace(
            number='0000000-00.0000.8.05.0191',
            value=Decimal('60720'),
            movements=SimpleNamespace(all=lambda: movimentos),
        )

        detectado = detectar_fases_processo(processo)
        self.assertTrue(detectado['recurso'])
        self.assertTrue(detectado['embargos'])
        self.assertTrue(detectado['recurso_embargos'])
        self.assertEqual(detectado['resultado_embargos'], 'improcedente')

    def test_recurso_sem_decisao_de_embargos_nao_e_recurso_dos_embargos(self):
        from types import SimpleNamespace

        dados = [
            ('1', 'CONCLUSOS PARA EMBARGOS DE EXECUÇÃO'),
            ('2', 'JUNTADA DE PETIÇÃO DE RECURSO INOMINADO'),
        ]
        movimentos = [
            SimpleNamespace(
                event_number=evento,
                act_description=texto,
                act_normalized='',
                observation='',
                communication_means='',
            )
            for evento, texto in dados
        ]
        processo = SimpleNamespace(
            number='0000000-00.0000.8.05.0191',
            value=Decimal('60720'),
            movements=SimpleNamespace(all=lambda: movimentos),
        )

        detectado = detectar_fases_processo(processo)
        self.assertTrue(detectado['recurso'])
        self.assertTrue(detectado['embargos'])
        self.assertFalse(detectado['recurso_embargos'])

    def test_deteccao_aponta_expedicoes_sem_ar_sem_cobrar(self):
        from types import SimpleNamespace

        dados = [
            ('6', 'CITAÇÃO EXPEDIDO(A) PARA A PARTE'),
            ('9', 'JUNTADA DE AR - AVISO DE RECEBIMENTO'),
            ('35', 'INTIMAÇÃO EXPEDIDO(A) PARA JOSEFA'),
            ('36', 'INTIMAÇÃO EXPEDIDO(A) PARA RAVENA'),
        ]
        movimentos = [
            SimpleNamespace(
                event_number=evento,
                act_description=texto,
                act_normalized='',
                observation='',
                communication_means='',
            )
            for evento, texto in dados
        ]
        processo = SimpleNamespace(
            number='0000000-00.0000.8.05.0191',
            value=Decimal('1699.48'),
            movements=SimpleNamespace(all=lambda: movimentos),
        )

        detectado = detectar_fases_processo(processo)
        self.assertEqual(detectado['atos']['ar'], 1)
        self.assertEqual(detectado['eventos_sem_ar'], ['35', '36'])
        self.assertEqual(detectado['ar_sem_retorno'], 2)


class CustasRecursoInominadoViewTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant Custas', cnpj='22.222.222/0001-22')
        self.user = get_user_model().objects.create_user(
            email='custas@local', password='x', tenant=self.tenant)
        self.client.force_login(self.user)

    def test_get_abre_calculadora(self):
        resposta = self.client.get(reverse('projudi:custas_recurso_inominado'))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Custas do Recurso Inominado')

    def test_post_calcula_valor_brasileiro(self):
        resposta = self.client.post(
            reverse('projudi:custas_recurso_inominado'),
            {'valor_causa': '10.000,00'},
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.context['resultado']['total'], Decimal('1926.62'))
        self.assertContains(resposta, 'R$ 1.926,62')

    def test_post_gratuidade(self):
        resposta = self.client.post(
            reverse('projudi:custas_recurso_inominado'),
            {'valor_causa': '10.000,00', 'gratuidade': '1'},
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.context['resultado']['total'], Decimal('0.00'))
        self.assertContains(resposta, 'R$ 0,00')

    def test_post_gera_relatorio_recurso(self):
        resposta = self.client.post(
            reverse('projudi:custas_recurso_inominado'),
            {'valor_causa': '10.000,00', 'acao': 'relatorio'},
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertTemplateUsed(resposta, 'projudi/custas_relatorio.html')
        self.assertContains(resposta, 'Relatório de custas')
        self.assertContains(resposta, 'R$ 1.926,62')
        self.assertContains(resposta, 'DAJE 5')

    def test_relatorio_tem_checkboxes_pre_marcados(self):
        resposta = self.client.post(
            reverse('projudi:custas_recurso_inominado'),
            {'valor_causa': '10.000,00', 'acao': 'relatorio'},
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'class="report-check" checked', count=2)
        self.assertContains(resposta, 'desmarque o que não deve entrar')


class CustasFasesTest(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from accounts.models import Tenant

        self.tenant = Tenant.objects.create(
            name='Tenant Fases', cnpj='11.111.111/0001-11')
        self.user = get_user_model().objects.create_user(
            email='fases@local', password='x', tenant=self.tenant)
        self.client.force_login(self.user)

    def test_recurso_e_embargos_judiciais_improcedentes(self):
        from projudi.custas_service import simular_custas_fases

        r = simular_custas_fases(
            Decimal('10000'),
            recurso=True,
            embargos=True,
            tipo_embargos='judicial',
            resultado_embargos='improcedente',
        )
        self.assertEqual(r['total'], Decimal('2347.84'))
        self.assertEqual(len(r['componentes']), 3)

    def test_recurso_separa_custas_e_taxa_do_recurso(self):
        from projudi.custas_service import simular_custas_fases

        r = simular_custas_fases(
            Decimal('1699.48'), recurso=True)
        self.assertEqual(r['total'], Decimal('980.28'))
        self.assertEqual(r['componentes'][0]['valor'], Decimal('363.98'))
        self.assertEqual(r['componentes'][0]['codigo'], '32077')
        self.assertEqual(r['componentes'][1]['valor'], Decimal('616.30'))
        self.assertEqual(r['componentes'][1]['codigo'], '40013')

    def test_custas_do_processo_cobram_o_valor_da_causa(self):
        from projudi.custas_service import simular_custas_fases

        r = simular_custas_fases(
            Decimal('1699.48'), custas_processo=True)
        self.assertEqual(r['total'], Decimal('363.98'))
        self.assertEqual(r['componentes'][0]['codigo'], '32077')

    def test_ausencia_do_autor_cobra_item_i(self):
        from projudi.custas_service import simular_custas_fases

        r = simular_custas_fases(
            Decimal('1699.48'), ausencia_autor=True)
        self.assertEqual(r['total'], Decimal('363.98'))
        self.assertIn('I-15', r['componentes'][0]['observacao'])

    def test_recurso_nao_duplica_custas_do_processo(self):
        from projudi.custas_service import simular_custas_fases

        r = simular_custas_fases(
            Decimal('1699.48'), recurso=True, custas_processo=True)
        self.assertEqual(r['total'], Decimal('980.28'))
        self.assertEqual(len(r['componentes']), 2)

    def test_embargos_extrajudiciais_improcedentes_usam_item_i(self):
        from projudi.custas_service import simular_custas_fases

        r = simular_custas_fases(
            Decimal('10000'),
            embargos=True,
            tipo_embargos='extrajudicial',
            resultado_embargos='improcedente',
        )
        self.assertEqual(r['total'], Decimal('1310.32'))

    def test_execucao_nao_acrescenta_taxa_inicial(self):
        from projudi.custas_service import simular_custas_fases

        r = simular_custas_fases(
            Decimal('10000'), execucao=True)
        self.assertEqual(r['total'], Decimal('0.00'))
        self.assertEqual(len(r['componentes']), 1)

    def test_despesas_por_ato_ar_penhora_avaliacao(self):
        from projudi.custas_service import simular_custas_fases

        r = simular_custas_fases(
            Decimal('10000'),
            recurso=True,
            atos={'ar': 2, 'penhora': 1, 'avaliacao': 1},
        )
        # 1926.62 + 2*19.84 + 357.56 + 238.38
        self.assertEqual(r['total'], Decimal('2562.24'))
        nomes = [c['nome'] for c in r['componentes']]
        self.assertTrue(any('via postal' in n for n in nomes))
        self.assertTrue(any('penhora' in n for n in nomes))
        self.assertTrue(any('Avaliação' in n for n in nomes))

    def test_view_fases_abre(self):
        resposta = self.client.get(reverse('projudi:custas_fases'))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Custas por fases')

    def test_view_fases_calcula_ato_ar(self):
        resposta = self.client.post(
            reverse('projudi:custas_fases'),
            {
                'acao': 'calcular',
                'valor_causa': '10.000,00',
                'recurso': '1',
                'ato_ar': '2',
                'ato_penhora': '1',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.context['resultado']['total'],
            Decimal('2323.86'),
        )

    def test_view_fases_gera_relatorio(self):
        resposta = self.client.post(
            reverse('projudi:custas_fases'),
            {
                'acao': 'relatorio',
                'processo': '0000000-00.0000.8.05.0191',
                'valor_causa': '10.000,00',
                'recurso': '1',
                'ato_ar': '2',
                'ato_penhora': '1',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertTemplateUsed(resposta, 'projudi/custas_relatorio.html')
        self.assertContains(resposta, 'Relatório de custas')
        self.assertContains(resposta, '0000000-00.0000.8.05.0191')
        self.assertContains(resposta, 'R$ 2.323,86')

    def test_view_fases_quantidade_zero_nao_cobra(self):
        resposta = self.client.post(
            reverse('projudi:custas_fases'),
            {
                'acao': 'calcular',
                'valor_causa': '10.000,00',
                'recurso': '1',
                'ato_ar': '0',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.context['resultado']['total'], Decimal('1926.62'))

    def test_view_fases_nao_exige_marcacao_de_atos(self):
        resposta = self.client.get(reverse('projudi:custas_fases'))
        self.assertEqual(resposta.status_code, 200)
        self.assertNotContains(resposta, 'incluir_ato_')
        self.assertContains(resposta, 'O sistema sugere os atos')

    def test_view_fases_importa_processo_ausente_do_projudi(self):
        from unittest.mock import patch

        from base.utils import normalize_process_number
        from processes.models import Movement, Process

        numero = '0001445-42.2026.8.05.0191'
        processo = Process.objects.create(
            number=numero,
            number_normalized=normalize_process_number(numero),
            tenant=self.tenant,
            status='analyzing',
            value=Decimal('10000'),
            projudi_url=(
                'https://projudi.tjba.jus.br/projudi/listagens/'
                'DadosProcesso?numeroProcesso=41020262225304'
            ),
        )
        Movement.objects.create(
            process=processo,
            tenant=self.tenant,
            event_number='1',
            act_description='RECURSO INOMINADO',
            act_normalized='RECURSO INOMINADO',
        )
        with patch(
            'projudi.custas_views._importar_processo_do_projudi',
            return_value=(processo, ''),
        ):
            resposta = self.client.post(
                reverse('projudi:custas_fases'),
                {
                    'acao': 'analisar',
                    'processo': '00014454220268050191',
                },
            )
        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.context['detectado']['recurso'])
        self.assertEqual(resposta.context['valor_causa'], '10000.00')

    def test_view_fases_relatorio_aponta_ar_sem_retorno(self):
        resposta = self.client.post(
            reverse('projudi:custas_fases'),
            {
                'acao': 'relatorio',
                'valor_causa': '1.699,48',
                'recurso': '1',
                'eventos_sem_ar': '35,36',
                'ar_sem_retorno': '2',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Conferência manual de AR')
        self.assertContains(resposta, '35, 36')
        self.assertContains(resposta, 'Não foram incluídas automaticamente')

    def test_view_fases_relatorio_tem_checkboxes_pre_marcados(self):
        resposta = self.client.post(
            reverse('projudi:custas_fases'),
            {
                'acao': 'relatorio',
                'valor_causa': '10.000,00',
                'recurso': '1',
                'ato_ar': '2',
            },
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'class="report-check" checked', count=3)
        self.assertContains(resposta, 'desmarque o que não deve entrar')
