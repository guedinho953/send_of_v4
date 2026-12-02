"""Planejamento e execução de juntada/intimação de certidões.

O plano mostra certidão, processo, polo, prazo e observações. A juntada e a
intimação são executadas pelo MovimentacaoService depois da confirmação do
usuário. Para a impugnação/embargos à execução, a intimação do embargado só
é oferecida quando os embargos são TEMPESTIVOS.
"""

from __future__ import annotations

import re
from pathlib import Path

from bs4 import BeautifulSoup
from django.conf import settings


def _template_nome(registro) -> str:
    if registro.tipo_prazo == 'renuncia_prazo':
        return 'Certidão de Renúncia ao Prazo Recursal'
    if registro.tipo_prazo == 'transito_julgado':
        return 'Certidão de Trânsito em Julgado'
    if registro.tipo_prazo == 'inominado':
        return 'Certidão de Recurso Inominado (COJE)'
    if registro.tipo_prazo == 'decurso_pagamento':
        return 'Certidão de Decurso de Prazo para Pagamento Voluntário'
    if registro.tipo_prazo == 'certidao_credito':
        return 'Certidão de Crédito — Execução Arquivada'
    return 'Certidão de Prazo — Modelo Base'


def _html_certidao(registro) -> str:
    caminho = Path(registro.certidao_path or '')
    if not caminho.is_file():
        return ''
    try:
        resolvido = caminho.resolve()
    except OSError:
        return ''
    pasta_var = (Path(settings.BASE_DIR) / 'var').resolve()
    if pasta_var not in resolvido.parents:
        return ''
    from .arquivo_texto import ler_certidao
    html = ler_certidao(resolvido)
    soup = BeautifulSoup(html, 'html.parser')
    folha = soup.find('div', class_='folha')
    if folha:
        return folha.decode_contents().strip()
    return (soup.body.decode_contents() if soup.body else html).strip()


def _processo_url(registro, url_informada='', user=None) -> str:
    from processes.models import Process
    from projudi.models import OficioRecord

    proc = Process.objects.filter(number=registro.processo).first()
    # Só aceita URL que tenha o número interno. URL sem
    # numeroProcesso=... não serve para juntar/intimar.
    candidatas = (
        getattr(registro, 'processo_url', ''),
        proc.projudi_url if proc else '',
        url_informada,
    )
    for candidata in candidatas:
        if candidata and _proc_projudi(candidata):
            return candidata

    oficio = (
        OficioRecord.objects
        .filter(numero_processo_cnj=registro.processo)
        .exclude(processo='')
        .first()
    )
    if oficio:
        url_oficio = (
            'https://projudi.tjba.jus.br/projudi/listagens/'
            f'DadosProcesso?numeroProcesso={oficio.processo}'
        )
        if _proc_projudi(url_oficio):
            return url_oficio

    # Sem URL cadastrada: localiza o processo pelo CNJ na busca interna
    # do Projudi (mesmo caminho usado pelo master). Isso evita exigir que
    # o usuário cole a URL DadosProcesso manualmente.
    if user is not None:
        try:
            from projudi.processo_lookup import localizar_processo

            achado = localizar_processo(user, registro.processo)
            if achado and achado.get('url'):
                url = achado['url']
                if proc and not proc.projudi_url:
                    proc.projudi_url = url
                    proc.save(update_fields=['projudi_url'])
                if (not getattr(registro, 'processo_url', '')
                        and hasattr(registro, 'save')):
                    registro.processo_url = url
                    registro.save(update_fields=['processo_url'])
                return url
        except Exception:
            pass
    return ''


def _proc_projudi(url) -> str:
    match = re.search(r'numeroProcesso=(\d+)', url or '')
    return match.group(1) if match else ''


def _recorrentes_do_registro(registro) -> list[dict]:
    """Recupera o preparo individual por recorrente gravado no prazo_info."""
    info = registro.prazo_info or {}
    itens = (
        info.get('preparo_por_recorrente')
        or info.get('recorrentes')
        or []
    )
    from .certidao_resultado import _normalizar_recorrentes

    return _normalizar_recorrentes(itens)


