"""Criação e execução de RAGs de certidão e movimentação simples.

Porta seletivamente as ferramentas do win:

- ``RagCertidaoCreateView``: cria RAG + modelo de certidão em uma tela;
- ``CriarRagMovimentacaoView``: cria RAG a partir de uma movimentação,
  inclusive clonando o fluxo de uma RAG base;
- ``ExecutarRagMovimentacaoView``: executa uma RAG simples na fila.
"""

from __future__ import annotations

import copy
import re
from datetime import datetime

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.views import View

from .certidao_layout import html_certidao_decurso, html_certidao_padrao
from .certidao_contexto import texto_seguranca_juizo
from .certidao_sugestao import (
    TIPOS_CERTIDAO, _texto_documento, _tipo_por_texto,
    limpar_texto_despacho,
)

OBSERVACAO_PADRAO = (
    'Certifico para os devidos fins o decurso do prazo '
    '({{ prazo_dias }} dias), conforme intimação - evento '
    '{{ evento_intimacao }}, em {{ data_intimacao }} '
    '(ÚLTIMO DIA - {{ ultimo_dia }}) e DECURSO DO PRAZO '
    'em {{ data_decurso }}.'
)

TIPOS_DECURSO = {
    'decurso_pagamento',
    'decurso_manifestacao_adjudicacao',
    'decurso_cumprimento_liminar',
    'decurso_contrarrazoes',
}

# Certidões vinculadas à parte/petição que não exigem um despacho como
# gatilho. Para os demais tipos, o texto do despacho continua obrigatório.
TIPOS_SEM_DESPACHO = {
    'contrarrazoes_inominado',
    'tempestividade_contrarrazoes',
    'decurso_contrarrazoes',
}


def _parse_intimacoes(texto):
    """Converte 'evento; parte; evento petição; segurança' em lista."""
    itens = []
    for linha in (texto or '').splitlines():
        linha = linha.strip()
        if not linha:
            continue
        partes = [p.strip() for p in re.split(r'[;|]', linha)]
        evento = next((p for p in partes if p.isdigit()), '')
        if not evento:
            continue
        restante = partes[1:] if partes[0] == evento else partes
        parte = restante[0] if restante and not restante[0].isdigit() else ''
        evento_peticao = next(
            (p for p in restante if p.isdigit()), '')
        seguranca = next(
            (p.lower() for p in restante
             if p.lower() in ('integral', 'parcial', 'nenhuma')), '')
        itens.append({
            'evento': evento,
            'parte': parte,
            'evento_peticao': evento_peticao,
            'seguranca': seguranca,
        })
    return itens


def _texto_do_evento(user, processo, processo_url, evento):
    """Busca o texto do despacho/decisão de um evento no Projudi."""
    from projudi.evento_processo_service import carregar_movimentacoes
    from projudi.processo_lookup import localizar_processo
    from projudi.services import ProjudiService

    if not processo_url:
        achado = localizar_processo(user, processo)
        if achado:
            processo_url = achado['url']
    if not processo_url:
        return '', None

    movs = carregar_movimentacoes(user, processo_url)
    mov = next(
        (m for m in movs if str(m.get('evento')) == str(evento)),
        None,
    )
    if not mov:
        return '', None

    texto = ''
    links = mov.get('links') or []
    if links:
        sessao = ProjudiService(user)._get_session_from_cookies()
        if sessao:
            session, _ = sessao
            texto = _texto_documento(session, links[0])
    if not texto.strip():
        texto = mov.get('texto') or ''
    return limpar_texto_despacho(texto), mov.get('data')


def _template_do_tipo(tipo):
    from processes.models import DocumentTemplate

    mapa = {
        'inominado': 'Certidão de Recurso Inominado (COJE)',
        'contrarrazoes_inominado': 'Certidão de Prazo',
        'tempestividade_contrarrazoes': 'Certidão de Prazo',
        'decurso_contrarrazoes': (
            'RECORRENTE ESPECÍFICO - DECURSO DO PRAZO PARA '
            'CONTRARRAZÕES AO RECURSO'
        ),
        'cumprimento_sentenca': 'Certidão de Prazo — Modelo Base',
        'pagamento_impugnacao_penhora': 'Certidão de Prazo — Modelo Base',
        'impugnacao_embargos_execucao': 'Certidão de Prazo — Modelo Base',
        'decurso_pagamento': (
            'Certidão de Decurso de Prazo para Pagamento Voluntário'
        ),
        'decurso_manifestacao_adjudicacao': (
            'Certidão de Decurso do Prazo sobre Pedido de Adjudicação'
        ),
        'decurso_cumprimento_liminar': (
            'Decurso de Prazo Cumprimento de Liminar'
        ),
        'transito_julgado': 'Certidão de Tempestividade / Trânsito (DJEN)',
    }
    nome = mapa.get(tipo, '')
    tpl = DocumentTemplate.objects.filter(
        name=nome, template_type='certidao', active=True,
    ).first()
    if tpl:
        return tpl
    # Fallbacks para bases locais com nomes próximos.
    for candidato in (
        'Certidão de Prazo — Modelo Base',
        'Certidão de Prazo',
        'Certidão de Recurso Inominado',
    ):
        tpl = DocumentTemplate.objects.filter(
            name=candidato, template_type='certidao', active=True,
        ).first()
        if tpl:
            return tpl
    return None


def _limpar_cache(processo, documento=''):
    from django.core.cache import cache
    for chave in (
        f'certidao_sugestao_v2:{processo}:{documento}',
        f'certidao_sugestao_v1:{processo}:{documento}',
    ):
        cache.delete(chave)


