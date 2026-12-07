"""Módulo de requerimentos com assinatura de partes e fé pública do servidor."""

from __future__ import annotations

import copy
import hashlib
import re
from datetime import date
from html import escape

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.views import View

from base.utils import normalize_process_number
from processes.models import Process
from projudi.documento_logo import logo_data_uri

from .models import (
    AssinaturaParte, ModeloRequerimento, Requerimento,
    RequerimentoAssinatura,
)


def _sha256(texto: str) -> str:
    return hashlib.sha256((texto or '').encode('utf-8')).hexdigest()


def _tenant_filtro(request):
    tenant = getattr(request.user, 'tenant', None)
    if not tenant:
        return Q()
    return Q(tenant=tenant) | Q(tenant__isnull=True)


def _queryset(request):
    return (
        Requerimento.objects
        .select_related('process', 'criado_por')
        .filter(_tenant_filtro(request))
        .order_by('-created_at')
    )


def _processo_local(request, numero):
    digitos = normalize_process_number(numero).zfill(20)
    proc = (
        Process.objects.filter(number_normalized=digitos).first()
        or Process.objects.filter(number=numero).first()
    )
    if proc is None:
        proc = Process.objects.create(
            number=numero,
            number_normalized=digitos,
            tenant=getattr(request.user, 'tenant', None),
            status='analyzing',
        )
    return proc


def _proximo_numero_serie(request, serie, ano):
    if not serie:
        return None, None
    qs = Requerimento.objects.filter(
        serie=serie,
        ano_sequencial=ano,
    ).filter(_tenant_filtro(request))
    ultimo = qs.order_by('-numero_sequencial').first()
    return ((ultimo.numero_sequencial or 0) + 1 if ultimo else 1), ano


def _assinatura_salva(request, requerimento, signer):
    qs = AssinaturaParte.objects.filter(
        ativo=True, consentimento=True,
    ).filter(_tenant_filtro(request))
    cpf = (signer.get('cpf') or '').strip()
    nome = (signer.get('nome') or '').strip()
    if cpf:
        return qs.filter(cpf=cpf).order_by('-updated_at').first()
    # Sem CPF, só reutiliza dentro do mesmo processo para evitar homônimo.
    if nome:
        return qs.filter(
            nome__iexact=nome,
            processo=requerimento.numero_processo,
        ).order_by('-updated_at').first()
    return None


def _signatarios_snapshot(processo):
    """Partes do processo já cadastradas no banco local.

    No win o cadastro vem de Process/Party; se o processo ainda não tiver
    partes, o usuário pode usar o modo “só servidor”.
    """
    digitos = normalize_process_number(processo).zfill(20)
    proc = (
        Process.objects.filter(number_normalized=digitos).first()
        or Process.objects.filter(number=processo).first()
    )
    if not proc:
        return []
    return [
        {
            'nome': (parte.name or '').strip(),
            'cpf': (parte.cpf_cnpj or '').strip(),
            'papel': parte.get_role_display() if hasattr(
                parte, 'get_role_display') else (parte.role or ''),
            'endereco': (parte.address or '').strip(),
        }
        for parte in proc.parties.filter(is_active=True)
        if (parte.name or '').strip()
    ]