def _situacao(registro) -> str:
    if registro.tipo_prazo == 'impugnacao_embargos_execucao':
        if registro.tempestivo is True:
            return 'embargos_tempestivos'
        if registro.tempestivo is False:
            return 'embargos_intempestivos'
        return 'outro'
    if registro.tipo_prazo != 'inominado':
        return 'outro'
    if registro.tempestivo is False:
        return 'intempestivo'
    itens = _recorrentes_do_registro(registro)
    if itens:
        from .certidao_resultado import PREPARO_IRREGULAR

        if any(item['preparo'] in PREPARO_IRREGULAR for item in itens):
            return 'preparo_irregular'
        if all(item['preparo'] == 'gratuidade' for item in itens):
            return 'gratuidade'
        if all(item['preparo'] in ('completo', 'gratuidade')
               for item in itens):
            return 'preparo'
    if registro.preparo_status == 'gratuidade':
        return 'gratuidade'
    if registro.preparo_status in ('incompleto', 'nao_pago'):
        return 'preparo_irregular'
    if registro.preparo_status == 'completo':
        return 'preparo'
    return 'indefinida'


def _polo_recorrente(registro, user=None) -> str:
    from processes.models import Party, Process

    match = re.search(
        r'Recorrente:\s*(.+)', registro.parte or '', re.I)
    if not match:
        return ''
    nome = match.group(1).strip()
    if not nome:
        return ''
    proc = Process.objects.filter(number=registro.processo).first()
    if proc:
        parte = (
            Party.objects
            .filter(process=proc, name__icontains=nome[:40])
            .first()
        )
        if parte and parte.is_author_side:
            return 'autores'
        if parte and parte.is_defendant_side:
            return 'res'

    # Fallback: a parte ainda não está sincronizada no banco local.
    # Consulta as partes na página DadosProcesso do Projudi.
    if user is None:
        return ''
    try:
        from projudiProcessNavigator import ProcessoParser
        from projudi.partes_inominado import (
            limpar_nome_parte, _normalizar_parte,
        )
        from projudi.services import ProjudiService

        url = _processo_url(registro, '', user)
        if not url:
            return ''
        sessao = ProjudiService(user)._get_session_from_cookies()
        if not sessao:
            return ''
        resposta = sessao[0].get(url, timeout=20)
        if resposta.status_code != 200:
            return ''
        parser = ProcessoParser(resposta.text)
        alvo = _normalizar_parte(nome)
        for parte in parser.extrair_partes(parser.soup):
            nome_parte = limpar_nome_parte(parte.get('nome'))
            atual = _normalizar_parte(nome_parte)
            if not atual or not alvo:
                continue
            if alvo not in atual and atual not in alvo:
                continue
            papel = (
                parte.get('papel') or parte.get('tipo') or '').upper()
            if ('PROMOVENTE' in papel or 'AUTOR' in papel
                    or 'EXEQUENTE' in papel):
                return 'autores'
            if ('PROMOVIDO' in papel or 'REU' in papel
                    or 'EXECUTADO' in papel):
                return 'res'
    except Exception:
        pass
    return ''


def _nome_parte_por_polo(registro, polo):
    """Nome da parte que será intimada, quando cadastrada no processo."""
    from processes.models import Party, Process

    proc = Process.objects.filter(number=registro.processo).first()
    if not proc:
        return ''
    if polo == 'autores':
        papeis = ('autor', 'exequente')
    elif polo == 'res':
        papeis = ('reu', 'executado')
    else:
        return ''
    parte = Party.objects.filter(process=proc, role__in=papeis).first()
    return parte.name if parte else ''