class ExecutarRagMovimentacaoView(LoginRequiredMixin, View):
    """Executa uma RAG de movimentação simples encontrada na fila."""

    def post(self, request):
        from processes.models import RAGExample
        from processes.rag_movimentacao import rag_movimentacao_simples
        from projudi.services import ProjudiService

        rag_id = (request.POST.get('rag_id') or '').strip()
        processo = (request.POST.get('processo') or '').strip()
        link_processo = (
            request.POST.get('link_processo') or '').strip()
        link_movimentar = (
            request.POST.get('movimentar') or '').strip()
        texto = (request.POST.get('texto_movimentacao') or '').strip()
        link_documento = (
            request.POST.get('link_documento') or '').strip()
        voltar = HttpResponseRedirect(reverse('projudi:movimentacoes'))
        if not rag_id.isdigit() or not processo:
            messages.error(request, 'RAG ou processo não informado.')
            return voltar
        rag = RAGExample.objects.filter(id=int(rag_id)).first()
        if not rag:
            messages.error(
                request,
                f'RAG #{rag_id} não encontrada. Atualize a fila.',
            )
            return voltar
        if not rag.active:
            messages.error(
                request,
                f'RAG #{rag.id} está inativa. Ative-a antes de executar.',
            )
            return voltar
        if not rag_movimentacao_simples(rag, incluir_intimacao=True):
            messages.error(
                request,
                f'RAG #{rag.id} não é de movimentação simples. Confira '
                'tipo de certidão vazio e sequência sem AR/mandado/ofício.',
            )
            return voltar
        sessao = ProjudiService(
            request.user)._get_session_from_cookies()
        if not sessao:
            messages.error(request, 'Sessão do Projudi não disponível.')
            return voltar
        session, cookies = sessao
        try:
            from expedir_rapido import _executar_sequencia_rapido

            mov = {
                'processo': processo,
                'link_processo': link_processo or rag.process.projudi_url,
                'movimentar': link_movimentar,
            }
            # A fila envia apenas tipo + data no campo oculto. Para os
            # placeholders de evento/prazo, usamos o documento ATUAL da
            # movimentação; a observação da RAG é só fallback.
            texto_execucao = (texto or '').strip()
            if link_documento:
                try:
                    from .certidao_sugestao import _texto_documento
                    texto_documento = _texto_documento(
                        session, link_documento)
                    if len((texto_documento or '').strip()) >= 30:
                        texto_execucao = texto_documento
                except Exception:
                    pass
            if len(texto_execucao) < 80:
                texto_execucao = (
                    rag.despacho_observacao
                    or rag.despacho_ato
                    or texto_execucao
                )
            resultado = _executar_sequencia_rapido(
                rag.sequencia_cumprimento, mov, processo,
                texto_execucao,
                session, cookies, request.user, rag,
            )
            if resultado and resultado.get('intimacao_falhou'):
                messages.warning(
                    request,
                    f'⚠️ A RAG #{rag.id} foi processada, mas a intimação '
                    'eletrônica não foi confirmada. Confira no Projudi.',
                )
            elif resultado and resultado.get('falhou'):
                motivo = (resultado.get('motivo_falha') or '').strip()
                messages.warning(
                    request,
                    f'⚠️ A RAG #{rag.id} foi processada, mas '
                    + (motivo or 'um passo não foi confirmado.')
                    + ' Confira os logs e o Projudi.',
                )
            else:
                messages.success(
                    request,
                    f'✅ RAG de movimentação #{rag.id} executada para '
                    f'{processo}.',
                )
        except Exception as exc:
            messages.error(request, f'Erro ao executar RAG #{rag.id}: {exc}')
        return voltar


