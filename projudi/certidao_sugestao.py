"""Sugestão de certidão para uma movimentação, a partir da RAG.

A fila de movimentações baixa o documento do despacho, procura a RAG
mais próxima e devolve o tipo de certidão configurado no campo
``RAGExample.tipo_certidao``. Os localizadores configurados na RAG também
são devolvidos para serem aplicados junto com a juntada.
"""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlencode, urljoin

from bs4 import BeautifulSoup
from django.core.cache import cache
from django.urls import reverse

BASE = 'https://projudi.tjba.jus.br/projudi/'

TIPOS_CERTIDAO = [
    {
        'valor': 'inominado',
        'label': 'Recurso Inominado',
        'dias': 10,
        'grupo': 'Recurso',
    },
    {
        'valor': 'contrarrazoes_inominado',
        'label': 'Contrarrazões ao Recurso Inominado',
        'dias': 10,
        'grupo': 'Recurso',
    },
    {
        'valor': 'tempestividade_contrarrazoes',
        'label': 'Tempestividade das Contrarrazões',
        'dias': 10,
        'grupo': 'Recurso',
    },
    {
        'valor': 'decurso_contrarrazoes',
        'label': 'Decurso do Prazo para as Contrarrazões',
        'dias': 10,
        'grupo': 'Recurso',
    },
    {
        'valor': 'cumprimento_sentenca',
        'label': 'Impugnação/Cumprimento de Sentença',
        'dias': 15,
        'grupo': 'Execução',
    },
    {
        'valor': 'pagamento_impugnacao_penhora',
        'label': 'Impugnação/Decurso da Penhora',
        'dias': 15,
        'grupo': 'Execução',
    },
    {
        'valor': 'decurso_pagamento',
        'label': 'Decurso de Pagamento Voluntário',
        'dias': 15,
        'grupo': 'Pagamento / Decurso',
    },
    {
        'valor': 'decurso_manifestacao_adjudicacao',
        'label': 'Decurso de Manifestação sobre Adjudicação',
        'dias': 5,
        'grupo': 'Adjudicação',
    },
    {
        'valor': 'decurso_cumprimento_liminar',
        'label': 'Decurso de Prazo para Cumprimento de Decisão Liminar',
        'dias': 5,
        'grupo': 'Liminar',
    },
    {
        'valor': 'impugnacao_embargos_execucao',
        'label': 'Impugnação/Embargos à Execução',
        'dias': 15,
        'grupo': 'Execução',
    },
    {
        'valor': 'transito_julgado',
        'label': 'Trânsito em Julgado (geral ou por parte)',
        'dias': 0,
        'grupo': 'Trânsito',
    },
]

CONCLUSAO_LABELS = {
    '1': 'Despacho',
    '2': 'Decisão',
    '3': 'Sentença',
    '5': 'Decisão Urgente',
    '17': 'Embargos de Declaração',
    '18': 'Embargos de Execução',
    '19': 'Sentença Extintiva',
    '22': 'Exceção de Pré-executividade',
}


def _normalizar(texto):
    texto = unicodedata.normalize('NFKD', str(texto or ''))
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', texto).strip().upper()


def limpar_texto_despacho(texto):
    """Extrai o corpo útil do despacho/decisão.

    Remove o cabeçalho do tribunal e o bloco de assinatura/eletrônica que
    costumam vir no PDF, mantendo apenas o texto que interessa para a RAG.
    """
    texto = (
        str(texto or '')
        .replace('\xa0', ' ')
        .replace('\r\n', '\n')
        .replace('\r', '\n')
    )
    if not texto.strip():
        return ''

    inicio = re.search(
        r'\b(DESPACHO|DECIS[ÃA]O|SENTEN[ÇC]A|ATO\s+ORDINAT[ÓO]RIO)\b',
        texto,
        re.I,
    )
    if inicio:
        texto = texto[inicio.start():]

    assinatura = re.search(
        r'(?i)(?:Paulo\s+Afonso(?:-BA)?,\s*'
        r'(?:data\s+da\s+assinatura|\d{1,2}\s+de\s+[a-zç]+\s+de\s+\d{4})'
        r'|Documento\s+Assinado\s+Eletronicamente'
        r'|Assinado\s+eletronicamente\s+por'
        r'|C[óo]digo\s+de\s+valida[çc][ãa]o'
        r'|Este\s+documento\s+foi\s+assinado)',
        texto,
    )
    if assinatura:
        texto = texto[:assinatura.start()]

    linhas = []
    for linha in texto.splitlines():
        linha = re.sub(r'\s+', ' ', linha).strip()
        if not linha or linha.isdigit():
            continue
        if re.match(r'^(P[ÁA]GINA|PAG\.?)\s*\d+', linha, re.I):
            continue
        linhas.append(linha)
    texto = re.sub(r'\s+', ' ', ' '.join(linhas)).strip()
    texto = re.sub(r'\s+([,.;:!?])', r'\1', texto)
    return texto