def _polo_intimacao(
        registro, situacao, polo_informado='', user=None) -> str:
    if polo_informado in ('autores', 'res'):
        return polo_informado
    if registro.tipo_prazo == 'certidao_credito':
        # A certidão de crédito é para ciência do exequente/promovente.
        return 'autores'
    if registro.tipo_prazo == 'impugnacao_embargos_execucao':
        # O embargado é o exequente/credor (polo ativo).
        return 'autores'
    recorrente = _polo_recorrente(registro, user)
    if situacao == 'intempestivo':
        # Intempestividade não gera intimação automática.
        return ''
    if situacao == 'preparo_irregular':
        # Quem precisa realizar/complementar o preparo é o recorrente.
        itens = _recorrentes_do_registro(registro)
        from .certidao_resultado import PREPARO_IRREGULAR

        polos = {
            item['polo'] for item in itens
            if item['preparo'] in PREPARO_IRREGULAR and item['polo']
        }
        if len(polos) == 1:
            return next(iter(polos))
        return recorrente or 'autores'
    if situacao in ('preparo', 'gratuidade'):
        # Contrarrazões: intima o polo contrário ao do recorrente.
        return {'autores': 'res', 'res': 'autores'}.get(recorrente, '')
    return 'autores'


def _prazo_intimacao(registro, situacao, prazo_informado='') -> str:
    if registro.tipo_prazo == 'impugnacao_embargos_execucao':
        return '15'
    if registro.tipo_prazo == 'certidao_credito':
        return '5'
    if situacao == 'preparo_irregular':
        return '2'
    if situacao == 'intempestivo':
        return ''
    if prazo_informado in ('5', '10', '15'):
        return prazo_informado
    return '10'


def _observacao_decurso(registro) -> str:
    """Observação detalhada da juntada de certidão de decurso."""
    from projudi.prazo_service import TIPOS_PRAZO

    varias = (registro.prazo_info or {}).get('intimacoes') or []
    if varias:
        seguranca_txt = {
            'integral': 'SEGURANÇA INTEGRAL DO JUÍZO',
            'parcial': (
                'depósito PARCIAL, NÃO HAVENDO SEGURANÇA INTEGRAL DO JUÍZO'),
            'nenhuma': 'NÃO HOUVE SEGURANÇA DO JUÍZO',
            'não informada': 'segurança do juízo não informada',
        }
        frases = []
        for item in varias:
            nome = item.get('parte') or 'parte não informada'
            evento = item.get('evento') or ''
            situacao = (item.get('situacao') or '').upper()
            seg = seguranca_txt.get(
                str(item.get('seguranca') or '').lower(),
                str(item.get('seguranca') or 'não informada'))
            if situacao == 'TEMPESTIVA':
                frase = (
                    f'Certifico a TEMPESTIVIDADE e a {seg} da parte '
                    f'{nome} (evento {evento}).')
            elif situacao == 'INTEMPESTIVA':
                # Na intempestividade a segurança do juízo não é analisada.
                frase = (
                    f'Certifico a INTEMPESTIVIDADE da parte {nome} '
                    f'(evento {evento}).')
            elif situacao == 'DECURSO':
                frase = (
                    f'Certifico o DECURSO DO PRAZO da parte {nome} '
                    f'(evento {evento}).')
            else:
                frase = (
                    f'Certifico, quanto à parte {nome} (evento {evento}), '
                    f'{seg}.')
            if frases:
                frase = frase.replace('Certifico ', 'Certifico ainda ', 1)
            frases.append(frase)
        texto = ' '.join(frases)
        return (
            texto.replace('—', '-').replace('–', '-')
            .replace('\xa0', ' ')
            .encode('latin-1', errors='replace')
            .decode('latin-1')
        )

    descricoes = {
        'decurso_cumprimento_liminar': 'cumprimento da Decisão Liminar',
        'decurso_manifestacao_adjudicacao': (
            'manifestação sobre o pedido de adjudicação'),
        'decurso_pagamento': 'pagamento voluntário',
    }
    descricao = descricoes.get(registro.tipo_prazo, '')
    info = TIPOS_PRAZO.get(registro.tipo_prazo, {})
    dias = registro.prazo_dias or info.get('dias') or ''
    if descricao:
        texto = (
            'Certifico para os devidos fins o decurso do prazo para '
            f'{descricao} ({dias} dias).')
    else:
        texto = (
            'Certifico para os devidos fins o decurso do prazo '
            f'({dias} dias).')

    def data(valor):
        return valor.strftime('%d/%m/%Y') if valor else 'não informada'

    info_prazo = registro.prazo_info or {}
    meio = str(info_prazo.get('meio') or '').strip().lower()
    if not meio:
        busca = (
            f'{registro.motivo or ""} {registro.texto_certidao or ""}'
        ).lower()
        if ('mandado' in busca or 'oficial de justiça' in busca
                or 'oficial de justica' in busca):
            meio = 'mandado'
        elif ('aviso de recebimento' in busca or 'correios' in busca
                or ' por ar' in busca or '(ar)' in busca):
            meio = 'ar'

    linhas = [
        f'INTIMAÇÃO - evento '
        f'{registro.evento_intimacao or "não informado"}',
    ]
    # Mandado e AR não passam por disponibilização/publicação no DJEN.
    if meio not in ('mandado', 'ar'):
        linhas.append(
            f'DISPONIBILIZAÇÃO - {data(registro.data_disponibilizacao)}')
        if registro.data_publicacao:
            linhas.append(
                f'PUBLICAÇÃO - {data(registro.data_publicacao)}')
    linhas.extend([
        f'INÍCIO DO PRAZO - {data(registro.data_inicio_contagem)}',
        f'PRAZO - {dias} dias úteis',
        f'ÚLTIMO DIA - {data(registro.ultimo_dia)}',
        f'DECURSO - {data(registro.data_decurso)}',
    ])
    # Uma única linha, com hífen ASCII e caracteres compatíveis com Latin-1.
    texto = texto + ' ' + ', '.join(linhas)
    return (
        texto.replace('—', '-').replace('–', '-')
        .replace('\xa0', ' ')
        .encode('latin-1', errors='replace')
        .decode('latin-1')
    )