class CriarRagMovimentacaoView(LoginRequiredMixin, View):
    """Cria RAG de certidão ou de movimentação a partir da fila."""

    def post(self, request):
        from base.utils import normalize_process_number
        from processes.models import RAGExample, Process
        from processes.rag_movimentacao import rag_movimentacao_simples
        from projudi.services import ProjudiService

        processo = (request.POST.get('processo') or '').strip()
        tipo = (request.POST.get('tipo') or '').strip()
        data = (request.POST.get('data') or '').strip()
        link_processo = (
            request.POST.get('link_processo') or '').strip()
        link_documento = (
            request.POST.get('link_documento') or '').strip()
        texto_movimentacao = (
            request.POST.get('texto_movimentacao') or '').strip()
        evento = (request.POST.get('evento') or '').strip()
        forcar = request.POST.get('forcar') == '1'
        modo = (request.POST.get('modo') or 'certidao').strip().lower()
        if modo not in ('certidao', 'movimentacao'):
            modo = 'certidao'
        rag_base_id = (request.POST.get('rag_base_id') or '').strip()
        rag_base = None
        if modo == 'movimentacao' and rag_base_id.isdigit():
            base = RAGExample.objects.filter(
                id=int(rag_base_id), active=True).first()
            if base and rag_movimentacao_simples(
                    base, incluir_intimacao=True):
                rag_base = base

        rag_base_certidao_id = (
            request.POST.get('rag_base_certidao_id') or '').strip()
        rag_base_certidao = None
        if modo == 'certidao' and rag_base_certidao_id.isdigit():
            base_cert = RAGExample.objects.filter(
                id=int(rag_base_certidao_id), active=True).first()
            if base_cert and (
                base_cert.tipo_certidao
                or base_cert.suggested_templates.filter(
                    template_type='certidao', active=True).exists()
            ):
                rag_base_certidao = base_cert

        voltar = HttpResponseRedirect(reverse('projudi:movimentacoes'))
        if not processo:
            messages.error(
                request, 'Movimentação sem processo para gerar a RAG.')
            return voltar

        resultado = ProjudiService(
            request.user)._get_session_from_cookies()
        if not resultado:
            messages.error(request, 'Sessão do Projudi não disponível.')
            return voltar
        session, _ = resultado

        texto = (
            _texto_documento(session, link_documento)
            if link_documento else '')
        texto = limpar_texto_despacho(texto)
        usou_texto_movimentacao = False
        if len(texto.strip()) < 30 and texto_movimentacao:
            texto = limpar_texto_despacho(texto_movimentacao)
            usou_texto_movimentacao = True
        if not texto.strip():
            messages.error(
                request,
                'Não há documento nem texto da movimentação para gerar a RAG.',
            )
            return voltar

        numero = normalize_process_number(processo)
        proc = Process.objects.filter(number_normalized=numero).first()
        tenant = getattr(request.user, 'tenant', None)
        if tenant is None and proc is not None:
            tenant = proc.tenant
        if tenant is None:
            from accounts.models import Tenant
            tenant = Tenant.objects.first()
        if tenant is None:
            messages.error(
                request, 'Nenhum tenant cadastrado para criar a RAG.')
            return voltar
        if not proc:
            proc = Process.objects.create(
                number=processo,
                number_normalized=numero,
                tenant=tenant,
                status='analyzing',
                projudi_url=link_processo,
            )

        documentos = []
        if link_documento:
            documentos.append({
                'nome': f'Documento — {data or tipo or "movimentação"}',
                'url': link_documento,
            })

        existente = None
        if not forcar:
            candidatas = RAGExample.objects.filter(
                process=proc,
                despacho_observacao=texto,
            )
            if modo == 'movimentacao':
                candidatas = candidatas.filter(tipo_certidao='')
                if rag_base:
                    candidatas = candidatas.exclude(id=rag_base.id)
            else:
                candidatas = candidatas.exclude(tipo_certidao='')
                if rag_base_certidao:
                    candidatas = candidatas.exclude(
                        id=rag_base_certidao.id)
            existente = candidatas.first()
        if existente:
            messages.info(
                request,
                f'Essa movimentação já tem uma RAG cadastrada '
                f'(#{existente.id}).',
            )
            if request.user.is_staff:
                return HttpResponseRedirect(reverse(
                    'admin:processes_ragexample_change',
                    args=[existente.id],
                ))
            return voltar

        if modo == 'movimentacao':
            if rag_base:
                sequencia = copy.deepcopy(
                    rag_base.sequencia_cumprimento or [])
            else:
                sequencia = [{
                    'tipo': 'movimentacao',
                    'observacao': texto[:500],
                    'codigo_mov': '581',
                    'descricao_mov': (
                        tipo or 'Cumprimento de Decisão')[:100],
                }]
            rag = RAGExample.objects.create(
                process=proc,
                tenant=tenant,
                rag_base=rag_base,
                despacho_ato=(
                    tipo
                    or (rag_base.despacho_ato if rag_base else '')
                    or 'Movimentação'
                )[:200],
                despacho_observacao=texto,
                despacho_data=data,
                evento_despacho=evento,
                documentos=documentos,
                tipo_certidao='',
                sequencia_cumprimento=sequencia,
                tipo_localizador=(
                    rag_base.tipo_localizador if rag_base else ''),
                localizador=rag_base.localizador if rag_base else '',
                tipo_conclusao=(
                    rag_base.tipo_conclusao if rag_base else ''),
                juiz_conclusao=(
                    rag_base.juiz_conclusao if rag_base else ''),
                seguranca_juizo=(
                    rag_base.seguranca_juizo if rag_base else ''),
                similaridade_minima=(
                    rag_base.similaridade_minima if rag_base else None),
                frases_bloqueio=(
                    copy.deepcopy(rag_base.frases_bloqueio or [])
                    if rag_base else []),
                exigir_todas_frases=(
                    rag_base.exigir_todas_frases
                    if rag_base else False),
                active=True,
            )
            origem = (
                f'fluxo da RAG base #{rag_base.id}'
                if rag_base else 'movimentação simples')
            messages.success(
                request,
                f'✅ RAG de movimentação #{rag.id} criada a partir do '
                f'{origem}. Revise a observação e os passos no admin.',
            )
            if request.user.is_staff:
                return HttpResponseRedirect(reverse(
                    'admin:processes_ragexample_change', args=[rag.id]))
            return voltar

        base_cert = rag_base_certidao
        tipo_certidao = (
            (base_cert.tipo_certidao if base_cert else '')
            or _tipo_por_texto(texto)
        )
        rag = RAGExample.objects.create(
            process=proc,
            tenant=tenant,
            rag_base=base_cert,
            despacho_ato=(
                tipo
                or (base_cert.despacho_ato if base_cert else '')
                or 'Movimentação'
            )[:200],
            despacho_observacao=texto,
            despacho_data=data,
            evento_despacho=evento,
            documentos=documentos,
            tipo_certidao=tipo_certidao,
            despacho_autor=(
                base_cert.despacho_autor if base_cert else ''),
            evento_peticao=(
                base_cert.evento_peticao if base_cert else ''),
            evento_intimacao=(
                base_cert.evento_intimacao if base_cert else ''),
            intimacoes=(
                copy.deepcopy(base_cert.intimacoes or [])
                if base_cert else []),
            tipo_localizador=(
                base_cert.tipo_localizador if base_cert else ''),
            localizador=base_cert.localizador if base_cert else '',
            tipo_conclusao=(
                base_cert.tipo_conclusao if base_cert else ''),
            juiz_conclusao=(
                base_cert.juiz_conclusao if base_cert else ''),
            seguranca_juizo=(
                base_cert.seguranca_juizo if base_cert else ''),
            situacao_recurso=(
                base_cert.situacao_recurso if base_cert else ''),
            similaridade_minima=(
                base_cert.similaridade_minima if base_cert else None),
            prazo_dias=base_cert.prazo_dias if base_cert else None,
            data_protocolo=(
                base_cert.data_protocolo if base_cert else ''),
            modo_saida=(
                base_cert.modo_saida if base_cert else 'certidao'),
            observacao_tempestiva=(
                base_cert.observacao_tempestiva if base_cert else ''),
            observacao_intempestiva=(
                base_cert.observacao_intempestiva if base_cert else ''),
            acoes_fluxo=(
                copy.deepcopy(base_cert.acoes_fluxo or [])
                if base_cert else []),
            frases_bloqueio=(
                copy.deepcopy(base_cert.frases_bloqueio or [])
                if base_cert else []),
            exigir_todas_frases=(
                base_cert.exigir_todas_frases if base_cert else False),
            sequencia_cumprimento=(
                copy.deepcopy(base_cert.sequencia_cumprimento or [])
                if base_cert else []),
            active=True,
        )
        templates_base = []
        if base_cert:
            templates_base = list(
                base_cert.suggested_templates.filter(
                    template_type='certidao', active=True)
            )
        if templates_base:
            rag.suggested_templates.set(templates_base)
            template = templates_base[0]
        else:
            template = _template_do_tipo(tipo_certidao)
            if template:
                rag.suggested_templates.add(template)
        _limpar_cache(processo, link_documento)
        origem = (
            f'RAG de certidão base #{base_cert.id}'
            if base_cert else 'movimentação'
        )
        messages.success(
            request,
            f'✅ RAG #{rag.id} criada a partir da {origem}'
            + (' usando o texto da movimentação'
               if usou_texto_movimentacao else ' usando o documento')
            + (f'. Modelo: "{template.name}".' if template else '.')
            + ' Revise as diferenças no admin antes de usar.',
        )
        if request.user.is_staff:
            return HttpResponseRedirect(reverse(
                'admin:processes_ragexample_change', args=[rag.id]))
        return voltar