def _texto_documento(session, url):
    if not url:
        return ''
    if not url.startswith('http'):
        url = urljoin(BASE, url)
    url = url.replace('downloadarquivo', 'DownloadArquivo')

    chave_texto = f'projudi:doc_texto:{url}'
    em_cache = cache.get(chave_texto)
    if em_cache:
        return em_cache

    resposta = session.get(url, timeout=30)
    if resposta.status_code != 200:
        return ''
    content_type = (resposta.headers.get('content-type') or '').lower()
    conteudo = resposta.content or b''
    if 'pdf' in content_type or conteudo.lstrip().startswith(b'%PDF'):
        try:
            import fitz
            pdf = fitz.open(stream=conteudo, filetype='pdf')
            try:
                limite = min(20, pdf.page_count)
                texto = '\n'.join(
                    pdf[i].get_text() for i in range(limite)
                )
            finally:
                pdf.close()
        except Exception:
            return ''
    else:
        texto = BeautifulSoup(
            resposta.text, 'html.parser').get_text(' ', strip=True)
    if texto and (
            'access denied' in texto.lower()
            or 'signature id' in texto.lower()):
        return ''
    if texto:
        cache.set(chave_texto, texto, 43200)
    return texto


def _tipo_por_texto(texto):
    alvo = _normalizar(texto)
    if 'CONTRARRAZOES' in alvo:
        if 'DECURSO' in alvo:
            return 'decurso_contrarrazoes'
        if 'TEMPESTIVIDADE' in alvo:
            return 'tempestividade_contrarrazoes'
        return 'contrarrazoes_inominado'
    if 'RECURSO INOMINADO' in alvo:
        return 'inominado'
    if 'TRANSITO' in alvo and 'JULGADO' in alvo:
        return 'transito_julgado'
    if 'LIMINAR' in alvo and (
            'DECURSO' in alvo or 'CUMPRIMENTO' in alvo):
        return 'decurso_cumprimento_liminar'
    if 'ADJUDICACAO' in alvo and (
            'DECURSO' in alvo or 'MANIFESTACAO' in alvo):
        return 'decurso_manifestacao_adjudicacao'
    if 'EMBARGOS' in alvo and 'EXECUCAO' in alvo:
        return 'impugnacao_embargos_execucao'
    if 'IMPUGNACAO' in alvo and 'EXECUCAO' in alvo:
        return 'impugnacao_embargos_execucao'
    if 'DECURSO' in alvo and ('PAGAMENTO' in alvo or 'PAGAR' in alvo):
        return 'decurso_pagamento'
    if 'IMPUGNACAO' in alvo and (
            'PENHORA' in alvo or 'DECURSO' in alvo):
        return 'pagamento_impugnacao_penhora'
    if ('IMPUGNACAO' in alvo or 'CUMPRIMENTO' in alvo
            or 'EXECUCAO' in alvo):
        return 'cumprimento_sentenca'
    return ''


def _localizadores_da_rag(rag):
    tipo = getattr(rag, 'tipo_localizador', '') or ''
    local = getattr(rag, 'localizador', '') or ''
    if tipo or local:
        return tipo, local
    for passo in rag.sequencia_cumprimento or []:
        if not isinstance(passo, dict):
            continue
        tipo = str(passo.get('tipo_localizador') or '').strip()
        local = str(passo.get('localizador') or '').strip()
        if tipo or local:
            return tipo, local
    return '', ''


def _label_tipo(valor):
    return next(
        (t['label'] for t in TIPOS_CERTIDAO if t['valor'] == valor),
        valor,
    )


LIMIAR_RAG = 0.40
SIMILARIDADE_MINIMA = 0.40


def _chave_cache_sugestao(user, processo, documento_url, rag_id=None):
    return (
        f'certidao_sugestao_v3:{getattr(user, "pk", 0)}:'
        f'{processo}:{documento_url}:{rag_id or ""}'
    )