def _latin1(texto) -> str:
    """Normaliza o texto para o campo de observação do Projudi (Latin-1)."""
    return (
        str(texto or '')
        .replace('—', '-').replace('–', '-')
        .replace('\xa0', ' ')
        .encode('latin-1', errors='replace')
        .decode('latin-1')
    )


def _nome_recorrente(registro) -> str:
    texto = str(getattr(registro, 'parte', '') or '').strip()
    match = re.search(r'Recorrente\s*:\s*(.+)', texto, re.I)
    return (match.group(1).strip() if match else texto)


def _partes_intimar(registro, situacao):
    """Nomes que devem ser marcados no painel de intimação.

    Opção C: somente os recorrentes com preparo irregular.
    Opção A: um único recorrente identificado.
    Opção B: sem nomes individuais, deixa o painel usar as partes
    eletrônicas do polo (None).
    """
    if situacao != 'preparo_irregular':
        return None
    from .certidao_resultado import PREPARO_IRREGULAR

    itens = _recorrentes_do_registro(registro)
    irregulares = [
        item['nome'] for item in itens
        if item['preparo'] in PREPARO_IRREGULAR
    ]
    if irregulares:
        return irregulares
    nome = _nome_recorrente(registro)
    if nome and not re.search(r'[;/|\n]', nome):
        return [nome]
    return None