class NovaRagMovimentacaoView(LoginRequiredMixin, View):
    """Cria uma nova RAG de movimentação simples a partir de outra.

    Copia a sequência, localizadores, prazos, flags e modelos sugeridos,
    mas permite informar outro processo e outro texto de despacho.
    """

    template_name = 'projudi/rag_movimentacao_nova.html'

    def _bases(self):
        from processes.models import RAGExample
        from processes.rag_movimentacao import rag_movimentacao_simples

        return [
            rag for rag in (
                RAGExample.objects.filter(active=True)
                .select_related('process')
                .order_by('-created_at')
            )
            if rag_movimentacao_simples(rag, incluir_intimacao=True)
        ]

    def get(self, request):
        from processes.models import RAGExample

        bases = self._bases()
        base_id = (request.GET.get('base') or '').strip()
        base = None
        if base_id.isdigit():
            base = next(
                (r for r in bases if str(r.id) == base_id), None)
        return render(request, self.template_name, {
            'bases': bases,
            'base_selecionada': base,
            'processo_padrao': (
                base.process.number if base and base.process else ''),
            'is_staff': request.user.is_staff,
        })

    def post(self, request):
        from base.utils import normalize_process_number
        from processes.models import Process, RAGExample
        from processes.rag_movimentacao import rag_movimentacao_simples

        voltar = HttpResponseRedirect(reverse(
            'projudi:rag_movimentacao_nova'))
        base_id = (request.POST.get('base_id') or '').strip()
        base = None
        if base_id.isdigit():
            base = RAGExample.objects.filter(
                id=int(base_id), active=True).select_related('process').first()
        if not base or not rag_movimentacao_simples(
                base, incluir_intimacao=True):
            messages.error(
                request,
                'Escolha uma RAG de movimentação simples ativa como base.',
            )
            return voltar

        numero = (request.POST.get('processo') or '').strip()
        if not numero:
            numero = base.process.number
        numero_norm = normalize_process_number(numero)
        if not numero_norm:
            messages.error(request, 'Informe um número de processo válido.')
            return voltar

        tenant = getattr(request.user, 'tenant', None)
        if tenant is None:
            tenant = base.tenant or getattr(base.process, 'tenant', None)
        if tenant is None:
            from accounts.models import Tenant
            tenant = Tenant.objects.first()
        if tenant is None:
            messages.error(
                request, 'Nenhum tenant cadastrado para criar a RAG.')
            return voltar

        proc = Process.objects.filter(
            number_normalized=numero_norm).first()
        if proc is None:
            proc = Process.objects.create(
                number=numero,
                number_normalized=numero_norm,
                tenant=tenant,
                status='analyzing',
            )

        ato = (request.POST.get('despacho_ato') or '').strip()
        observacao = (request.POST.get('despacho_observacao') or '').strip()
        evento = (request.POST.get('evento_despacho') or '').strip()

        campos = [
            'despacho_data', 'despacho_autor', 'evento_peticao',
            'evento_intimacao', 'cumprimentos', 'documentos',
            'tipo_localizador', 'localizador', 'tipo_conclusao',
            'juiz_conclusao', 'seguranca_juizo', 'similaridade_minima',
            'acoes_fluxo', 'prazo_dias', 'data_protocolo', 'modo_saida',
            'observacao_tempestiva', 'observacao_intempestiva',
            'frases_bloqueio', 'exigir_todas_frases', 'intimacoes',
        ]
        valores = {
            campo: copy.deepcopy(getattr(base, campo))
            for campo in campos
        }
        rag = RAGExample.objects.create(
            process=proc,
            tenant=tenant,
            rag_base=base,
            despacho_ato=(ato or base.despacho_ato or 'Movimentação')[:200],
            despacho_observacao=(
                observacao or base.despacho_observacao or ''),
            evento_despacho=(evento or base.evento_despacho or ''),
            tipo_certidao='',
            sequencia_cumprimento=copy.deepcopy(
                base.sequencia_cumprimento or []),
            active=True,
            **valores,
        )
        rag.suggested_templates.set(base.suggested_templates.all())
        messages.success(
            request,
            f'✅ RAG simples #{rag.id} criada a partir da RAG #{base.id}. '
            'Revise a observação e os passos antes de executar.',
        )
        if request.user.is_staff:
            return HttpResponseRedirect(reverse(
                'admin:processes_ragexample_change', args=[rag.id]))
        return HttpResponseRedirect(reverse('projudi:movimentacoes'))


