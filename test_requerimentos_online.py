"""Testes do módulo online de requerimentos e assinaturas."""

from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import Tenant
from base.utils import normalize_process_number
from processes.models import Party, Process
from projudi.models import (
    AssinaturaParte, ModeloRequerimento, Requerimento,
    RequerimentoAssinatura,
)


class RequerimentoOnlineTest(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name='Tenant Requerimentos',
            cnpj='77.777.777/0001-77',
        )
        self.user = get_user_model().objects.create_user(
            email='requerimentos@local',
            password='x',
            first_name='Ivan',
            tenant=self.tenant,
        )
        self.processo = Process.objects.create(
            number='0000888-88.2026.8.05.0191',
            number_normalized=normalize_process_number(
                '0000888-88.2026.8.05.0191'),
            tenant=self.tenant,
            status='analyzing',
        )
        Party.objects.create(
            tenant=self.tenant,
            process=self.processo,
            name='FULANO DE TAL',
            role='autor',
            cpf_cnpj='12345678900',
        )
        self.client.force_login(self.user)

    def _criar(self, modo='parte', salvar_modelo=False, serie='',
               ano_serie=''):
        dados = {
            'numero_processo': self.processo.number,
            'titulo': 'Requerimento de juntada',
            'tipo': 'juntada',
            'corpo': 'Requeiro a juntada do documento.',
            'serie': serie,
            'ano_serie': ano_serie,
            'modo_assinatura': modo,
            'servidor_nome': 'Ivan Guedes da Silva',
            'servidor_cargo': 'Secretário em Substituição',
        }
        if modo != 'servidor':
            dados['partes'] = ['FULANO DE TAL']
        if salvar_modelo:
            dados.update({
                'salvar_modelo': '1',
                'modelo_nome': 'Juntada padrão',
                'modelo_descricao': 'Modelo de juntada',
            })
        resposta = self.client.post(
            reverse('projudi:requerimento_novo'), dados)
        self.assertEqual(resposta.status_code, 302)
        return Requerimento.objects.latest('id')

    def test_cria_e_salva_modelo(self):
        req = self._criar(salvar_modelo=True)
        self.assertEqual(req.status, 'rascunho')
        self.assertTrue(ModeloRequerimento.objects.filter(
            nome='Juntada padrão').exists())
        modelo = ModeloRequerimento.objects.get(nome='Juntada padrão')
        self.assertIn('juntada', modelo.corpo.lower())
        self.assertEqual(modelo.modo_assinatura, 'parte')

    def test_paginas_abrem(self):
        req = self._criar()
        self.assertEqual(
            self.client.get(reverse('projudi:requerimentos')).status_code, 200)
        self.assertEqual(
            self.client.get(reverse('projudi:modelos_requerimento')).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(reverse(
                'projudi:requerimento_detail', args=[req.pk])).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(reverse(
                'projudi:requerimento_assinar', args=[req.pk])
                + '?nome=FULANO DE TAL').status_code,
            200,
        )

    def test_usa_modelo_para_preencher(self):
        self._criar(salvar_modelo=True)
        modelo = ModeloRequerimento.objects.get(nome='Juntada padrão')
        resposta = self.client.get(
            reverse('projudi:requerimento_novo') + f'?modelo={modelo.pk}')
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Juntada padrão')
        self.assertContains(resposta, 'Requeiro a juntada')

    def test_assina_e_gera_documento(self):
        req = self._criar()
        assinar = self.client.post(
            reverse('projudi:requerimento_assinar', args=[req.pk]),
            {
                'nome': 'FULANO DE TAL',
                'acao': 'capturar',
                'imagem': 'data:image/png;base64,AAAA',
            },
        )
        self.assertEqual(assinar.status_code, 302)
        self.assertTrue(RequerimentoAssinatura.objects.filter(
            requerimento=req, nome='FULANO DE TAL').exists())
        self.assertTrue(AssinaturaParte.objects.filter(
            nome='FULANO DE TAL').exists())

        gerar = self.client.post(
            reverse('projudi:requerimento_gerar', args=[req.pk]))
        self.assertEqual(gerar.status_code, 302)
        req.refresh_from_db()
        self.assertTrue(req.html_final)
        self.assertIn('FULANO DE TAL', req.html_final)
        self.assertIn('Requeiro a juntada', req.html_final)

    def test_reutiliza_assinatura_salva(self):
        req1 = self._criar()
        self.client.post(
            reverse('projudi:requerimento_assinar', args=[req1.pk]),
            {
                'nome': 'FULANO DE TAL',
                'acao': 'capturar',
                'imagem': 'data:image/png;base64,AAAA',
            },
        )
        req2 = self._criar()
        resposta = self.client.post(
            reverse('projudi:requerimento_assinar', args=[req2.pk]),
            {'nome': 'FULANO DE TAL', 'acao': 'usar_salva'},
        )
        self.assertEqual(resposta.status_code, 302)
        self.assertTrue(RequerimentoAssinatura.objects.filter(
            requerimento=req2, nome='FULANO DE TAL').exists())

    def test_serie_periodica_e_duplicacao(self):
        req = self._criar(serie='TET', ano_serie='2020')
        self.assertEqual(req.serie, 'TET')
        self.assertEqual(req.numero_formatado, '01/20')
        resposta = self.client.post(
            reverse('projudi:requerimento_duplicar', args=[req.pk]))
        self.assertEqual(resposta.status_code, 302)
        novo = Requerimento.objects.latest('id')
        self.assertEqual(novo.serie, 'TET')
        self.assertEqual(novo.numero_formatado, '02/20')
        self.assertNotEqual(novo.pk, req.pk)
        self.assertEqual(novo.status, 'rascunho')

    def test_modo_servidor_gera_sem_assinatura_da_parte(self):
        req = self._criar(modo='servidor')
        gerar = self.client.post(
            reverse('projudi:requerimento_gerar', args=[req.pk]))
        self.assertEqual(gerar.status_code, 302)
        req.refresh_from_db()
        self.assertTrue(req.html_final)
        self.assertIn('FÉ PÚBLICA', req.html_final)