def _observacao_juntada(registro, template_nome) -> str:
    """Texto da juntada; nos embargos usa a conclusão e a segurança."""
    if (registro.prazo_info or {}).get('intimacoes'):
        return _observacao_decurso(registro)
    if registro.tipo_prazo in ('transito_julgado', 'renuncia_prazo'):
        return (
            registro.texto_certidao
            or 'Certidão de Renúncia ao Prazo Recursal.'
        )[:500]
    if (registro.tipo_prazo or '').startswith('decurso_'):
        return _observacao_decurso(registro)
    if registro.tipo_prazo == 'inominado':
        nome = _nome_recorrente(registro)
        corpo = (getattr(registro, 'texto_certidao', '') or '').strip()
        if '<' in corpo and '>' in corpo:
            corpo = BeautifulSoup(
                corpo, 'html.parser').get_text(' ', strip=True)
        corpo = re.sub(r'\s+', ' ', corpo).strip()
        if nome and corpo:
            texto = f'Recorrente: {nome} - {corpo}'
        elif nome:
            texto = f'Recorrente: {nome}'
        else:
            texto = corpo or f'Juntada da {template_nome}.'
        return _latin1(texto)[:500]
    if registro.tipo_prazo == 'certidao_credito':
        return 'Juntada da Certidão de Crédito — Execução Arquivada.'
    if registro.tipo_prazo == 'impugnacao_embargos_execucao':
        from .certidao_resultado import texto_observacao_embargos

        info = registro.prazo_info or {}
        tempestivo = registro.tempestivo
        if (tempestivo is None and registro.data_protocolo
                and registro.ultimo_dia):
            tempestivo = registro.data_protocolo <= registro.ultimo_dia
        texto = texto_observacao_embargos(
            tempestivo=bool(tempestivo),
            seguranca_juizo=registro.seguranca_juizo,
            evento_impugnacao=(
                registro.evento_recurso
                or info.get('evento_impugnacao')
                or ''
            ),
            data_protocolo=registro.data_protocolo,
            data_publicacao=registro.data_publicacao,
            data_inicio=(
                registro.data_inicio_contagem
                or registro.data_disponibilizacao
            ),
            data_decurso=registro.data_decurso,
            prazo_dias=registro.prazo_dias or 15,
            meio_label=(
                info.get('meio_label')
                or 'Intimação eletrônica (DJEN)'
            ),
            com_intimacao=bool(tempestivo),
        )
        return _latin1(texto)[:500]
    return f'Juntada da {template_nome}.'


def _observacao_intimacao(registro, situacao) -> str:
    evento = str(registro.evento_recurso or '').strip()
    texto_evento = f' (evento {evento})' if evento.isdigit() else ''
    if registro.tipo_prazo == 'certidao_credito':
        return (
            'Intime-se o(a) exequente/promovente para ciência da '
            'Certidão de Crédito, conforme certidão em anexo.'
        )
    if registro.tipo_prazo == 'impugnacao_embargos_execucao':
        if situacao != 'embargos_tempestivos':
            return ''
        return (
            'Intime-se o(a) embargado(a) para, querendo, no prazo de 15 '
            '(quinze) dias úteis, apresentar impugnação/manifestação/'
            'contrarrazões aos embargos à execução'
            f'{texto_evento}, conforme certidão em anexo.'
        )
    if situacao in ('preparo', 'gratuidade'):
        return (
            'Intime(m)-se o(s) recorrido(s) para que, querendo, '
            'apresente(m) contrarrazões ao Recurso Inominado'
            f'{texto_evento}, no prazo de 10 dias úteis.'
        )
    if situacao == 'preparo_irregular':
        from .certidao_resultado import (
            PREPARO_IRREGULAR, destinatario_recorrente,
            destinatario_recorrentes,
        )

        itens = _recorrentes_do_registro(registro)
        irregulares = [
            item['nome'] for item in itens
            if item['preparo'] in PREPARO_IRREGULAR
        ]
        destinatario = (
            destinatario_recorrentes(irregulares)
            if irregulares
            else destinatario_recorrente(_nome_recorrente(registro))
        )
        return (
            f'Intime-se {destinatario}, para que, querendo, '
            'REALIZE/COMPLEMENTE O PREPARO RECURSAL em até 48 '
            '(quarenta e oito) horas, conforme o art. 42, § 1º, da '
            'Lei nº 9.099/95: o recorrente deve fazê-lo, '
            'independentemente de intimação, nas 48 horas seguintes à '
            'interposição, sob pena de deserção.'
        )
    return ''