class RagCertidaoCreateView(LoginRequiredMixin, View):
    """Cadastro rápido de RAG + modelo de certidão em uma única tela."""

    template_name = 'projudi/certidao_rag_form.html'

    def _contexto(self, **extra):
        from processes.models import DocumentTemplate

        grupos_certidao = {}
        for tipo in TIPOS_CERTIDAO:
            grupos_certidao.setdefault(
                tipo.get('grupo') or 'Outros', []
            ).append(tipo)
        context = {
            'tipos_certidao': TIPOS_CERTIDAO,
            'grupos_certidao': grupos_certidao,
            'modelos_base': DocumentTemplate.objects.filter(
                template_type='certidao', active=True,
            ).order_by('name'),
            'modelo_base': '',
            'processo': '',
            'processo_url': '',
            'evento_despacho': '',
            'evento_peticao': '',
            'evento_impugnacao': '',
            'evento_intimacao': '',
            'intimacoes_texto': '',
            'data_protocolo': '',
            'seguranca_juizo': '',
            'situacao_recurso': '',
            'similaridade_minima': '',
            'calculo': None,
            'ato': 'DESPACHO',
            'texto_despacho': '',
            'tipo_certidao': '',
            'prazo_dias': '',
            'data_protocolo': '',
            'modo_saida': 'certidao',
            'observacao_tempestiva': OBSERVACAO_PADRAO,
            'observacao_intempestiva': OBSERVACAO_PADRAO,
            'nome_modelo': '',
            'texto_certidao': '',
            'tipo_localizador': '',
            'localizador': '',
            'tipo_conclusao': '18',
            'juiz_conclusao': '41201',
            'acoes_fluxo': [],
        }
        context.update(extra)
        return context

    def _render(self, request, **dados):
        return render(request, self.template_name, self._contexto(**dados))

    def get(self, request):
        from processes.models import DocumentTemplate, RAGExample

        modelo_base = (request.GET.get('modelo_base') or '').strip()
        rag_base_id = (request.GET.get('rag_base') or '').strip()
        texto_certidao = (
            request.GET.get('texto_certidao') or '').strip()
        dados = {
            'processo': (request.GET.get('processo') or '').strip(),
            'processo_url': (request.GET.get('url') or '').strip(),
            'evento_despacho': (
                request.GET.get('evento') or '').strip(),
            'texto_despacho': (
                request.GET.get('texto_despacho') or '').strip(),
            'tipo_certidao': (
                request.GET.get('tipo_certidao') or '').strip(),
            'texto_certidao': texto_certidao,
            'nome_modelo': '',
            'modelo_base': modelo_base,
        }

        if modelo_base.isdigit():
            base = DocumentTemplate.objects.filter(
                pk=int(modelo_base), template_type='certidao', active=True,
            ).first()
            if base:
                dados['texto_certidao'] = base.html_template
                dados['nome_modelo'] = f'{base.name} (cópia)'

        if rag_base_id.isdigit():
            base_rag = (
                RAGExample.objects
                .select_related('process')
                .prefetch_related('suggested_templates')
                .filter(pk=int(rag_base_id), active=True)
                .first()
            )
            if base_rag:
                ato = (base_rag.despacho_ato or '').upper()
                if 'DECIS' in ato:
                    ato_form = 'DECISÃO'
                elif 'SENTEN' in ato:
                    ato_form = 'SENTENÇA'
                else:
                    ato_form = 'DESPACHO'
                template = base_rag.suggested_templates.filter(
                    template_type='certidao', active=True,
                ).first()
                dados.update({
                    'processo': (
                        base_rag.process.number
                        if base_rag.process else dados['processo']),
                    'processo_url': (
                        base_rag.process.projudi_url
                        if base_rag.process else dados['processo_url']),
                    'evento_despacho': base_rag.evento_despacho,
                    'evento_peticao': base_rag.evento_peticao,
                    'evento_impugnacao': (
                        base_rag.evento_peticao
                        if base_rag.tipo_certidao ==
                        'impugnacao_embargos_execucao' else ''),
                    'evento_intimacao': base_rag.evento_intimacao,
                    'intimacoes_texto': '\n'.join(
                        f"{item.get('evento', '')}; "
                        f"{item.get('parte', '')}; "
                        f"{item.get('evento_peticao', '')}; "
                        f"{item.get('seguranca', '')}"
                        for item in (base_rag.intimacoes or [])
                        if item.get('evento')
                    ),
                    'ato': ato_form,
                    'texto_despacho': base_rag.despacho_observacao,
                    'tipo_certidao': base_rag.tipo_certidao,
                    'prazo_dias': (
                        base_rag.prazo_dias
                        if base_rag.prazo_dias else ''),
                    'data_protocolo': base_rag.data_protocolo or '',
                    'modo_saida': base_rag.modo_saida or 'certidao',
                    'observacao_tempestiva': (
                        base_rag.observacao_tempestiva
                        or OBSERVACAO_PADRAO),
                    'observacao_intempestiva': (
                        base_rag.observacao_intempestiva
                        or OBSERVACAO_PADRAO),
                    'tipo_localizador': base_rag.tipo_localizador,
                    'localizador': base_rag.localizador,
                    'tipo_conclusao': base_rag.tipo_conclusao or '18',
                    'juiz_conclusao': base_rag.juiz_conclusao or '41201',
                    'seguranca_juizo': base_rag.seguranca_juizo or '',
                    'situacao_recurso': base_rag.situacao_recurso or '',
                    'similaridade_minima': (
                        base_rag.similaridade_minima
                        if base_rag.similaridade_minima is not None else ''),
                    'acoes_fluxo': list(base_rag.acoes_fluxo or []),
                    'texto_certidao': (
                        template.html_template
                        if template else dados['texto_certidao']),
                    'nome_modelo': (
                        f'{template.name} (cópia)'
                        if template else dados['nome_modelo']),
                })
        return self._render(request, **dados)

    def post(self, request):
        from base.utils import normalize_process_number
        from processes.models import DocumentTemplate, Process, RAGExample

        processo = (request.POST.get('processo') or '').strip()
        processo_url = (request.POST.get('processo_url') or '').strip()
        evento_despacho = (
            request.POST.get('evento_despacho') or '').strip()
        evento_peticao = (
            request.POST.get('evento_peticao') or '').strip()
        evento_impugnacao = (
            request.POST.get('evento_impugnacao') or '').strip()
        evento_intimacao = (
            request.POST.get('evento_intimacao') or '').strip()
        intimacoes_texto = (
            request.POST.get('intimacoes_texto') or '').strip()
        intimacoes = _parse_intimacoes(intimacoes_texto)
        data_protocolo_txt = (
            request.POST.get('data_protocolo') or '').strip()
        seguranca_juizo = (
            request.POST.get('seguranca_juizo') or '').strip()
        situacao_recurso = (
            request.POST.get('situacao_recurso') or '').strip()
        similaridade_txt = (
            request.POST.get('similaridade_minima') or '').strip()
        similaridade_minima = (
            int(similaridade_txt)
            if similaridade_txt.isdigit()
            and 1 <= int(similaridade_txt) <= 100 else None)
        modelo_base = (request.POST.get('modelo_base') or '').strip()
        acao = (request.POST.get('acao') or 'salvar').strip()
        ato = (request.POST.get('ato') or 'DESPACHO').strip().upper()
        texto_despacho = (
            request.POST.get('texto_despacho') or '').strip()
        tipo_certidao = (
            request.POST.get('tipo_certidao') or '').strip()
        modo_saida = (
            request.POST.get('modo_saida') or 'certidao').strip()
        observacao_tempestiva = (
            request.POST.get('observacao_tempestiva') or '').strip()
        observacao_intempestiva = (
            request.POST.get('observacao_intempestiva') or '').strip()
        prazo_dias_txt = (
            request.POST.get('prazo_dias') or '').strip()
        prazo_dias = (
            int(prazo_dias_txt)
            if prazo_dias_txt.isdigit() and int(prazo_dias_txt) > 0
            else None)
        nome_modelo = (request.POST.get('nome_modelo') or '').strip()
        texto_certidao = (
            request.POST.get('texto_certidao') or '').strip()
        tipo_localizador = (
            request.POST.get('tipo_localizador') or '').strip()
        localizador = (request.POST.get('localizador') or '').strip()
        tipo_conclusao = (
            request.POST.get('tipo_conclusao') or '18').strip()
        juiz_conclusao = (
            request.POST.get('juiz_conclusao') or '41201').strip()
        acoes_fluxo = [
            nome for nome in (
                'juntar', 'intimar', 'localizador', 'contadoria',
                'conclusao', 'mp',
            )
            if request.POST.get(f'fluxo_{nome}') == 'on'
        ]

        tipos = {t['valor']: t for t in TIPOS_CERTIDAO}
        if (tipo_certidao == 'impugnacao_embargos_execucao'
                and not evento_peticao):
            evento_peticao = evento_impugnacao
        dados = {
            'processo': processo,
            'processo_url': processo_url,
            'evento_despacho': evento_despacho,
            'evento_peticao': evento_peticao,
            'evento_impugnacao': evento_impugnacao,
            'evento_intimacao': evento_intimacao,
            'intimacoes_texto': intimacoes_texto,
            'data_protocolo': data_protocolo_txt,
            'seguranca_juizo': seguranca_juizo,
            'situacao_recurso': situacao_recurso,
            'similaridade_minima': (
                similaridade_minima if similaridade_minima is not None
                else ''),
            'modelo_base': modelo_base,
            'ato': ato,
            'texto_despacho': texto_despacho,
            'tipo_certidao': tipo_certidao,
            'prazo_dias': prazo_dias_txt,
            'modo_saida': modo_saida,
            'observacao_tempestiva': observacao_tempestiva,
            'observacao_intempestiva': observacao_intempestiva,
            'nome_modelo': nome_modelo,
            'texto_certidao': texto_certidao,
            'tipo_localizador': tipo_localizador,
            'localizador': localizador,
            'tipo_conclusao': tipo_conclusao,
            'juiz_conclusao': juiz_conclusao,
            'acoes_fluxo': acoes_fluxo,
        }

        if acao == 'carregar_modelo':
            base = None
            if modelo_base.isdigit():
                base = DocumentTemplate.objects.filter(
                    pk=int(modelo_base), template_type='certidao',
                    active=True,
                ).first()
            if base:
                dados['texto_certidao'] = base.html_template
                dados['nome_modelo'] = f'{base.name} (cópia)'
            else:
                messages.warning(
                    request, 'Escolha um modelo existente para copiar.')
            return self._render(request, **dados)

        if evento_despacho and not evento_despacho.isdigit():
            messages.error(
                request,
                'Evento do despacho inválido. Informe apenas o número.')
            return self._render(request, **dados)

        data_evento = None
        if not texto_despacho and evento_despacho and processo:
            texto_despacho, data_evento = _texto_do_evento(
                request.user, processo, processo_url, evento_despacho)
            if not texto_despacho:
                messages.error(
                    request,
                    'Não localizei o texto do evento '
                    f'{evento_despacho}. Confira o número ou cole o texto '
                    'do despacho manualmente.')
                return self._render(request, **dados)
            dados['texto_despacho'] = texto_despacho

        if not processo:
            messages.error(request, 'Informe o processo.')
            return self._render(request, **dados)
        if not texto_despacho:
            if tipo_certidao in TIPOS_SEM_DESPACHO:
                texto_despacho = (
                    texto_certidao
                    or observacao_tempestiva
                    or observacao_intempestiva
                    or f'Certidão {tipo_certidao}'
                )
                dados['texto_despacho'] = texto_despacho
            else:
                messages.error(
                    request,
                    'Informe o processo e o evento ou o texto do despacho.')
                return self._render(request, **dados)

        data_protocolo = None
        if data_protocolo_txt:
            try:
                data_protocolo = datetime.strptime(
                    data_protocolo_txt, '%d/%m/%Y').date()
            except ValueError:
                data_protocolo = None
        if not data_protocolo and evento_peticao and processo:
            if not evento_peticao.isdigit():
                messages.error(request, 'Evento da petição inválido.')
                return self._render(request, **dados)
            from projudi.evento_processo_service import data_evento_processo
            if not processo_url:
                from projudi.processo_lookup import localizar_processo
                achado = localizar_processo(request.user, processo)
                if achado:
                    processo_url = achado['url']
                    dados['processo_url'] = processo_url
            if processo_url:
                data_protocolo = data_evento_processo(
                    request.user, processo_url, evento_peticao)
                if data_protocolo:
                    data_protocolo_txt = data_protocolo.strftime('%d/%m/%Y')
                    dados['data_protocolo'] = data_protocolo_txt

        if (tipo_certidao == 'impugnacao_embargos_execucao'
                and not data_protocolo
                and not evento_impugnacao
                and not evento_peticao):
            messages.error(
                request,
                'Informe o evento da impugnação/embargos. A data do '
                'protocolo é opcional e será buscada pelo evento.'
            )
            return self._render(request, **dados)

        if acao == 'calcular':
            if tipo_certidao not in (
                    'impugnacao_embargos_execucao',
                    'decurso_pagamento',
                    'decurso_manifestacao_adjudicacao',
                    'decurso_cumprimento_liminar'):
                messages.info(
                    request,
                    'O cálculo de tempestividade está disponível para '
                    'impugnação/embargos e certidões de decurso.')
                return self._render(request, **dados)
            if not data_protocolo:
                messages.error(
                    request,
                    'Informe a data do protocolo ou o evento da petição '
                    'para calcular a tempestividade.')
                return self._render(request, **dados)
            from projudi.decurso_pagamento_service import (
                DecursoPagamentoService,
            )
            try:
                resultado = DecursoPagamentoService(
                    request.user).analisar(
                        processo,
                        evento=evento_despacho,
                        dias=prazo_dias or 15,
                    )
            except Exception as exc:
                messages.error(request, f'Erro no cálculo: {exc}')
                return self._render(request, **dados)
            if resultado.get('erro'):
                messages.error(request, resultado['erro'])
                return self._render(request, **dados)
            tempestivo = data_protocolo <= resultado['ultimo_dia']
            data_intimacao = resultado.get('data_intimacao')
            calculo = {
                'tempestivo': tempestivo,
                'data_protocolo': data_protocolo,
                'ultimo_dia': resultado['ultimo_dia'],
                'data_decurso': resultado['data_decurso'],
                'data_intimacao': data_intimacao,
                'evento_intimacao': resultado.get('evento_intimacao'),
                'meio_label': resultado.get('meio_label'),
                'data_publicacao': (
                    resultado.get('data_publicacao') or data_intimacao),
                'data_inicio_contagem': (
                    resultado.get('data_inicio_contagem')
                    or resultado.get('data_inicio')),
            }
            dados['calculo'] = calculo
            return self._render(request, **dados)

        if modo_saida == 'certidao' and not texto_certidao:
            texto_certidao = (
                observacao_intempestiva or observacao_tempestiva)
            dados['texto_certidao'] = texto_certidao
        if modo_saida == 'certidao' and not texto_certidao:
            messages.error(request, 'Informe o texto da certidão.')
            return self._render(request, **dados)
        if (modo_saida != 'certidao'
                and not observacao_tempestiva
                and not observacao_intempestiva):
            messages.error(
                request,
                'Informe a observação tempestiva e/ou a intempestiva.')
            return self._render(request, **dados)
        if tipo_certidao not in tipos:
            messages.error(request, 'Escolha o tipo de certidão.')
            return self._render(request, **dados)

        numero = normalize_process_number(processo)
        if len(numero) < 15:
            messages.error(request, 'Número do processo inválido.')
            return self._render(request, **dados)
        numero = numero.zfill(20)

        proc = Process.objects.filter(number_normalized=numero).first()
        tenant = getattr(request.user, 'tenant', None)
        if tenant is None and proc is not None:
            tenant = proc.tenant
        if tenant is None:
            from accounts.models import Tenant
            tenant = Tenant.objects.first()
        if tenant is None:
            messages.error(request, 'Nenhum tenant cadastrado.')
            return self._render(request, **dados)
        if proc is None:
            proc = Process.objects.create(
                number=processo,
                number_normalized=numero,
                tenant=tenant,
                status='analyzing',
                projudi_url=processo_url,
            )
        elif processo_url and not proc.projudi_url:
            proc.projudi_url = processo_url
            proc.save(update_fields=['projudi_url'])

        if '<' in texto_certidao or '>' in texto_certidao:
            html_certidao = texto_certidao
        elif tipo_certidao in TIPOS_DECURSO:
            html_certidao = html_certidao_decurso(texto_certidao)
        else:
            html_certidao = html_certidao_padrao(texto_certidao)

        rag = RAGExample.objects.create(
            process=proc,
            tenant=tenant,
            evento_despacho=evento_despacho,
            evento_peticao=evento_peticao,
            evento_intimacao=evento_intimacao,
            intimacoes=intimacoes,
            despacho_ato=ato[:200],
            despacho_observacao=texto_despacho,
            despacho_data=(
                data_evento.strftime('%d/%m/%Y')
                if data_evento else datetime.now().strftime('%d/%m/%Y')
            ),
            tipo_certidao=tipo_certidao,
            prazo_dias=prazo_dias,
            data_protocolo=data_protocolo_txt,
            modo_saida=modo_saida,
            observacao_tempestiva=observacao_tempestiva,
            observacao_intempestiva=observacao_intempestiva,
            tipo_localizador=tipo_localizador,
            localizador=localizador,
            tipo_conclusao=tipo_conclusao,
            juiz_conclusao=juiz_conclusao,
            seguranca_juizo=seguranca_juizo,
            situacao_recurso=situacao_recurso,
            similaridade_minima=similaridade_minima,
            acoes_fluxo=acoes_fluxo,
            active=True,
        )
        modelo = None
        if texto_certidao:
            modelo = DocumentTemplate.objects.create(
                name=(
                    nome_modelo
                    or f'Certidão RAG #{rag.id} — '
                       f'{tipos[tipo_certidao]["label"]}'
                ),
                template_type='certidao',
                description=texto_despacho[:500],
                html_template=html_certidao,
                active=True,
            )
            rag.suggested_templates.add(modelo)

        if modelo:
            messages.success(
                request,
                f'✅ RAG #{rag.id} e modelo "{modelo.name}" criados e '
                'vinculados. Revise na lista de RAGs.',
            )
        else:
            messages.success(
                request,
                f'✅ RAG #{rag.id} criada para saída '
                f'{rag.get_modo_saida_display()}. Revise na lista de RAGs.',
            )
        return HttpResponseRedirect(reverse('projudi:rag_certidoes'))


