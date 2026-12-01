"""Tela da Certidão de Crédito (execução arquivada)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.template import Context, Template
from django.urls import reverse
from django.views import View

from base.utils import normalize_process_number
from processes.models import DocumentTemplate, Process
from projudi.arquivo_texto import escrever_certidao
from projudi.assinantes_certidao import ASSINANTES, ASSINANTE_PADRAO, CARGOS
from projudi.certidao_credito import (
    contexto_certidao_credito, extrair_valores_texto,
)
from projudi.models import PrazoDjenRecord

NOME_MODELO = 'Certidão de Crédito — Execução Arquivada'


class CertidaoCreditoView(LoginRequiredMixin, View):
    template_name = 'projudi/certidao_credito_form.html'

    def _modelo(self):
        return DocumentTemplate.objects.filter(
            name=NOME_MODELO,
            template_type='certidao',
            active=True,
        ).first()

    def _contexto(self, **extra):
        nome, cargo = ASSINANTES[ASSINANTE_PADRAO]
        dados = {
            'processo': '',
            'evento_valor': '',
            'texto_evento': '',
            'valores_encontrados': [],
            'evento_contadoria': '',
            'valor_total': '',
            'valor_principal': '',
            'honorarios': '',
            'usar_contadoria': False,
            'incluir_transito': False,
            'evento_transito': '848',
            'data': datetime.now().strftime('%d/%m/%Y'),
            'servidor': nome,
            'servidor_cargo': cargo,
            'assinantes': [
                {'chave': chave, 'nome': valor[0], 'cargo': valor[1]}
                for chave, valor in ASSINANTES.items()
            ],
            'cargos': CARGOS,
            'modelo': self._modelo(),
            'proximo': 'detalhe',
        }
        dados.update(extra)
        return dados

    def get(self, request):
        return render(request, self.template_name, self._contexto(
            processo=(request.GET.get('processo') or '').strip(),
            incluir_transito=(
                request.GET.get('incluir_transito') == '1'),
            evento_transito=(
                request.GET.get('evento_transito') or '848').strip(),
        ))

    def post(self, request):
        processo = (request.POST.get('processo') or '').strip()
        evento_valor = (request.POST.get('evento_valor') or '').strip()
        texto_evento = (request.POST.get('texto_evento') or '').strip()
        valores_encontrados = []
        calculo_valores = {}
        acao = (request.POST.get('acao') or 'gerar').strip()
        dados = {
            'processo': processo,
            'evento_valor': evento_valor,
            'texto_evento': texto_evento,
            'valor_total': (request.POST.get('valor_total') or '').strip(),
            'valor_principal': (
                request.POST.get('valor_principal') or '').strip(),
            'honorarios': (request.POST.get('honorarios') or '').strip(),
            'usar_contadoria': (
                request.POST.get('usar_contadoria') == 'on'),
            'incluir_transito': (
                request.POST.get('incluir_transito') == 'on'),
            'evento_transito': (
                request.POST.get('evento_transito') or '848').strip(),
            'data': (request.POST.get('data') or '').strip(),
            'servidor': (request.POST.get('servidor') or '').strip(),
            'servidor_cargo': (
                request.POST.get('servidor_cargo') or '').strip(),
            'proximo': (request.POST.get('proximo') or 'detalhe').strip(),
        }

        numero = normalize_process_number(processo)
        process = (
            Process.objects.filter(number_normalized=numero).first()
            if numero else None
        )
        if not process:
            messages.error(
                request,
                'Processo não encontrado no banco local. '
                'Sincronize o processo antes de gerar a certidão.')
            return render(
                request, self.template_name, self._contexto(**dados))

        if acao == 'buscar_valor':
            if not evento_valor.isdigit():
                messages.error(
                    request, 'Informe o número do evento para buscar o valor.')
                return render(
                    request, self.template_name, self._contexto(**dados))
            from projudi.certidao_views import _texto_do_evento
            try:
                texto, _data_evento = _texto_do_evento(
                    request.user, process.number,
                    process.projudi_url or '', evento_valor)
            except Exception as exc:
                messages.error(
                    request, f'Erro ao buscar o evento {evento_valor}: {exc}')
                return render(
                    request, self.template_name, self._contexto(**dados))
            if not (texto or '').strip():
                messages.warning(
                    request,
                    f'Não localizei texto no evento {evento_valor}. '
                    'Preencha o valor manualmente.')
                return render(
                    request, self.template_name, self._contexto(**dados))
            valores = extrair_valores_texto(texto)
            calculo_valores = valores
            valores_encontrados = valores.get('valores_encontrados') or []
            dados.update({
                'texto_evento': texto[:4000],
                'valores_encontrados': valores_encontrados,
                'valor_total': (
                    valores.get('valor_total') or dados['valor_total']),
                'valor_principal': (
                    valores.get('valor_principal')
                    or dados['valor_principal']),
                'honorarios': (
                    valores.get('honorarios') or dados['honorarios']),
            })
            messages.success(
                request,
                f'Evento {evento_valor} lido. Confira os valores antes de '
                'gerar a certidão.')
            return render(
                request, self.template_name, self._contexto(**dados))

        if not calculo_valores and texto_evento:
            calculo_valores = extrair_valores_texto(texto_evento)
            valores_encontrados = (
                calculo_valores.get('valores_encontrados') or [])

        if not dados['data']:
            dados['data'] = datetime.now().strftime('%d/%m/%Y')

        modelo = self._modelo()
        if modelo is None:
            messages.error(
                request,
                f'Modelo "{NOME_MODELO}" não encontrado. '
                'Crie/atualize o modelo antes de gerar a certidão.')
            return render(
                request, self.template_name, self._contexto(**dados))

        ctx = contexto_certidao_credito(
            process,
            servidor=dados['servidor'],
            servidor_cargo=dados['servidor_cargo'],
            data_emissao=dados['data'],
            valor_total=dados['valor_total'],
            valor_principal=dados['valor_principal'],
            honorarios=dados['honorarios'],
            usar_contadoria=dados['usar_contadoria'],
            incluir_transito=dados['incluir_transito'],
            evento_transito=dados['evento_transito'],
            evento_contadoria=(
                evento_valor if dados['usar_contadoria'] else ''),
        )
        html = Template(modelo.html_template).render(Context(ctx))

        pasta = Path(settings.BASE_DIR) / 'var'
        pasta.mkdir(parents=True, exist_ok=True)
        digitos = ''.join(c for c in process.number if c.isdigit())
        saida = pasta / (
            f'certidao_credito_{digitos}_'
            f'{datetime.now().strftime("%Y%m%d_%H%M%S")}.html')
        escrever_certidao(saida, html)

        resumo = (
            'Certidão de Crédito — execução arquivada. '
            f'Exequente: {ctx.get("exequente_nome") or "não informado"}. '
            f'Valor: {ctx.get("valor_total") or "a apurar"}.'
        )
        acoes = ['juntar', 'intimar']
        if dados['usar_contadoria']:
            acoes.append('contadoria')
        registro = PrazoDjenRecord.objects.create(
            processo=process.number,
            processo_url=process.projudi_url,
            parte=ctx.get('exequente_nome') or '',
            origem='movimentacao',
            tipo_prazo='certidao_credito',
            prazo_dias=5,
            texto_certidao=resumo,
            certidao_path=str(saida),
            servidor=dados['servidor'],
            acoes_fluxo=acoes,
            motivo=(
                f'{resumo} Evento do valor: {evento_valor or "não informado"}. '
                f'Trânsito: {dados["evento_transito"] if dados["incluir_transito"] else "não incluído"}. '
                f'Contadoria: {"sim" if dados["usar_contadoria"] else "não"}.'
            ),
            prazo_info={
                'evento_valor': evento_valor,
                'valores_encontrados': valores_encontrados,
                'incluir_transito': dados['incluir_transito'],
                'evento_transito': dados['evento_transito'],
                'usar_contadoria': dados['usar_contadoria'],
                'evento_contadoria': (
                    evento_valor if dados['usar_contadoria'] else ''),
                'calculo_contadoria': (
                    {
                        'evento': evento_valor,
                        'valores': calculo_valores,
                        'texto': texto_evento[:2000],
                    }
                    if calculo_valores else {}
                ),
            },
        )
        messages.success(
            request,
            f'Certidão de Crédito gerada (#{registro.id}). '
            'Confira e use Juntar/Intimar para intimar o exequente.')
        if dados['proximo'] == 'juntar':
            return redirect(
                'projudi:certidao_juntar_intimar', pk=registro.id)
        return redirect('projudi:certidao_detail', pk=registro.id)