def montar_plano(registro, user=None, processo_url='', polo='',
                 prazo='') -> dict:
    """Monta o plano sem escrever no Projudi."""
    template_nome = _template_nome(registro)
    html = _html_certidao(registro)
    url = _processo_url(registro, processo_url, user)
    interno = _proc_projudi(url)
    situacao = _situacao(registro)
    polo_final = _polo_intimacao(registro, situacao, polo, user)
    prazo_final = _prazo_intimacao(registro, situacao, prazo)
    observacao_intimacao = _observacao_intimacao(registro, situacao)

    from .certidao_resultado import PREPARO_IRREGULAR

    recorrentes_irregulares = [
        item['nome'] for item in _recorrentes_do_registro(registro)
        if item['preparo'] in PREPARO_IRREGULAR
    ]
    partes_intimar = _partes_intimar(registro, situacao)

    erros = []
    if not html:
        erros.append(
            'Preview da certidão não encontrado. Gere novamente a certidão.')
    if not url:
        erros.append(
            'URL do processo no Projudi não cadastrada e não foi possível '
            'localizar automaticamente. Informe a URL '
            'DadosProcesso?numeroProcesso=...')
    elif not interno:
        erros.append(
            'Número interno do Projudi (numeroProcesso=...) não encontrado '
            'na URL.')

    from projudi.models import MovimentacaoRecord

    ja_juntada = (
        MovimentacaoRecord.objects
        .filter(
            processo=registro.processo,
            descricao_movimentacao=template_nome,
            status='cumprido',
        )
        .order_by('-created_at')
        .first()
    )

    if registro.tipo_prazo == 'impugnacao_embargos_execucao':
        pode_intimar = situacao == 'embargos_tempestivos'
    elif registro.tipo_prazo == 'certidao_credito':
        pode_intimar = True
    else:
        pode_intimar = (
            registro.tipo_prazo == 'inominado'
            and situacao in (
                'preparo', 'gratuidade', 'preparo_irregular')
        )
    pode_juntar_intimar = pode_intimar and not ja_juntada

    prazo_codigo = {
        '2': '1', '5': '2', '10': '3', '15': '4',
    }.get(prazo_final, '3')

    parte_exibida = registro.parte
    parte_label = 'Parte/recorrente'
    if registro.tipo_prazo == 'certidao_credito':
        parte_exibida = (
            _nome_parte_por_polo(registro, 'autores')
            or registro.parte)
        parte_label = 'Exequente/Promovente'
    elif registro.tipo_prazo == 'impugnacao_embargos_execucao':
        parte_exibida = _nome_parte_por_polo(registro, polo_final)
        parte_label = (
            'Embargado(a)' if polo_final == 'autores'
            else 'Embargante/Executado(a)')
        if not parte_exibida:
            parte_exibida = registro.parte
            parte_label = 'Parte nos autos'

    situacao_label = {
        'preparo': 'Preparo regular',
        'preparo_irregular': 'Preparo incompleto/não pago',
        'gratuidade': 'Gratuidade',
        'intempestivo': 'INTEMPESTIVO',
        'embargos_tempestivos': 'EMBARGOS TEMPESTIVOS',
        'embargos_intempestivos': 'EMBARGOS INTEMPESTIVOS',
    }.get(situacao, situacao)

    return {
        'registro': registro,
        'template_nome': template_nome,
        'processo': registro.processo,
        'processo_url': url,
        'proc_projudi': interno,
        'html_certidao': html,
        'html_tamanho': len(html),
        'parte': parte_exibida,
        'parte_label': parte_label,
        'situacao': situacao,
        'situacao_label': situacao_label,
        'polo': polo_final,
        'prazo': prazo_final,
        'prazo_codigo': prazo_codigo,
        'motivo_intimacao': '3',
        'tipo_localizador': registro.tipo_localizador or '',
        'localizador': registro.localizador or '',
        'tipo_conclusao': registro.tipo_conclusao or '18',
        'juiz_conclusao': registro.juiz_conclusao or '41201',
        'pode_intimar': pode_intimar,
        'pode_juntar_intimar': pode_juntar_intimar,
        'partes_intimar': partes_intimar,
        'recorrentes_irregulares': recorrentes_irregulares,
        'observacao_juntada': _observacao_juntada(
            registro, template_nome),
        'observacao_intimacao': observacao_intimacao,
        'erros': erros,
        'preview_disponivel': bool(registro.certidao_path),
        'pode_juntar': bool(html and url and interno) and not ja_juntada,
        'ja_juntada': bool(ja_juntada),
        'movimentacao_id': ja_juntada.id if ja_juntada else None,
        'assinatura_manual': not bool(
            getattr(user, 'projudi_password', '') if user else ''),
    }