def _html_requerimento(requerimento, assinaturas=None, preview=False):
    assinaturas = list(assinaturas or [])
    mapa = {item.nome: item for item in assinaturas}
    signatarios = requerimento.signatarios or []
    linhas_assinatura = []
    for signer in signatarios:
        nome = (signer.get('nome') or '').strip()
        cpf = (signer.get('cpf') or '').strip()
        nome_html = escape(nome)
        cpf_html = escape(cpf or 'CPF não informado')
        item = mapa.get(nome)
        if item:
            conteudo = (
                f'<img src="{escape(item.imagem, quote=True)}" '
                f'alt="Assinatura de {nome_html}" '
                'style="max-height:70px; max-width:260px;"><br>'
                f'<strong>{nome_html}</strong><br>'
                f'{cpf_html}<br>'
                f'Assinado em {item.assinado_em:%d/%m/%Y %H:%M}<br>'
                f'<span style="font-size:7pt;">Hash: {item.hash[:24]}...</span>'
            )
        else:
            conteudo = (
                '<div style="height:55px;"></div>'
                f'<strong>{nome_html}</strong><br>'
                f'{cpf_html}<br>'
                'Assinatura da parte'
            )
        linhas_assinatura.append(
            '<div style="display:inline-block; width:45%; min-width:240px; '
            'margin:12px 2%; text-align:center; vertical-align:top; '
            'font-size:9pt;">' + conteudo + '</div>'
        )

    bloco_servidor = ''
    if requerimento.modo_assinatura in ('servidor', 'ambos'):
        bloco_servidor = (
            '<div style="margin-top:30px; padding-top:12px; '
            'border-top:1px solid #999; text-align:center; font-size:10pt;">'
            '<strong>DOCUMENTO EMITIDO COM FÉ PÚBLICA</strong><br>'
            f'{escape(requerimento.servidor_nome or "Servidor responsável")}<br>'
            f'{escape(requerimento.servidor_cargo or "Servidor de Secretaria")}<br>'
            'Autenticado no sistema local.'
            '</div>'
        )

    aviso_parte = ''
    if requerimento.modo_assinatura == 'servidor':
        aviso_parte = (
            '<div style="margin:14px 0; padding:8px; border:1px solid #d1d5db; '
            'background:#f9fafb; font-size:9pt;">'
            'Documento dispensado de assinatura da parte, emitido e '
            'autenticado pelo servidor no exercício da fé pública.'
            '</div>'
        )

    servidor_meta = escape(requerimento.servidor_nome or '—')
    cargo_meta = (
        f' — {escape(requerimento.servidor_cargo)}'
        if requerimento.servidor_cargo else ''
    )
    numero_meta = (
        f'<strong>NÚMERO:</strong> '
        f'{escape(requerimento.numero_formatado)}<br>'
        if requerimento.numero_formatado else ''
    )
    corpo = (requerimento.corpo or '').replace('\r\n', '\n')
    corpo_html = '<br>'.join(
        escape(re.sub(r'[ \t]+', ' ', linha).strip())
        for linha in corpo.split('\n')
    )
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>{escape(requerimento.titulo)}</title>
<style>
body {{ font-family: 'Times New Roman', serif; font-size: 12pt; color:#111; }}
.shell {{ max-width: 800px; margin: 0 auto; padding: 22px; }}
.topo {{ text-align:center; border-bottom:2px solid #000; padding-bottom:10px; }}
.topo img {{ width:70px; }}
.titulo {{ text-align:center; font-size:16pt; font-weight:bold; margin:20px 0; }}
.meta {{ font-family:'Courier New',monospace; font-size:10pt; margin-bottom:18px; }}
.corpo {{ text-align:justify; line-height:1.55; }}
.assinaturas {{ margin-top:36px; }}
.rodape {{ margin-top:28px; border-top:1px solid #999; padding-top:8px; font-size:8pt; color:#555; text-align:center; }}
@media print {{ body {{ margin:0; }} .shell {{ padding:0; }} }}
</style></head><body><div class="shell">
<div class="topo">
<img src="{logo_data_uri()}" alt="TJBA">
<div><strong>PODER JUDICIÁRIO DO ESTADO DA BAHIA</strong></div>
<div>Tribunal de Justiça do Estado da Bahia</div>
</div>
<div class="titulo">{escape(requerimento.titulo)}</div>
<div class="meta">
<strong>PROCESSO:</strong> {escape(requerimento.numero_processo)}<br>
{numero_meta}
<strong>DATA:</strong> {date.today():%d/%m/%Y}<br>
<strong>SERVIDOR RESPONSÁVEL:</strong> {servidor_meta}{cargo_meta}<br>
<strong>HASH:</strong> {requerimento.hash[:32]}...
</div>
<div class="corpo">{corpo_html}</div>
{aviso_parte}
<div class="assinaturas">{''.join(linhas_assinatura)}</div>
{bloco_servidor}
<div class="rodape">Documento gerado pelo send_of_v4 offline. Confira antes de assinar/juntar.</div>
</div></body></html>"""


class RequerimentoListView(LoginRequiredMixin, View):
    template_name = 'projudi/requerimentos_list.html'

    def get(self, request):
        qs = _queryset(request)
        status = (request.GET.get('status') or '').strip()
        if status:
            qs = qs.filter(status=status)
        return render(request, self.template_name, {
            'requerimentos': qs[:300],
            'status_atual': status,
            'status_choices': Requerimento.STATUS_CHOICES,
        })


class ModeloRequerimentoListView(LoginRequiredMixin, View):
    template_name = 'projudi/modelos_requerimento.html'

    def get(self, request):
        modelos = (
            ModeloRequerimento.objects
            .filter(_tenant_filtro(request), ativo=True)
            .order_by('nome')
        )
        return render(request, self.template_name, {'modelos': modelos})


class RequerimentoCreateView(LoginRequiredMixin, View):
    template_name = 'projudi/requerimento_form.html'

    def _contexto(self, request, **extra):
        modelo = None
        modelo_id = (request.GET.get('modelo')
                     or request.POST.get('modelo_id') or '').strip()
        if modelo_id.isdigit():
            modelo = ModeloRequerimento.objects.filter(
                pk=int(modelo_id), ativo=True,
            ).filter(_tenant_filtro(request)).first()
        processo = (request.GET.get('processo')
                    or request.POST.get('numero_processo') or '').strip()
        partes = _signatarios_snapshot(processo) if processo else []
        modelos = (
            ModeloRequerimento.objects
            .filter(_tenant_filtro(request), ativo=True)
            .order_by('nome')
        )
        context = {
            'processo': processo,
            'partes': partes,
            'modelos': modelos,
            'modelo': modelo,
            'modelo_id': modelo_id,
            'serie_padrao': (modelo.serie if modelo else ''),
            'modos': Requerimento.MODO_ASSINATURA_CHOICES,
            'servidor_padrao': getattr(request.user, 'full_name', '') or '',
        }
        context.update(extra)
        return context

    def get(self, request):
        return render(request, self.template_name, self._contexto(request))

    def post(self, request):
        numero = (request.POST.get('numero_processo') or '').strip()
        titulo = (request.POST.get('titulo') or '').strip()
        corpo = (request.POST.get('corpo') or '').strip()
        serie = (request.POST.get('serie') or '').strip().upper()
        modo = (request.POST.get('modo_assinatura') or 'parte').strip()
        if modo not in dict(Requerimento.MODO_ASSINATURA_CHOICES):
            modo = 'parte'
        if not numero or not titulo or not corpo:
            messages.error(
                request, 'Informe processo, título e corpo do requerimento.')
            return render(request, self.template_name, self._contexto(request))

        partes_snapshot = _signatarios_snapshot(numero)
        nomes = set(request.POST.getlist('partes'))
        signatarios = [
            parte for parte in partes_snapshot
            if parte['nome'] in nomes
        ] if nomes else partes_snapshot
        if modo != 'servidor' and not signatarios:
            messages.error(
                request,
                'Selecione ao menos uma parte ou use “Só servidor — fé pública”.')
            return render(request, self.template_name, self._contexto(request))

        modelo_nome = (request.POST.get('modelo_nome') or '').strip()
        if request.POST.get('salvar_modelo') and modelo_nome:
            ModeloRequerimento.objects.create(
                tenant=getattr(request.user, 'tenant', None),
                nome=modelo_nome,
                descricao=(request.POST.get('modelo_descricao') or '').strip(),
                tipo=(request.POST.get('tipo') or '').strip(),
                corpo=corpo,
                serie=serie,
                modo_assinatura=modo,
                criado_por=request.user,
            )
            messages.success(
                request, f'Modelo “{modelo_nome}” salvo para reutilização.')

        ano_txt = (request.POST.get('ano_serie') or '').strip()
        try:
            ano_solicitado = int(ano_txt) if ano_txt else date.today().year
            if ano_solicitado < 100:
                ano_solicitado += 2000
        except ValueError:
            ano_solicitado = date.today().year
        numero_seq, ano_seq = _proximo_numero_serie(
            request, serie, ano_solicitado)
        proc = _processo_local(request, numero)
        req = Requerimento.objects.create(
            tenant=getattr(request.user, 'tenant', None),
            process=proc,
            numero_processo=numero,
            titulo=titulo,
            tipo=(request.POST.get('tipo') or '').strip(),
            corpo=corpo,
            serie=serie,
            numero_sequencial=numero_seq,
            ano_sequencial=ano_seq,
            signatarios=signatarios,
            modo_assinatura=modo,
            servidor_nome=(
                request.POST.get('servidor_nome') or '').strip(),
            servidor_cargo=(
                request.POST.get('servidor_cargo') or '').strip(),
            hash=_sha256(f'{numero}|{titulo}|{corpo}'),
            criado_por=request.user,
        )
        messages.success(request, 'Requerimento criado. Agora assine ou gere.')
        return redirect('projudi:requerimento_detail', pk=req.pk)


class RequerimentoDetailView(LoginRequiredMixin, View):
    template_name = 'projudi/requerimento_detail.html'

    def get(self, request, pk):
        req = get_object_or_404(_queryset(request), pk=pk)
        assinaturas = list(req.assinaturas.all())
        mapa = {item.nome: item for item in assinaturas}
        signatarios = []
        for signer in req.signatarios or []:
            signer = dict(signer)
            signer['assinatura'] = mapa.get(signer.get('nome'))
            signer['salva'] = _assinatura_salva(request, req, signer)
            signatarios.append(signer)
        pode_gerar = (
            req.modo_assinatura == 'servidor'
            or (
                bool(signatarios)
                and all(signer.get('assinatura') for signer in signatarios)
            )
        )
        return render(request, self.template_name, {
            'requerimento': req,
            'signatarios': signatarios,
            'assinaturas': assinaturas,
            'pode_gerar': pode_gerar,
            'html_preview': mark_safe(
                _html_requerimento(req, assinaturas, preview=True)),
            'modo_label': dict(
                Requerimento.MODO_ASSINATURA_CHOICES).get(
                    req.modo_assinatura, req.modo_assinatura),
            'documento_url': (
                reverse('projudi:requerimento_documento', args=[req.pk])
                if req.html_final else ''
            ),
        })


class RequerimentoDuplicarView(LoginRequiredMixin, View):
    def post(self, request, pk):
        req = get_object_or_404(_queryset(request), pk=pk)
        numero_seq, ano_seq = _proximo_numero_serie(
            request, req.serie, req.ano_sequencial or date.today().year)
        novo = Requerimento.objects.create(
            tenant=getattr(request.user, 'tenant', None),
            process=req.process,
            numero_processo=req.numero_processo,
            titulo=req.titulo,
            tipo=req.tipo,
            corpo=req.corpo,
            serie=req.serie,
            numero_sequencial=numero_seq,
            ano_sequencial=ano_seq,
            signatarios=copy.deepcopy(req.signatarios or []),
            modo_assinatura=req.modo_assinatura,
            servidor_nome=req.servidor_nome,
            servidor_cargo=req.servidor_cargo,
            hash=_sha256(
                f'{req.numero_processo}|{req.titulo}|{req.corpo}|'
                f'{numero_seq}/{ano_seq}'),
            criado_por=request.user,
        )
        messages.success(
            request,
            f'Requerimento duplicado. '
            f'{("Número " + novo.numero_formatado) if novo.numero_formatado else "Sem numeração periódica"}.'
        )
        return redirect('projudi:requerimento_detail', pk=novo.pk)


class RequerimentoAssinarView(LoginRequiredMixin, View):
    template_name = 'projudi/requerimento_assinar.html'

    def _signer(self, req, nome):
        nome = (nome or '').strip()
        for signer in req.signatarios or []:
            if (signer.get('nome') or '').strip() == nome:
                return signer
        raise Http404('Signatário não encontrado no requerimento.')

    def get(self, request, pk):
        req = get_object_or_404(_queryset(request), pk=pk)
        signer = self._signer(req, request.GET.get('nome'))
        salva = _assinatura_salva(request, req, signer)
        return render(request, self.template_name, {
            'requerimento': req,
            'signer': signer,
            'salva': salva,
        })

    def post(self, request, pk):
        req = get_object_or_404(_queryset(request), pk=pk)
        signer = self._signer(req, request.POST.get('nome'))
        nome = signer.get('nome') or ''
        cpf = (signer.get('cpf') or '').strip()
        acao = (request.POST.get('acao') or '').strip()
        salva = _assinatura_salva(request, req, signer)

        if acao == 'usar_salva':
            if not salva:
                messages.error(request, 'Não há assinatura salva para essa parte.')
                return redirect('projudi:requerimento_assinar', pk=req.pk)
            imagem = salva.imagem
            origem = salva
        else:
            imagem = (request.POST.get('imagem') or '').strip()
            if not re.match(
                    r'^data:image/(png|jpe?g);base64,[A-Za-z0-9+/=\s]+$',
                    imagem):
                messages.error(request, 'Capture a assinatura antes de confirmar.')
                return redirect(
                    f"{reverse('projudi:requerimento_assinar', args=[req.pk])}"
                    f"?nome={nome}"
                )
            origem, _ = AssinaturaParte.objects.update_or_create(
                tenant=getattr(request.user, 'tenant', None),
                nome=nome,
                cpf=cpf,
                processo=req.numero_processo,
                defaults={
                    'imagem': imagem,
                    'hash': _sha256(imagem),
                    'consentimento': True,
                    'ativo': True,
                    'origem': 'tablet',
                },
            )

        agora = timezone.now()
        termo = (
            'Assinatura eletrônica simples capturada em mesa digitalizadora, '
            f'vinculada ao requerimento {req.titulo} e ao processo '
            f'{req.numero_processo}, com identificação do signatário.'
        )
        assinatura, _ = RequerimentoAssinatura.objects.update_or_create(
            requerimento=req,
            nome=nome,
            defaults={
                'assinatura': origem,
                'cpf': cpf,
                'imagem': imagem,
                'hash': _sha256(
                    f'{req.hash}|{nome}|{imagem}|{agora.isoformat()}'),
                'assinado_em': agora,
                'ip': (request.META.get('REMOTE_ADDR') or '')[:64],
                'user_agent': (request.META.get('HTTP_USER_AGENT') or '')[:300],
                'termo': termo,
            },
        )
        assinaturas = set(req.assinaturas.values_list('nome', flat=True))
        todos = {
            (s.get('nome') or '').strip()
            for s in (req.signatarios or [])
        }
        if todos and todos <= assinaturas:
            req.status = 'assinado'
            req.save(update_fields=['status'])
        messages.success(request, f'Assinatura de {nome} registrada.')
        return redirect('projudi:requerimento_detail', pk=req.pk)


class RequerimentoGerarView(LoginRequiredMixin, View):
    def post(self, request, pk):
        req = get_object_or_404(_queryset(request), pk=pk)
        assinaturas = list(req.assinaturas.all())
        if req.modo_assinatura != 'servidor':
            pendentes = [
                (s.get('nome') or '').strip()
                for s in (req.signatarios or [])
                if not any(a.nome == (s.get('nome') or '').strip()
                           for a in assinaturas)
            ]
            if pendentes:
                messages.error(
                    request,
                    'Ainda faltam assinaturas: ' + ', '.join(pendentes))
                return redirect('projudi:requerimento_detail', pk=req.pk)

        html = _html_requerimento(req, assinaturas)
        _processo_local(request, req.numero_processo)
        req.html_final = html
        req.status = 'gerado'
        req.save(update_fields=['html_final', 'status'])
        messages.success(
            request,
            f'✅ Documento do requerimento #{req.pk} gerado. '
            'Use “Abrir documento” para imprimir/salvar PDF.')
        return redirect('projudi:requerimento_detail', pk=req.pk)


class RequerimentoDocumentoView(LoginRequiredMixin, View):
    def get(self, request, pk):
        req = get_object_or_404(_queryset(request), pk=pk)
        if not req.html_final:
            raise Http404('Documento ainda não gerado.')
        resposta = HttpResponse(
            req.html_final, content_type='text/html; charset=utf-8')
        if request.GET.get('download') == '1':
            nome = re.sub(
                r'[^0-9A-Za-z._-]+', '_', req.titulo or 'requerimento')
            resposta['Content-Disposition'] = (
                f'attachment; filename="{nome}.html"')
        return resposta
