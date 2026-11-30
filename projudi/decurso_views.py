"""Tela de geração da certidão de decurso de pagamento voluntário."""

from __future__ import annotations

from datetime import datetime

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.views import View

from projudi.assinantes_certidao import (
    ASSINANTE_PADRAO, ASSINANTES, resolver_assinante,
)
from projudi.decurso_certidao import gerar_e_registrar
from projudi.decurso_pagamento_service import DecursoPagamentoService


class CertidaoDecursoPagamentoView(LoginRequiredMixin, View):
    template_name = 'projudi/certidao_decurso_pagamento.html'

    def _contexto(self, **extra):
        context = {
            'assinante_padrao': ASSINANTE_PADRAO,
            'assinantes': [
                {'chave': chave, 'nome': dados[0], 'cargo': dados[1]}
                for chave, dados in ASSINANTES.items()
            ],
            'processo': '',
            'evento': '',
            'executado': '',
            'data_intimacao': '',
            'evento_intimacao': '',
            'meio': '',
            'template_id': '',
            'template_nome': '',
        }
        context.update(extra)
        return context

    @staticmethod
    def _template_id_para_processo(processo):
        """Modelo da RAG de decurso do processo, quando não veio na URL."""
        if not processo:
            return None
        from processes.models import RAGExample

        rag = (
            RAGExample.objects
            .filter(
                process__number__icontains=processo,
                tipo_certidao='decurso_pagamento',
                active=True,
            )
            .order_by('-updated_at')
            .first()
        )
        if not rag:
            return None
        template = rag.suggested_templates.filter(
            template_type='certidao', active=True).first()
        return template.id if template else None

    @staticmethod
    def _template_nome(template_id):
        if not template_id:
            return ''
        from processes.models import DocumentTemplate

        return (
            DocumentTemplate.objects
            .filter(id=template_id, template_type='certidao', active=True)
            .values_list('name', flat=True)
            .first() or ''
        )

    def get(self, request):
        processo = (request.GET.get('processo') or '').strip()
        template_txt = (
            request.GET.get('template_id') or '').strip()
        template_id = (
            int(template_txt) if template_txt.isdigit()
            else self._template_id_para_processo(processo))
        return render(
            request,
            self.template_name,
            self._contexto(
                processo=processo,
                evento=(request.GET.get('evento') or '').strip(),
                executado=(request.GET.get('executado') or '').strip(),
                data_intimacao=(
                    request.GET.get('data_intimacao') or '').strip(),
                evento_intimacao=(
                    request.GET.get('evento_intimacao') or '').strip(),
                meio=(request.GET.get('meio') or '').strip(),
                template_id=template_id or '',
                template_nome=self._template_nome(template_id),
            ),
        )

    def post(self, request):
        processo = (request.POST.get('processo') or '').strip()
        evento = (request.POST.get('evento') or '').strip()
        executado = (request.POST.get('executado') or '').strip()
        template_id_txt = (
            request.POST.get('template_id') or '').strip()
        template_id = (
            int(template_id_txt) if template_id_txt.isdigit() else None)
        data_intimacao_txt = (
            request.POST.get('data_intimacao') or '').strip()
        data_intimacao = None
        if data_intimacao_txt:
            try:
                data_intimacao = datetime.strptime(
                    data_intimacao_txt, '%d/%m/%Y').date()
            except ValueError:
                messages.error(
                    request,
                    'Data da intimação inválida. Use DD/MM/AAAA.',
                )
                return render(
                    request, self.template_name, self._contexto(
                        processo=processo, evento=evento,
                        executado=executado,
                        data_intimacao=data_intimacao_txt,
                        evento_intimacao=(
                            request.POST.get('evento_intimacao') or '').strip(),
                        meio=(request.POST.get('meio') or '').strip(),
                        template_id=template_id or '',
                        template_nome=self._template_nome(template_id),
                    ))
        evento_intimacao = (
            request.POST.get('evento_intimacao') or '').strip()
        if evento_intimacao and not evento_intimacao.isdigit():
            messages.error(
                request,
                'Evento da intimação inválido. Informe apenas o número.',
            )
            return render(
                request, self.template_name, self._contexto(
                    processo=processo, evento=evento,
                    executado=executado,
                    data_intimacao=data_intimacao_txt,
                    evento_intimacao=evento_intimacao,
                    meio=(request.POST.get('meio') or '').strip(),
                    template_id=template_id or '',
                    template_nome=self._template_nome(template_id),
                ))
        meio = (request.POST.get('meio') or '').strip()

        if not template_id:
            template_id = self._template_id_para_processo(processo)

        if not processo:
            messages.error(request, 'Informe o processo.')
            return render(request, self.template_name, self._contexto())

        if evento and not evento.isdigit():
            messages.error(
                request,
                'Evento inválido. Informe apenas o número do despacho ou '
                'deixe em branco para busca automática.',
            )
            return render(request, self.template_name, self._contexto(
                processo=processo, evento=evento, executado=executado))

        assinante = (
            request.POST.get('assinante') or ASSINANTE_PADRAO
        ).strip()
        servidor, servidor_cargo = resolver_assinante(
            assinante,
            request.POST.get('assinante_nome') or '',
            request.POST.get('assinante_cargo') or '',
        )

        resultado = DecursoPagamentoService(request.user).analisar(
            processo, evento=evento, parte_nome=executado,
            data_intimacao=data_intimacao,
            evento_intimacao=evento_intimacao or None,
            meio=meio or None,
        )
        if resultado.get('erro'):
            messages.error(request, resultado['erro'])
            return render(request, self.template_name, self._contexto(
                processo=processo, evento=evento, executado=executado))

        if not resultado['decorrido']:
            messages.info(
                request,
                'O prazo de 15 dias ainda não decorreu. '
                f'Último dia: {resultado["ultimo_dia"].strftime("%d/%m/%Y")}; '
                f'decurso: {resultado["data_decurso"].strftime("%d/%m/%Y")}. '
                'A certidão não foi gerada.',
            )
            return render(request, self.template_name, self._contexto(
                processo=processo, evento=evento, executado=executado))

        try:
            _html, _caminho, registro = gerar_e_registrar(
                resultado,
                servidor=servidor,
                servidor_cargo=servidor_cargo,
                template_id=template_id,
            )
        except Exception as exc:
            messages.error(
                request, f'Erro ao gerar a certidão: {exc}')
            return render(request, self.template_name, self._contexto(
                processo=processo, evento=evento, executado=executado))

        messages.success(
            request,
            'Certidão de decurso gerada e registrada em Movimentações '
            f'(#{registro.id}).',
        )
        return redirect('projudi:certidao_detail', pk=registro.id)