def sugestao_em_cache(user, processo, documento_url, rag_id=None):
    """Sugestão já analisada, sem consultar o Projudi."""
    if not documento_url:
        return None
    return cache.get(
        _chave_cache_sugestao(user, processo, documento_url, rag_id))


def sugerir_certidao(user, processo, documento_url, processo_url='', rag_id=None):
    """Retorna o tipo de certidão e os parâmetros sugeridos pela RAG."""
    from processes.models import RAGExample
    from processes.movimentacoes_service import buscar_cumprimentos_similares
    from processes.rag_movimentacao import (
        rag_e_bloqueio, rag_movimentacao_simples,
    )
    from projudi.services import ProjudiService

    chave_cache = _chave_cache_sugestao(
        user, processo, documento_url, rag_id) if documento_url else ''
    if chave_cache:
        em_cache = cache.get(chave_cache)
        if em_cache is not None:
            return em_cache

    resultado = {
        'processo': processo,
        'tipo_certidao': '',
        'tipo_label': '',
        'rag_encontrada': False,
        'origem_sugestao': '',
        'rag_id': None,
        'rag_ato': '',
        'alternativas': [],
        'similaridade': 0,
        'tipo_localizador': '',
        'localizador': '',
        'evento_despacho': '',
        'evento_peticao': '',
        'evento_intimacao': '',
        'tipo_conclusao': '18',
        'tipo_conclusao_label': CONCLUSAO_LABELS['18'],
        'juiz_conclusao': '41201',
        'acoes_fluxo': [],
        'prazo_dias': None,
        'modo_saida': 'certidao',
        'seguranca_juizo': '',
        'intimacoes': [],
        'observacao_tempestiva': '',
        'observacao_intempestiva': '',
        'template_id': None,
        'template_nome': '',
        'movimentacao_simples': False,
        'passos_movimentacao': 0,
        'sequencia_cumprimento': [],
        'mensagem': '',
        'url_form': '',
        'tem_template': False,
        'similaridade_pct': 0,
        'melhor_similaridade_pct': 0,
        'limiar_rag_pct': int(LIMIAR_RAG * 100),
        'rag_mais_proxima_id': None,
        'rag_mais_proxima_ato': '',
        'bloqueado': False,
    }

    if not documento_url:
        resultado['mensagem'] = 'Movimentação sem documento para analisar.'
        return resultado

    sessao = ProjudiService(user)._get_session_from_cookies()
    if not sessao:
        resultado['mensagem'] = 'Sessão do Projudi não disponível.'
        return resultado
    session, _ = sessao

    try:
        texto = _texto_documento(session, documento_url)
    except Exception as exc:
        resultado['mensagem'] = f'Erro ao baixar o documento: {exc}'
        return resultado
    if len(texto.strip()) < 30:
        resultado['mensagem'] = 'Documento sem texto suficiente para a RAG.'
        return resultado

    similares_todos = buscar_cumprimentos_similares(texto, top_k=10)
    melhor = similares_todos[0] if similares_todos else None
    if melhor:
        resultado.update({
            'melhor_similaridade_pct': round(
                float(melhor.get('jaccard') or 0) * 100
            ),
            'rag_mais_proxima_id': melhor.get('id'),
            'rag_mais_proxima_ato': (
                (melhor.get('despacho_ato') or '')[:160]
            ),
        })

    # Considera tanto RAG de certidão quanto RAG de movimentação simples.
    # A fila do win mostra as alternativas encontradas e deixa o usuário
    # escolher uma RAG específica quando o corte automático não ajuda.
    candidatas_todas = []
    ids_similares = [
        similar.get('id') for similar in similares_todos
        if similar.get('id')
    ]
    por_id = {
        candidata.id: candidata
        for candidata in (
            RAGExample.objects.filter(id__in=ids_similares)
            .select_related('process')
            .prefetch_related('suggested_templates')
        )
    }
    for similar in similares_todos:
        candidata = por_id.get(similar.get('id'))
        if not candidata:
            continue
        if not (
            candidata.tipo_certidao
            or rag_movimentacao_simples(
                candidata, incluir_intimacao=True)
            or rag_e_bloqueio(candidata)
        ):
            continue
        candidatas_todas.append((similar, candidata))

    def _label_candidata(candidata):
        if rag_e_bloqueio(candidata):
            return '🚫 Não executar'
        if rag_movimentacao_simples(
                candidata, incluir_intimacao=True):
            return 'Movimentação simples'
        return _label_tipo(candidata.tipo_certidao)

    alternativas = []
    for similar, candidata in candidatas_todas[:3]:
        templates = [
            t for t in candidata.suggested_templates.all()
            if t.template_type == 'certidao' and t.active
        ]
        alternativas.append({
            'id': candidata.id,
            'nome': (
                f'RAG #{candidata.id} — '
                f'{_label_candidata(candidata)}'
            ),
            'tipo_certidao': candidata.tipo_certidao,
            'template_nome': templates[0].name if templates else '',
            'similaridade_pct': round(
                float(similar.get('jaccard') or 0) * 100),
        })
    resultado['alternativas'] = alternativas

    # A similaridade mínima pode ser configurada por RAG. O piso global
    # evita que uma RAG com 1% seja pré-selecionada.
    similares = []
    for similar, candidata in candidatas_todas:
        minima = candidata.similaridade_minima or 40
        minima = max(SIMILARIDADE_MINIMA, minima / 100)
        if float(similar.get('jaccard') or 0) >= minima:
            similares.append((similar, candidata))
    similares.sort(
        key=lambda item: (
            float(item[0].get('jaccard') or 0),
            -int(item[0].get('excesso') or 0),
            bool(item[1].tipo_certidao),
            bool(item[1].evento_despacho),
            bool(item[1].evento_intimacao),
            item[1].id,
        ),
        reverse=True,
    )
    similar_escolhida = similares[0][0] if similares else None
    if similar_escolhida:
        resultado['similaridade_pct'] = round(
            float(similar_escolhida.get('jaccard') or 0) * 100
        )
        resultado['similaridade'] = round(
            float(similar_escolhida.get('jaccard') or 0), 3)

    tipo = ''
    rag = None
    origem = ''
    if similares:
        rag = similares[0][1]
        tipo = rag.tipo_certidao or ''
        origem = 'rag'

    # Uma RAG escolhida manualmente (pelo botão de alternativas) vence o
    # corte automático, desde que seja de certidão ou movimentação simples.
    if rag_id:
        forcada = RAGExample.objects.filter(
            pk=rag_id, active=True).first()
        if forcada and (
            forcada.tipo_certidao
            or rag_movimentacao_simples(
                forcada, incluir_intimacao=True)
            or rag_e_bloqueio(forcada)
        ):
            rag = forcada
            tipo = forcada.tipo_certidao or ''
            origem = 'rag'
            resultado['similaridade_pct'] = next(
                (
                    alt['similaridade_pct']
                    for alt in alternativas
                    if alt['id'] == forcada.id
                ),
                0,
            )

    if rag_e_bloqueio(rag):
        resultado.update({
            'tipo_certidao': '',
            'tipo_label': 'Não executar',
            'rag_encontrada': True,
            'origem_sugestao': 'bloqueio',
            'rag_id': rag.id if rag else None,
            'rag_ato': (rag.despacho_ato[:160] if rag else ''),
            'alternativas': alternativas,
            'similaridade': (
                round(float(similar_escolhida.get('jaccard') or 0), 3)
                if similar_escolhida else 0
            ),
            'similaridade_pct': (
                round(float(similar_escolhida.get('jaccard') or 0) * 100)
                if similar_escolhida else 0
            ),
            'template_id': None,
            'template_nome': '',
            'movimentacao_simples': False,
            'passos_movimentacao': 0,
            'sequencia_cumprimento': [],
            'modo_saida': 'bloqueio',
            'bloqueado': True,
            'mensagem': (
                f'RAG #{rag.id} marcada como NÃO EXECUTAR. '
                'O sistema não deve executar movimentação para este caso.'
            ),
        })
        if chave_cache:
            cache.set(chave_cache, resultado, 300)
        return resultado

    if not tipo and not (
            rag and rag_movimentacao_simples(
                rag, incluir_intimacao=True)):
        tipo_texto = _tipo_por_texto(texto)
        if tipo_texto:
            tipo = tipo_texto
            origem = 'texto_rag' if rag else 'texto'

    rag_mov = bool(
        rag and rag_movimentacao_simples(
            rag, incluir_intimacao=True)
    )

    if not tipo and not rag_mov:
        if alternativas:
            melhor_alt = alternativas[0]
            resultado['mensagem'] = (
                'Nenhuma RAG acima do corte de '
                f'{resultado["limiar_rag_pct"]}%. Mais próxima: '
                f'RAG #{melhor_alt["id"]} '
                f'({melhor_alt["similaridade_pct"]}%).'
            )
        elif melhor:
            resultado['mensagem'] = (
                f'RAG mais próxima com '
                f'{resultado["melhor_similaridade_pct"]}% '
                f'de semelhança (abaixo do limiar de '
                f'{resultado["limiar_rag_pct"]}%).'
            )
        else:
            resultado['mensagem'] = 'Nenhuma RAG com certidão configurada.'
        if chave_cache:
            cache.set(chave_cache, resultado, 300)
        return resultado

    label = 'Movimentação simples' if rag_mov else _label_tipo(tipo)
    tipo_localizador, localizador = (
        _localizadores_da_rag(rag) if rag else ('', ''))
    template_certidao = None
    if rag and not rag_mov:
        template_certidao = (
            rag.suggested_templates
            .filter(template_type='certidao', active=True)
            .first()
        )

    resultado.update({
        'tipo_certidao': tipo,
        'tipo_label': label,
        'rag_encontrada': bool(rag),
        'origem_sugestao': origem,
        'rag_id': rag.id if rag else None,
        'rag_ato': (rag.despacho_ato[:160] if rag else ''),
        'tipo_localizador': tipo_localizador,
        'localizador': localizador,
        'tipo_conclusao': (
            getattr(rag, 'tipo_conclusao', '') or '18') if rag else '18',
        'tipo_conclusao_label': CONCLUSAO_LABELS.get(
            (getattr(rag, 'tipo_conclusao', '') or '18') if rag else '18',
            'Embargos de Execução'),
        'juiz_conclusao': (
            getattr(rag, 'juiz_conclusao', '') or '41201') if rag else '41201',
        'tem_template': bool(template_certidao),
        'template_id': template_certidao.id if template_certidao else None,
        'template_nome': template_certidao.name if template_certidao else '',
        'movimentacao_simples': rag_mov,
        'passos_movimentacao': (
            len(rag.sequencia_cumprimento or []) if rag_mov else 0),
        'sequencia_cumprimento': (
            list(rag.sequencia_cumprimento or []) if rag_mov else []),
        'evento_despacho': (
            getattr(rag, 'evento_despacho', '') if rag else ''),
        'evento_peticao': (
            getattr(rag, 'evento_peticao', '') if rag else ''),
        'evento_intimacao': (
            getattr(rag, 'evento_intimacao', '') if rag else ''),
        'acoes_fluxo': (
            list(getattr(rag, 'acoes_fluxo', []) or [])
            if rag else []),
        'prazo_dias': (
            getattr(rag, 'prazo_dias', None) if rag else None),
        'seguranca_juizo': (
            getattr(rag, 'seguranca_juizo', '') if rag else ''),
        'intimacoes': (
            list(getattr(rag, 'intimacoes', []) or [])
            if rag else []),
        'observacao_tempestiva': (
            getattr(rag, 'observacao_tempestiva', '') if rag else ''),
        'observacao_intempestiva': (
            getattr(rag, 'observacao_intempestiva', '') if rag else ''),
        'modo_saida': (
            'movimentacao_simples' if rag_mov
            else (getattr(rag, 'modo_saida', '') or 'certidao')
            if rag else 'certidao'),
    })

    if rag_mov:
        resultado['mensagem'] = (
            f'RAG de movimentação simples #{rag.id} encontrada '
            f'({len(rag.sequencia_cumprimento or [])} passo(s)).'
        )

    if tipo == 'decurso_pagamento':
        params = {'processo': processo}
        if processo_url:
            params['url'] = processo_url
        resultado['url_form'] = (
            reverse('projudi:certidao_decurso_pagamento')
            + '?' + urlencode(params)
        )
    elif tipo == 'transito_julgado':
        resultado['url_form'] = (
            reverse('projudi:transito_julgado')
            + '?' + urlencode({'processo': processo})
        )
    elif rag and template_certidao:
        params = {'processo': processo, 'rag_id': rag.id}
        resultado['url_form'] = (
            reverse('projudi:certidao_dashboard')
            + '?' + urlencode(params)
            + '#certidoes-rag'
        )

    if chave_cache:
        cache.set(chave_cache, resultado, 300)
    return resultado
