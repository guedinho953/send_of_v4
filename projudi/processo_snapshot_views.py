"""Importação de processo baixado do Projudi (PDF + HTML) pela interface."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views import View

from projudi.processo_snapshot import montar_snapshot, salvar_snapshot

MAX_UPLOAD = 30 * 1024 * 1024


def _pasta_processos() -> Path:
    return Path(settings.BASE_DIR) / 'var' / 'processos'


def _slug_processo(processo: str) -> str:
    return re.sub(r'[^0-9A-Za-z.-]+', '_', processo or '').strip('._')


def _snapshot(processo: str) -> dict:
    slug = _slug_processo(processo)
    caminho = _pasta_processos() / slug / 'snapshot.json'
    if not caminho.is_file():
        raise Http404('Processo importado não encontrado.')
    try:
        return json.loads(caminho.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise Http404('Snapshot inválido ou corrompido.')


class ImportarProcessoView(LoginRequiredMixin, View):
    template_name = 'projudi/processo_importar.html'

    def get(self, request):
        return render(request, self.template_name)

    def post(self, request):
        pdf = request.FILES.get('pdf')
        html = request.FILES.get('html')
        if not pdf and not html:
            messages.error(request, 'Envie o PDF e/ou o HTML do processo.')
            return render(request, self.template_name)
        for arquivo in (pdf, html):
            if arquivo and arquivo.size > MAX_UPLOAD:
                messages.error(
                    request, 'Arquivo muito grande (limite: 30 MB).')
                return render(request, self.template_name)

        pasta = (
            Path(settings.BASE_DIR) / 'var' / 'importacoes' / uuid.uuid4().hex
        )
        pasta.mkdir(parents=True, exist_ok=True)
        caminho_pdf = None
        caminho_html = None
        try:
            if pdf:
                caminho_pdf = pasta / 'processo.pdf'
                caminho_pdf.write_bytes(pdf.read())
            if html:
                caminho_html = pasta / 'espelho.htm'
                caminho_html.write_bytes(html.read())
            dados = montar_snapshot(pdf=caminho_pdf, html=caminho_html)
        except Exception as exc:
            messages.error(request, f'Não foi possível ler o processo: {exc}')
            return render(request, self.template_name)

        if not dados.get('processo'):
            messages.error(
                request,
                'Não encontrei o número do processo no PDF/HTML enviado.')
            return render(request, self.template_name)

        saida = _pasta_processos() / _slug_processo(dados['processo'])
        caminhos = salvar_snapshot(dados, saida)
        messages.success(
            request,
            f'Processo {dados["processo"]} importado: '
            f'{len(dados.get("eventos") or [])} evento(s), '
            f'{len(dados.get("documentos") or [])} documento(s).')
        return redirect(
            'projudi:processo_importado',
            processo=dados['processo'],
        )


class ProcessoImportadoView(LoginRequiredMixin, View):
    template_name = 'projudi/processo_importado.html'

    def get(self, request, processo):
        dados = _snapshot(processo)
        return render(request, self.template_name, {
            'processo': dados.get('processo') or processo,
            'snapshot': dados,
            'eventos': dados.get('eventos') or [],
            'documentos': dados.get('documentos') or [],
            'reconstruido_url': reverse(
                'projudi:processo_importado_html', args=[processo]),
        })


class ProcessoImportadoHtmlView(LoginRequiredMixin, View):
    def get(self, request, processo):
        slug = _slug_processo(processo)
        caminho = _pasta_processos() / slug / 'reconstruido.html'
        if not caminho.is_file():
            raise Http404('Reconstrução não encontrada.')
        return HttpResponse(
            caminho.read_text(encoding='utf-8'),
            content_type='text/html; charset=utf-8',
        )