def executar_juntada(registro, user, plano=None, enviar_contador=False):
    """Executa a juntada real no Projudi via MovimentacaoService."""
    from projudi.movimentacao_service import MovimentacaoService

    plano = plano or montar_plano(registro, user)
    if plano.get('ja_juntada') and not plano.get('forcar_rejuntada'):
        raise ValueError(
            'Certidão já juntada no Projudi. Marque "Juntar novamente" '
            'para repetir.')
    if plano.get('erros'):
        raise ValueError('; '.join(plano['erros']))

    observacao = plano['observacao_juntada']
    if enviar_contador:
        # Na juntada + contadoria, a observação pode ser o corpo da certidão.
        observacao = (registro.texto_certidao or '').strip()
        if not observacao:
            try:
                from bs4 import BeautifulSoup
                observacao = BeautifulSoup(
                    plano.get('html_certidao') or '', 'html.parser'
                ).get_text(' ', strip=True)
            except Exception:
                observacao = plano['observacao_juntada']
        observacao = (observacao or plano['observacao_juntada'])[:500]
        observacao = (
            'AUTOS AO CONTADOR - ' + observacao)[:500]

    service = MovimentacaoService(user)
    record = service.importar(
        processo_numero=registro.processo,
        act_verb='certifique-se',
        observacao=observacao,
        categoria='certidao',
        processo_cnj=registro.processo,
        parte_nome=registro.parte or '',
        url_processo=plano['processo_url'],
        codigo_movimentacao='581',
        descricao_movimentacao=plano['template_nome'],
        tipo_localizador=(
            plano.get('tipo_localizador') or ''
            if plano.get('aplicar_localizador') else ''),
        localizador=(
            plano.get('localizador') or ''
            if plano.get('aplicar_localizador') else ''),
    )
    service.criar_log(
        record,
        'info',
        f'Dados internos da certidão: {registro.motivo}',
        {
            'prazo_djen_id': registro.id,
            'evento_intimacao': registro.evento_intimacao,
        },
    )
    ok = service.executar_requests(
        record,
        certidao_html=plano['html_certidao'],
        certidao_titulo=plano['template_nome'],
        enviar_contador=enviar_contador,
    )
    return ok, record


def executar_contadoria(registro, user, plano):
    """Remete os autos à contadoria (movimentação 11383 + contador)."""
    from projudi.movimentacao_service import MovimentacaoService

    service = MovimentacaoService(user)
    record = service.importar(
        processo_numero=registro.processo,
        act_verb='contadoria',
        observacao='Remessa à contadoria.',
        categoria='outro',
        processo_cnj=registro.processo,
        url_processo=plano.get('processo_url') or '',
        codigo_movimentacao='11383',
        descricao_movimentacao='Remessa à Contadoria',
    )
    ok = service.executar_requests(record, enviar_contador=True)
    return ok, record


