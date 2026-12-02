"""Sugestão de certidão para uma movimentação, a partir da RAG.

A fila de movimentações baixa o documento do despacho, procura o exemplo RAG
mais próximo e devolve o tipo de certidão configurado no campo
``RAGExample.tipo_certidao``. Os localizadores configurados na RAG também
são devolvidos para serem aplicados junto com a juntada.
"""

from __future__ import annotations

from urllib.parse import urlencode, urljoin

from bs4 import BeautifulSoup

BASE = 'https://projudi.tjba.jus.br/projudi/'
SIMILARIDADE_MINIMA = 0.40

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
    import re
    import unicodedata

    texto = unicodedata.normalize('NFKD', str(texto or ''))
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', texto).strip().upper()


def limpar_texto_despacho(texto):
    """Extrai o corpo útil do despacho/decisão.

    Remove o cabeçalho do tribunal e o bloco de assinatura/eletrônica que
    costumam vir no PDF, mantendo apenas o texto que interessa para a RAG.
    """
    import re

    texto = (
        str(texto or '')
        .replace('\xa0', ' ')
        .replace('\r\n', '\n')
        .replace('\r', '\n')
    )
    if not texto.strip():
        return ''

    # Corta o cabeçalho a partir do título do ato.
    inicio = re.search(
        r'\b(DESPACHO|DECIS[ÃA]O|SENTEN[ÇC]A|ATO\s+ORDINAT[ÓO]RIO)\b',
        texto,
        re.I,
    )
    if inicio:
        # Mantém o título do ato (DESPACHO/DECISÃO/SENTENÇA), que ajuda a
        # identificar o tipo na RAG; remove apenas o cabeçalho do tribunal.
        texto = texto[inicio.start():]

    # Corta a assinatura e os dados de validação.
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

    # Remove restos de paginação/linhas vazias e normaliza os espaços.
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


def _chave_cache_sugestao(user, processo, documento_url, rag_id=None):
    return (
        f'projudi:rag_sug:{getattr(user, "pk", 0)}:'
        f'{processo}:{documento_url}:{rag_id or ""}'
    )


def sugestao_em_cache(user, processo, documento_url, rag_id=None):
    """Devolve a sugestão já analisada, sem consultar o Projudi."""
    if not documento_url:
        return None
    from django.core.cache import cache

    return cache.get(
        _chave_cache_sugestao(user, processo, documento_url, rag_id))


def _texto_documento(session, url):
    if not url:
        return ''
    if not url.startswith('http'):
        url = urljoin(BASE, url)
    # Alguns links da movimentação vêm com "downloadarquivo" minúsculo,
    # mas o Projudi só responde no caminho "DownloadArquivo".
    url = url.replace('downloadarquivo', 'DownloadArquivo')

    # O texto do PDF quase nunca muda. Guardar por 12h evita baixar o
    # mesmo documento de novo quando a sugestão expira ou outra RAG é
    # escolhida — mesmo espírito do cache do master na fila de petições.
    from django.core.cache import cache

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
                texto = '\n'.join(p.get_text() for p in pdf)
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
        return 'contrarrazoes_inominado'
    if 'RECURSO INOMINADO' in alvo:
        return 'inominado'
    if 'TRANSITO' in alvo and 'JULGADO' in alvo:
        return 'transito_julgado'
    if 'LIMINAR' in alvo and (
            'DECURSO' in alvo or 'CUMPRIMENTO' in alvo):
        return 'decurso_cumprimento_liminar'
    if 'ADJUDICACAO' in alvo and (
            'MANIFESTACAO' in alvo or 'DECURSO' in alvo):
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


def _templates_certidao(rag):
    """Modelos de certidão da RAG, usando o cache do prefetch quando houver."""
    if not rag:
        return []
    return [
        template for template in rag.suggested_templates.all()
        if template.template_type == 'certidao' and template.active
    ]