class GerarObservacaoRagView(LoginRequiredMixin, View):
    """Gera uma observação 11383 ou uma prévia de intimação 581 pela RAG.

    A escolha entre a observação tempestiva e a intempestiva é feita pela
    data do protocolo em relação ao último dia do prazo. Se não houver
    protocolo, usa a observação tempestiva (ou a única preenchida).
    """

    def post(self, request):
        from datetime import datetime
        from django.template import Context, Template
        from projudi.cumprimento_service import CumprimentoService
        from projudi.evento_processo_service import (
            localizar_intimacao_do_processo,
        )
        from projudi.movimentacao_service import MovimentacaoService
        from processes.models import Process, RAGExample

        rag_id = (request.POST.get('rag_id') or '').strip()
        processo = (request.POST.get('processo') or '').strip()
        processo_url = (request.POST.get('processo_url') or '').strip()
        evento_despacho = (
            request.POST.get('evento_despacho') or '').strip()
        evento_peticao = (
            request.POST.get('evento_peticao') or '').strip()
        evento_intimacao = (
            request.POST.get('evento_intimacao') or '').strip()
        parte = (request.POST.get('parte') or '').strip()
        obs_temp = (
            request.POST.get('observacao_tempestiva') or '').strip()
        obs_intemp = (
            request.POST.get('observacao_intempestiva') or '').strip()
        data_protocolo_txt = (
            request.POST.get('data_protocolo') or '').strip()
        data_intimacao_txt = (
            request.POST.get('data_intimacao') or '').strip()

        voltar = HttpResponseRedirect(reverse('projudi:movimentacoes'))
        if not rag_id.isdigit() or not processo:
            messages.error(request, 'RAG ou processo não informado.')
            return voltar
        rag = RAGExample.objects.filter(
            pk=int(rag_id), active=True).first()
        if not rag:
            messages.error(request, 'RAG não encontrada ou inativa.')
            return voltar
        modo = (rag.modo_saida or 'certidao').strip()
        if modo not in ('observacao_11383', 'intimacao_581'):
            messages.error(
                request,
                'Esta RAG está configurada para gerar certidão, não '
                'observação.')
            return voltar

        obs_temp = obs_temp or (rag.observacao_tempestiva or '')
        obs_intemp = obs_intemp or (rag.observacao_intempestiva or '')
        if not (obs_temp or obs_intemp):
            messages.error(
                request,
                'A RAG não tem observação tempestiva/intempestiva.')
            return voltar

        def _data(txt):
            for fmt in ('%d/%m/%Y', '%Y-%m-%d'):
                try:
                    return datetime.strptime(txt, fmt).date()
                except (TypeError, ValueError):
                    continue
            return None

        data_protocolo = _data(data_protocolo_txt)
        data_intimacao = _data(data_intimacao_txt)
        evento_busca = evento_intimacao or evento_despacho
        recorrido = parte
        recorrente = ''
        if evento_busca and processo_url:
            try:
                intima = localizar_intimacao_do_processo(
                    request.user, processo_url, evento_busca, parte=parte)
                if intima:
                    data_intimacao = intima['data']
                    evento_intimacao = (
                        evento_intimacao or intima.get('evento') or '')
                    recorrido = (
                        intima.get('parte')
                        or intima.get('recorrido')
                        or recorrido
                    )
                    recorrente = intima.get('recorrente') or ''
            except Exception:
                pass

        dias = rag.prazo_dias or 15
        ultimo_dia = None
        data_decurso = None
        if data_intimacao:
            try:
                prazo = CumprimentoService(
                    request.user).contar_prazo_por_fluxo(
                        'eletronico', data_intimacao, dias,
                        modo='uteis',
                        tenant=getattr(request.user, 'tenant', None))
                ultimo_dia = prazo.ultimo_dia
                data_decurso = prazo.data_decurso
            except Exception:
                pass

        tempestivo = None
        if data_protocolo and ultimo_dia:
            tempestivo = data_protocolo <= ultimo_dia
        if tempestivo is True:
            texto = obs_temp
        elif tempestivo is False:
            texto = obs_intemp
        else:
            texto = obs_temp or obs_intemp

        def _fmt(valor):
            return valor.strftime('%d/%m/%Y') if valor else ''

        ctx = {
            'processo': processo,
            'parte': parte,
            'recorrido': recorrido,
            'recorrente': recorrente,
            'recurso': evento_peticao or rag.evento_peticao or '',
            'peticao': evento_peticao or rag.evento_peticao or '',
            'prazo_dias': dias,
            'evento_despacho': evento_despacho,
            'evento_intimacao': evento_intimacao,
            'evento_impugnacao': rag.evento_peticao or '',
            'data_protocolo': rag.data_protocolo or '',
            'seguranca_juizo': rag.seguranca_juizo or '',
            'seguranca_juizo_texto': texto_seguranca_juizo(
                rag.seguranca_juizo
            ),
            'data': datetime.now().strftime('%d/%m/%Y'),
            'servidor': (
                getattr(request.user, 'full_name', '')
                or getattr(request.user, 'first_name', '') or ''
            ),
            'servidor_cargo': 'Secretário em Substituição',
            'data_intimacao': _fmt(data_intimacao),
            'ultimo_dia': _fmt(ultimo_dia),
            'data_decurso': _fmt(data_decurso),
            'situacao_embargos': (
                'TEMPESTIVO' if tempestivo is True
                else 'INTEMPESTIVO' if tempestivo is False else ''
            ),
            'tempestividade': (
                'TEMPESTIVIDADE' if tempestivo is True
                else 'INTEMPESTIVIDADE' if tempestivo is False else ''
            ),
            'resultado_tempestividade': (
                'TEMPESTIVO' if tempestivo is True
                else 'INTEMPESTIVO' if tempestivo is False else ''
            ),
        }
        try:
            from .certidao_contexto import aliases_maiusculos
            aliases_maiusculos(ctx)
            texto = Template(texto).render(
                Context(ctx, autoescape=False))
        except Exception:
            pass

        proc = Process.objects.filter(number=processo).first()
        if proc is None:
            from base.utils import normalize_process_number
            proc = Process.objects.filter(
                number_normalized=normalize_process_number(
                    processo).zfill(20)).first()
        try:
            record = MovimentacaoService(request.user).importar(
                processo_numero=processo,
                act_verb=(
                    'certifique-se'
                    if modo == 'observacao_11383' else 'intimar'),
                observacao=texto,
                categoria=(
                    'registro' if modo == 'observacao_11383'
                    else 'intimacao'),
                origem='movimentacao',
                processo_cnj=(proc.number if proc else processo),
                parte_nome=parte,
                rag_example=rag,
                url_processo=processo_url,
                codigo_movimentacao=(
                    '11383' if modo == 'observacao_11383' else '581'),
                descricao_movimentacao=(
                    'Cumprimento de Ofício'
                    if modo == 'observacao_11383' else 'Intimação'),
            )
        except Exception as exc:
            messages.error(request, f'Erro ao criar observação: {exc}')
            return voltar

        if tempestivo is not None:
            messages.info(
                request,
                'Texto escolhido: '
                + ('TEMPESTIVO' if tempestivo else 'INTEMPESTIVO'))
        if modo == 'observacao_11383':
            messages.success(
                request,
                f'✅ Observação criada na fila (#{record.id}, 11383). '
                'Confira e execute na Fila de Movimentações.')
        else:
            messages.success(
                request,
                f'✅ Prévia de intimação criada na fila (#{record.id}, 581). '
                'Confira e use Intimar para confirmar.')
        return HttpResponseRedirect(reverse(
            'projudi:movimentacao_detail', args=[record.id]))