def executar_conclusao(registro, user, plano, tipo_conclusao='18',
                       juiz_conclusao='41201'):
    """Registra a conclusão ao juiz no Projudi (movimentação 11383).

    O tipo segue o radio ``conclusao`` do Projudi: 1=Despacho,
    2=Decisão, 3=Sentença, 18=Embargos de Execução, 19=Sentença
    Extintiva, entre outros. O juiz padrão é o Dr. Martinho (41201).
    """
    from projudi.movimentacao_service import MovimentacaoService

    service = MovimentacaoService(user)
    record = service.importar(
        processo_numero=registro.processo,
        act_verb='conclusao',
        observacao='Conclusão',
        categoria='outro',
        processo_cnj=registro.processo,
        url_processo=plano.get('processo_url') or '',
        codigo_movimentacao='11383',
        descricao_movimentacao='Conclusão',
    )
    ok = service.executar_requests(
        record,
        conclusao=str(tipo_conclusao or '18'),
        login_conclusao_pessoal=str(juiz_conclusao or '41201'),
    )
    return ok, record


def executar_juntada_e_intimacao(registro, user, plano=None):
    """Junta a certidão e, se cabível, intima o embargado.

    A juntada é executada primeiro. Só depois de confirmada a certidão no
    Projudi é feita a intimação do embargado para manifestação (15 dias).
    Retorna ``(juntada_ok, record, intimacao_ok, erro_intimacao)``.
    """
    plano = plano or montar_plano(registro, user)
    if registro.tipo_prazo not in (
            'impugnacao_embargos_execucao', 'inominado'):
        raise ValueError(
            'A intimação automática está disponível para a '
            'impugnação/embargos à execução e para o recurso inominado.')
    if not plano.get('pode_intimar'):
        raise ValueError(
            'A intimação só é feita quando a certidão ainda não foi '
            'juntada e a situação permite: embargos TEMPESTIVOS, ou '
            'recurso inominado com preparo/gratuidade (recorrido para '
            'contrarrazões) ou intempestividade.')
    if plano.get('ja_juntada') and not plano.get('forcar_rejuntada'):
        raise ValueError(
            'Certidão já juntada no Projudi. Marque "Juntar novamente" '
            'para repetir.')

    ok, record = executar_juntada(registro, user, plano=plano)
    if not ok:
        return False, record, False, ''

    intimacao_ok, erro = executar_intimacao(registro, user, plano)
    return True, record, intimacao_ok, erro


def executar_intimacao(registro, user, plano, nao_concluir=False):
    """Intima a parte conforme o plano, sem juntar a certidão.

    Usado quando a certidão já foi juntada e o usuário escolhe
    "Apenas intimar" (ex.: juntada anterior sem intimação).
    Retorna ``(ok, erro)``.

    ``nao_concluir=True`` é o modo de teste: preenche a movimentação e o
    painel de intimação, mas não clica em Concluir, não assina e não expede
    AR/mandado. Nada é registrado no Projudi.
    """
    from projudi.movimentacao_service import MovimentacaoService

    try:
        intimacao_ok = MovimentacaoService(user).executar_com_intimacao(
            processo_numero=registro.processo,
            observacao=plano['observacao_intimacao'],
            descricao_mov='Intimação',
            proc_projudi=plano['proc_projudi'],
            prazo_intimacao=(
                plano.get('prazo_codigo')
                or plano.get('prazo')
                or '4'
            ),
            motivo_intimacao=plano.get('motivo_intimacao') or '3',
            polo_intimacao=plano.get('polo') or 'autores',
            partes_intimar=plano.get('partes_intimar'),
            intimacao_individual=True,
            tipo_localizador=plano.get('tipo_localizador') or '',
            localizador=plano.get('localizador') or '',
            envia_mp=bool(plano.get('enviar_mp')),
            cod_nucleo_mp=plano.get('cod_nucleo_mp') or '31',
            tipo_parecer_mp=plano.get('tipo_parecer_mp') or '6',
            prazo_mp=plano.get('prazo_mp') or '5',
            promotor_mp=plano.get('promotor_mp') or None,
            # Intimação exclusivamente eletrônica: sem AR e sem mandado.
            fallback_ar=False,
            expedir_ar=False,
            nao_concluir=bool(nao_concluir),
        )
        return bool(intimacao_ok), ''
    except Exception as exc:
        return False, str(exc)