def sugerir_certidao(user, processo, documento_url, processo_url='',
                     rag_id=None):
    """Retorna o tipo de certidão e os localizadores sugeridos pela RAG."""
    from processes.models import RAGExample
    from processes.movimentacoes_service import buscar_cumprimentos_similares
    from processes.rag_movimentacao import (
        rag_e_bloqueio, rag_movimentacao_simples,
    )
    from projudi.peticoes_inominado import TIPOS_CERTIDAO
    from projudi.services import ProjudiService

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
        'similaridade_pct': 0,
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
        'mensagem': '',
        'url_form': '',
        'bloqueado': False,
    }

    if not documento_url:
        resultado['mensagem'] = 'Movimentação sem documento para analisar.'
        return resultado

    # Cache curto por documento: reanálises e recarregamentos não baixam o
    # mesmo PDF de novo nem sobrecarregam o Projudi.
    from django.core.cache import cache

    chave_cache = _chave_cache_sugestao(
        user, processo, documento_url, rag_id)
    em_cache = cache.get(chave_cache)
    if em_cache is not None:
        return em_cache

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
    texto = limpar_texto_despacho(texto)
    if len(texto.strip()) < 30:
        resultado['mensagem'] = 'Documento sem texto suficiente para a RAG.'
        return resultado

    similares = buscar_cumprimentos_similares(texto, top_k=10)
    tipo = ''
    rag = None
    origem = ''
    match = None
    candidatas = []
    alternativas = []
    todas = []
    ids_similares = [
        similar.get('id') for similar in similares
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
    for similar in similares:
        candidata = por_id.get(similar.get('id'))
        if not candidata:
            continue
        # RAG de certidão, RAG de movimentação simples ou RAG de bloqueio.
        if (not candidata.tipo_certidao
                and not rag_movimentacao_simples(
                    candidata, incluir_intimacao=True)
                and not rag_e_bloqueio(candidata)):
            continue
        todas.append((similar, candidata))
        minima = candidata.similaridade_minima or 40
        minima = max(SIMILARIDADE_MINIMA, minima / 100)
        if similar.get('jaccard', 0) >= minima:
            candidatas.append((similar, candidata))
    if candidatas:
        # A similaridade real vem primeiro. Só em caso de empate prioriza
        # a RAG com evento/modelo. A preferência pelo mesmo processo é o
        # último critério antes do desempate estável pelo id.
        candidatas.sort(
            key=lambda item: (
                item[0].get('jaccard', 0),
                -item[0].get('excesso', 0),
                item[0].get('similaridade', 0),
                bool(item[1].evento_despacho),
                bool(item[1].evento_intimacao),
                bool(_templates_certidao(item[1])),
                bool(
                    item[1].process
                    and item[1].process.number == processo),
                item[1].id,
            ),
            reverse=True,
        )
        match = candidatas[0][0]
        rag = candidatas[0][1]
        tipo = rag.tipo_certidao
        origem = 'rag'

    if rag_id:
        forcada = (
            RAGExample.objects.filter(pk=rag_id, active=True)
            .select_related('process')
            .prefetch_related('suggested_templates')
            .first()
        )
        if forcada and (
                forcada.tipo_certidao
                or rag_movimentacao_simples(
                    forcada, incluir_intimacao=True)
                or rag_e_bloqueio(forcada)):
            rag = forcada
            tipo = forcada.tipo_certidao
            origem = 'rag'
            match = next(
                (sim for sim, cand in todas
                 if cand.id == forcada.id), {'jaccard': 0})

    # Sempre devolve as 3 melhores pontuadas para o usuário escolher,
    # mesmo que alguma fique abaixo do corte automático de 40%.
    todas.sort(
        key=lambda item: (
            item[0].get('jaccard', 0),
            -item[0].get('excesso', 0),
            item[0].get('similaridade', 0),
            item[1].id,
        ),
        reverse=True,
    )
    alternativas = []
    for similar, candidata in todas[:3]:
        if rag_e_bloqueio(candidata):
            label_alt = '🚫 Não executar'
        elif rag_movimentacao_simples(candidata, incluir_intimacao=True):
            label_alt = 'Movimentação simples'
        else:
            label_alt = next(
                (t['label'] for t in TIPOS_CERTIDAO
                 if t['valor'] == candidata.tipo_certidao),
                candidata.tipo_certidao)
        alternativas.append({
            'id': candidata.id,
            'nome': f'RAG #{candidata.id} — {label_alt}',
            'tipo_certidao': candidata.tipo_certidao,
            'template_nome': (
                _templates_certidao(candidata)[0].name
                if _templates_certidao(candidata) else ''
            ),
            'similaridade_pct': round(
                similar.get('jaccard', 0) * 100),
        })

    if rag_e_bloqueio(rag):
        resultado.update({
            'tipo_certidao': '',
            'tipo_label': 'Não executar',
            'rag_encontrada': True,
            'origem_sugestao': 'bloqueio',
            'rag_id': rag.id,
            'rag_ato': (rag.despacho_ato or '')[:160],
            'alternativas': alternativas,
            'similaridade': (
                round(match['jaccard'], 3) if match else 0),
            'similaridade_pct': (
                round(match['jaccard'] * 100) if match else 0),
            'acoes_fluxo': [],
            'template_id': None,
            'template_nome': '',
            'movimentacao_simples': False,
            'passos_movimentacao': 0,
            'sequencia_cumprimento': [],
            'modo_saida': 'bloqueio',
            'bloqueado': True,
            'mensagem': (
                f'RAG #{rag.id} marcada como NÃO EXECUTAR. '
                'O sistema não deve executar movimentação para este caso.'),
        })
        cache.set(chave_cache, resultado, 300)
        return resultado

    rag_mov = bool(rag and rag_movimentacao_simples(rag, incluir_intimacao=True))
    if not tipo and not rag_mov:
        tipo = _tipo_por_texto(texto)
        if tipo:
            origem = 'texto'

    if not tipo and not rag_mov:
        resultado['alternativas'] = alternativas
        if alternativas:
            melhor = alternativas[0]
            resultado['similaridade_pct'] = melhor['similaridade_pct']
            resultado['similaridade'] = round(
                melhor['similaridade_pct'] / 100, 3)
            resultado['mensagem'] = (
                'Nenhuma RAG acima do corte. Mais próxima: '
                f'RAG #{melhor["id"]} ({melhor["similaridade_pct"]}%).')
        else:
            resultado['mensagem'] = 'Nenhuma RAG com certidão configurada.'
        cache.set(chave_cache, resultado, 300)
        return resultado

    label = (
        'Movimentação simples'
        if rag_mov else
        next(
            (t['label'] for t in TIPOS_CERTIDAO if t['valor'] == tipo),
            tipo,
        )
    )
    tipo_localizador, localizador = (
        _localizadores_da_rag(rag) if rag else ('', ''))
    template = None
    if rag and not rag_mov:
        templates = _templates_certidao(rag)
        template = templates[0] if templates else None

    resultado.update({
        'tipo_certidao': tipo,
        'tipo_label': label,
        'rag_encontrada': origem == 'rag',
        'origem_sugestao': origem,
        'rag_id': rag.id if rag else None,
        'rag_ato': (rag.despacho_ato[:160] if rag else ''),
        'alternativas': alternativas,
        'similaridade': round(match['jaccard'], 3) if match else 0,
        'similaridade_pct': (
            round(match['jaccard'] * 100) if match else 0),
        'tipo_localizador': tipo_localizador,
        'localizador': localizador,
        'evento_despacho': (
            getattr(rag, 'evento_despacho', '') if rag else ''),
        'evento_peticao': (
            getattr(rag, 'evento_peticao', '') if rag else ''),
        'evento_intimacao': (
            getattr(rag, 'evento_intimacao', '') if rag else ''),
        'tipo_conclusao': (
            getattr(rag, 'tipo_conclusao', '') or '18') if rag else '18',
        'tipo_conclusao_label': CONCLUSAO_LABELS.get(
            (getattr(rag, 'tipo_conclusao', '') or '18') if rag else '18',
            'Embargos de Execução'),
        'juiz_conclusao': (
            getattr(rag, 'juiz_conclusao', '') or '41201') if rag else '41201',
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
        'template_id': template.id if template else None,
        'template_nome': (
            'Movimentação simples'
            if rag_mov else (template.name if template else '')),
        'movimentacao_simples': rag_mov,
        'passos_movimentacao': (
            len(rag.sequencia_cumprimento or []) if rag_mov else 0),
        'sequencia_cumprimento': (
            list(rag.sequencia_cumprimento or []) if rag_mov else []),
        'modo_saida': (
            'movimentacao_simples' if rag_mov else
            (getattr(rag, 'modo_saida', '') or 'certidao'
             if rag else 'certidao')),
    })

    if rag_mov:
        resultado['mensagem'] = (
            f'RAG de movimentação simples #{rag.id} encontrada '
            f'({len(rag.sequencia_cumprimento or [])} passo(s)).')
        cache.set(chave_cache, resultado, 300)
        return resultado

    if tipo == 'impugnacao_embargos_execucao':
        from django.urls import reverse
        params = {
            'processo': processo,
            'url': processo_url or '',
            'tipo_localizador': tipo_localizador,
            'localizador': localizador,
            'tipo_conclusao': resultado['tipo_conclusao'],
            'juiz_conclusao': resultado['juiz_conclusao'],
        }
        resultado['url_form'] = (
            reverse('projudi:certidao_impugnacao_embargos')
            + '?' + urlencode(params))
    elif tipo == 'transito_julgado':
        from django.urls import reverse
        resultado['url_form'] = (
            reverse('projudi:transito_julgado')
            + '?' + urlencode({'processo': processo}))
    cache.set(chave_cache, resultado, 300)
    return resultado

