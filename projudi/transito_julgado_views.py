"""Prévia e criação da movimentação 848 — Trânsito em Julgado."""
from datetime import datetime

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.views import View

from .movimentacao_service import MovimentacaoService
from .transito_julgado_service import TransitoJulgadoService


def _contexto_form(processo=''):
    return {'processo': processo}


def _intro_certidao(processo, escopo, nome_parte='', papel='',
                    ocorrido=True):
    """Abertura objetiva da certidão de trânsito."""
    if escopo == 'autores':
        alvo = 'as partes autoras'
    elif escopo == 'res':
        alvo = 'as partes rés'
    elif escopo == 'parte':
        papel_norm = (papel or '').upper()
        if 'PROMOVENTE' in papel_norm or 'AUTOR' in papel_norm:
            alvo = f'o autor específico: {nome_parte}'
        else:
            alvo = f'o réu específico: {nome_parte}'
    else:
        alvo = 'todas as partes'
    if ocorrido:
        return (
            'Certifico para os devidos fins o Trânsito em Julgado do '
            f'Processo n° {processo}, tendo em vista o decurso do prazo de '
            '10 (dez) dias úteis para '
            f'{alvo}, conforme as observações a seguir:'
        )
    return (
        'Certifico para os devidos fins que o Trânsito em Julgado do '
        f'Processo n° {processo}, para {alvo}, ainda NÃO OCORREU, tendo '
        'em vista o decurso do prazo de 10 (dez) dias úteis, conforme as '
        'observações a seguir:'
    )


class TransitoJulgadoView(LoginRequiredMixin, View):
    template_name = 'projudi/transito_julgado.html'

    def get(self, request):
        return render(request, self.template_name, _contexto_form(
            request.GET.get('processo', '')
        ))

    def post(self, request):
        processo = (request.POST.get('processo') or '').strip()
        if not processo:
            messages.error(request, 'Informe o número do processo.')
            return redirect('projudi:transito_julgado')

        if request.POST.get('acao') == 'intimacao_manual':
            parte_nome = (request.POST.get('parte_nome') or '').strip()
            data_txt = (request.POST.get('data') or '').strip()
            evento_int = (request.POST.get('evento') or '').strip()
            meio = (request.POST.get('meio') or 'ar').strip()
            if not parte_nome or not data_txt:
                messages.error(
                    request,
                    'Informe a parte e a data da intimação manual.')
                return redirect('projudi:transito_julgado')
            from base.utils import normalize_process_number
            from accounts.models import Tenant
            from processes.models import Process
            from .models import TransitoIntimacaoManual

            data_manual = None
            for formato in ('%Y-%m-%d', '%d/%m/%Y'):
                try:
                    data_manual = datetime.strptime(
                        data_txt, formato).date()
                    break
                except ValueError:
                    continue
            if not data_manual:
                messages.error(
                    request, 'Data da intimação manual inválida.')
                return redirect('projudi:transito_julgado')

            normalizado = normalize_process_number(processo).zfill(20)
            proc = Process.objects.filter(
                number_normalized=normalizado).first()
            if not proc:
                tenant = getattr(request.user, 'tenant', None)
                if tenant is None:
                    tenant = Tenant.objects.first()
                proc = Process.objects.create(
                    number=processo,
                    number_normalized=normalizado,
                    tenant=tenant,
                    status='analyzing',
                )
            TransitoIntimacaoManual.objects.update_or_create(
                process=proc,
                parte_nome=parte_nome,
                defaults={
                    'data': data_manual,
                    'evento': evento_int,
                    'meio': meio if meio in ('ar', 'mandado', 'outro') else 'ar',
                    'user': request.user,
                    'observacao': 'Intimação informada manualmente.',
                },
            )
            messages.success(
                request,
                f'Intimação manual registrada para {parte_nome} em '
                f'{data_manual:%d/%m/%Y}.')

        if request.POST.get('acao') == 'renuncia':
            parte_nome = (request.POST.get('parte_nome') or '').strip()
            data_txt = (request.POST.get('data') or '').strip()
            if not parte_nome:
                messages.error(request, 'Informe a parte que renunciou.')
                return redirect('projudi:transito_julgado')
            try:
                data_renuncia = (
                    datetime.strptime(data_txt, '%Y-%m-%d').date()
                    if data_txt else datetime.now().date())
            except ValueError:
                messages.error(request, 'Data da renúncia inválida.')
                return redirect('projudi:transito_julgado')
            from processes.models import Process
            from .models import TransitoRenuncia
            proc = Process.objects.filter(number__iexact=processo).first()
            if not proc:
                messages.error(request, 'Processo não cadastrado no sistema.')
                return redirect('projudi:transito_julgado')
            TransitoRenuncia.objects.update_or_create(
                process=proc, parte_nome=parte_nome,
                defaults={
                    'data': data_renuncia,
                    'user': request.user,
                    'observacao': 'Renúncia ao prazo de recurso.',
                },
            )
            messages.success(
                request,
                f'Renúncia ao prazo de recurso registrada para {parte_nome}.')

        resultado = TransitoJulgadoService(request.user).analisar(processo)
        if resultado.get('erro'):
            messages.error(request, resultado['erro'])
            return render(
                request, self.template_name,
                _contexto_form(processo),
            )

        transited = {'TRANSITADO', 'RENÚNCIA/DISPENSA'}
        partes = resultado['partes']
        autores = [
            p for p in partes
            if 'PROMOVENTE' in (p.get('papel') or '').upper()
            or 'AUTOR' in (p.get('papel') or '').upper()
        ]
        reus = [
            p for p in partes
            if 'PROMOVIDO' in (p.get('papel') or '').upper()
            or 'REU' in (p.get('papel') or '').upper()
            or 'RÉU' in (p.get('papel') or '').upper()
        ]
        return render(
            request, 'projudi/transito_julgado_preview.html',
            {
                'resultado': resultado,
                'pode_todos': resultado['status_geral'] == 'TRANSITADO',
                'pode_autores': (
                    bool(autores)
                    and all(p['status'] in transited for p in autores)
                ),
                'pode_res': (
                    bool(reus)
                    and all(p['status'] in transited for p in reus)
                ),
                'partes_transitadas': [
                    p for p in partes if p['status'] in transited
                ],
                'partes_renunciadas': [
                    p for p in partes
                    if p['status'] == 'RENÚNCIA/DISPENSA'
                ],
                'hoje': datetime.now().date(),
            },
        )


class TransitoJulgadoCriarView(LoginRequiredMixin, View):
    """Cria a Mov848 na fila de movimentações, sem executar automaticamente."""

    def post(self, request):
        processo = (request.POST.get('processo') or '').strip()
        escopo = (request.POST.get('escopo') or 'todos').strip().lower()
        parte_nome = (request.POST.get('parte_nome') or '').strip()

        if not processo:
            messages.error(request, 'Processo não informado.')
            return redirect('projudi:transito_julgado')

        resultado = TransitoJulgadoService(request.user).analisar(processo)
        if resultado.get('erro'):
            messages.error(request, resultado['erro'])
            return redirect('projudi:transito_julgado')

        partes = resultado['partes']
        transited = {'TRANSITADO', 'RENÚNCIA/DISPENSA'}

        if escopo == 'certidao_renuncia':
            parte = next(
                (p for p in partes if p['nome'] == parte_nome), None)
            if not parte:
                messages.error(request, 'Selecione a parte renunciante.')
                return redirect('projudi:transito_julgado')
            if parte['status'] != 'RENÚNCIA/DISPENSA':
                messages.error(
                    request,
                    'A parte selecionada não está marcada como '
                    'renúncia/dispensa.')
                return redirect('projudi:transito_julgado')
            data_txt = (request.POST.get('data') or '').strip()
            try:
                data_ren = (
                    datetime.strptime(data_txt, '%Y-%m-%d').date()
                    if data_txt else datetime.now().date())
            except ValueError:
                data_ren = datetime.now().date()

            from pathlib import Path
            from django.conf import settings
            from django.template import Context, Template
            from projudi.arquivo_texto import escrever_certidao
            from projudi.certidao_layout import html_certidao_padrao
            from projudi.models import PrazoDjenRecord

            intro = (
                'Certifico para os devidos fins que a parte '
                f'{parte["nome"]} renunciou ao prazo de recurso no '
                f'Processo n° {resultado["processo"]}, em '
                f'{data_ren:%d/%m/%Y}, conforme registro nos autos.'
            )
            detalhes = (
                '<div style="font-size:10pt;font-family:Courier New,monospace;'
                'margin:22px 0 30px;">'
                f'<strong>PARTE:</strong> {parte["nome"]}<br>'
                f'<strong>DATA DA RENÚNCIA:</strong> '
                f'{data_ren:%d/%m/%Y}<br>'
                '<strong>ASSINATURA DA PARTE:</strong> '
                '________________________________________'
                '</div>'
            )
            html = html_certidao_padrao(
                intro,
                titulo='CERTIDÃO DE RENÚNCIA AO PRAZO RECURSAL',
                detalhes=detalhes,
            )
            html = Template(html).render(Context({
                'processo': resultado['processo'],
                'data': datetime.now().strftime('%d/%m/%Y'),
                'servidor': (
                    request.user.get_full_name() or request.user.email),
                'servidor_cargo': 'Servidor',
            }))
            pasta = Path(settings.BASE_DIR) / 'var'
            pasta.mkdir(parents=True, exist_ok=True)
            saida = pasta / (
                'certidao_renuncia_prazo_'
                f'{datetime.now().strftime("%Y%m%d_%H%M%S")}.html')
            escrever_certidao(
                saida,
                '<!doctype html><html><head><meta charset="iso-8859-1">'
                f'</head><body><div class="folha">{html}</div></body></html>',
            )
            record = PrazoDjenRecord.objects.create(
                processo=resultado['processo'],
                processo_url=resultado['url'],
                parte=parte['nome'],
                origem='movimentacao',
                tipo_prazo='renuncia_prazo',
                texto_certidao=intro,
                prazo_info={
                    'renuncia': {
                        'parte': parte['nome'],
                        'data': str(data_ren),
                    },
                },
                certidao_path=str(saida),
                servidor=(
                    request.user.get_full_name() or request.user.email),
            )
            messages.success(
                request,
                f'✅ Certidão de renúncia criada (#{record.id}). '
                'Confira e decida se vai juntar.',
            )
            return redirect(
                'projudi:certidao_juntar_intimar', pk=record.id)

        if escopo == 'previsao_geral':
            pendentes = [
                p for p in partes
                if p['status'] not in transited
            ]
            datas = [
                p.get('decurso') for p in pendentes
                if p.get('decurso')
            ]
            if not datas:
                messages.error(
                    request,
                    'Não há data de decurso suficiente para prever o '
                    'trânsito geral. Confira as intimações das partes.')
                return redirect('projudi:transito_julgado')
            previsao = max(datas)
            nomes_pendentes = ', '.join(
                f"{p['nome']} ({p['status']})" for p in pendentes)
            observacao = (
                'Certifico para os devidos fins que o Trânsito em Julgado '
                f'do Processo n° {resultado["processo"]} para todas as '
                'partes, ainda NÃO OCORREU. Conforme os atos ocorridos no '
                'processo supra, o trânsito em julgado geral ocorrerá em '
                f'{previsao.strftime("%d/%m/%Y")}, após o decurso do prazo '
                'da última parte intimada.'
            )
            if nomes_pendentes:
                observacao += f' Partes pendentes: {nomes_pendentes}.'
            renunciadas = [
                p for p in partes
                if p.get('status') == 'RENÚNCIA/DISPENSA'
            ]
            frase_renuncia = ''
            if renunciadas:
                nomes_ren = '; '.join(
                    str(p.get('nome') or '') for p in renunciadas)
                frase_renuncia = (
                    'Ressalte-se que há registro de renúncia ao prazo de '
                    f'recurso da parte: {nomes_ren}.')
            else:
                frase_renuncia = (
                    'Ressalte-se que não há registro de petições expressas '
                    'de renúncia ao prazo de recurso.')
            observacao += ' ' + frase_renuncia

            # Fluxo único de observação: intimação e conclusão só podem
            # acontecer DENTRO da 11383 de previsão. Não são ações
            # independentes: "juntar observação + intimar" e
            # "juntar observação + conclusão".
            if request.POST.get('juntar_observacao') == 'on':
                partes_eletronicas = [
                    p['nome'] for p in partes
                    if p.get('eletronico')
                ]
                intimar_obs = (
                    request.POST.get('intimar') == 'on'
                    and bool(partes_eletronicas)
                )
                if request.POST.get('intimar') == 'on' and not intimar_obs:
                    messages.warning(
                        request,
                        'Nenhuma parte com intimação eletrônica foi '
                        'localizada; a intimação não será feita.')
                concluir_obs = request.POST.get('conclusao') == 'on'

                record = MovimentacaoService(request.user).importar(
                    processo_numero=resultado['processo'],
                    act_verb='certifique-se',
                    observacao=observacao,
                    categoria='registro',
                    origem='movimentacao',
                    processo_cnj=resultado['processo'],
                    parte_papel='todos',
                    url_processo=resultado['url'],
                    codigo_movimentacao='11383',
                    descricao_movimentacao=(
                        'Observação de Previsão de Trânsito em Julgado'),
                )
                try:
                    ok = MovimentacaoService(request.user).executar_requests(
                        record,
                        intimar=intimar_obs,
                        partes_intimar=(
                            partes_eletronicas if intimar_obs else None),
                        polo_intimacao=(
                            request.POST.get('polo_intimacao')
                            or 'todos'),
                        conclusao='18' if concluir_obs else '',
                        login_conclusao_pessoal=(
                            request.POST.get('juiz_conclusao')
                            or '41201'),
                    )
                except Exception as exc:
                    messages.error(
                        request,
                        f'Observação criada (#{record.id}), mas a execução '
                        f'falhou: {exc}')
                    return redirect(
                        'projudi:movimentacao_detail', pk=record.id)
                if ok:
                    messages.success(
                        request,
                        '✅ Observação de previsão do trânsito juntada no '
                        f'Projudi (movimentação #{record.id}).')
                else:
                    messages.warning(
                        request,
                        'A observação foi criada, mas a execução não foi '
                        f'confirmada (#{record.id}).')
                return redirect(
                    'projudi:movimentacao_detail', pk=record.id)

            if request.POST.get('juntar') == 'on':
                from datetime import datetime
                from pathlib import Path
                from django.conf import settings
                from django.template import Context, Template
                from html import escape as html_escape
                from projudi.arquivo_texto import escrever_certidao
                from projudi.certidao_layout import html_certidao_padrao
                from projudi.models import PrazoDjenRecord

                linhas = []
                for p in partes:
                    linhas.append(
                        '<tr>'
                        f'<td>{html_escape(p.get("nome") or "")}</td>'
                        f'<td>{html_escape(p.get("status") or "")}</td>'
                        f'<td>{p.get("data_intimacao").strftime("%d/%m/%Y") if p.get("data_intimacao") else ""}</td>'
                        f'<td>{p.get("ultimo_dia").strftime("%d/%m/%Y") if p.get("ultimo_dia") else ""}</td>'
                        f'<td>{p.get("decurso").strftime("%d/%m/%Y") if p.get("decurso") else ""}</td>'
                        '</tr>'
                    )
                detalhes = (
                    '<table style="width:100%;border-collapse:collapse;'
                    'font-size:8pt;font-family:Courier New,monospace;">'
                    '<tr><th>PARTE</th><th>STATUS</th><th>INTIMAÇÃO</th>'
                    '<th>ÚLTIMO DIA</th><th>TRÂNSITO</th></tr>'
                    + ''.join(linhas) + '</table>'
                )
                corpo_cert = observacao
                extra_html = ''
                if frase_renuncia:
                    corpo_cert = observacao.replace(
                        ' ' + frase_renuncia, '')
                    extra_html = (
                        '<div style="font-size:10pt;'
                        "font-family:'Courier New',monospace;"
                        'margin:0 0 18px;text-align:justify;'
                        'text-indent:80px;">'
                        f'<strong>{frase_renuncia}</strong></div>'
                    )
                html = html_certidao_padrao(
                    corpo_cert,
                    titulo='CERTIDÃO DE PREVISÃO DE TRÂNSITO EM JULGADO',
                    detalhes=detalhes,
                    extra_html=extra_html,
                )
                html = Template(html).render(Context({
                    'processo': resultado['processo'],
                    'data': datetime.now().strftime('%d/%m/%Y'),
                    'servidor': (
                        request.user.get_full_name()
                        or request.user.email),
                    'servidor_cargo': 'Servidor',
                }))
                pasta = Path(settings.BASE_DIR) / 'var'
                pasta.mkdir(parents=True, exist_ok=True)
                saida = pasta / (
                    'certidao_transito_previsao_'
                    f'{datetime.now().strftime("%Y%m%d_%H%M%S")}.html')
                escrever_certidao(
                    saida,
                    '<!doctype html><html><head><meta charset="iso-8859-1">'
                    f'</head><body><div class="folha">{html}</div>'
                    '</body></html>',
                )
                record = PrazoDjenRecord.objects.create(
                    processo=resultado['processo'],
                    processo_url=resultado['url'],
                    parte=' / '.join(
                        p.get('nome') or '' for p in partes),
                    origem='movimentacao',
                    tipo_prazo='transito_julgado',
                    prazo_dias=10,
                    ultimo_dia=previsao,
                    data_decurso=previsao,
                    evento_origem=(
                        resultado.get('sentenca') or {}).get('evento', ''),
                    texto_certidao=observacao,
                    prazo_info={'transito': partes, 'previsao': str(previsao)},
                    certidao_path=str(saida),
                    servidor=(
                        request.user.get_full_name()
                        or request.user.email),
                )
                messages.success(
                    request,
                    '✅ Certidão de previsão do trânsito criada '
                    f'(#{record.id}). Confira e decida se vai juntar.',
                )
                return redirect(
                    'projudi:certidao_juntar_intimar', pk=record.id)

            record = MovimentacaoService(request.user).importar(
                processo_numero=resultado['processo'],
                act_verb='certifique-se',
                observacao=observacao,
                categoria='registro',
                origem='movimentacao',
                processo_cnj=resultado['processo'],
                parte_papel='todos',
                url_processo=resultado['url'],
                codigo_movimentacao='11383',
                descricao_movimentacao=(
                    'Observação de Previsão de Trânsito em Julgado'),
            )
            messages.success(
                request,
                '✅ Observação de previsão do trânsito geral criada na '
                f'fila (movimentação #{record.id}).',
            )
            return redirect('projudi:movimentacao_detail', pk=record.id)

        if escopo == 'todos':
            if resultado['status_geral'] != 'TRANSITADO':
                messages.error(
                    request,
                    'O processo não está transited para todas as partes.'
                )
                return redirect('projudi:transito_julgado')
            papel = 'todos'
            nomes = 'todas as partes'
            selecionadas = partes
        elif escopo in ('autores', 'res'):
            grupo = [
                p for p in partes
                if (papel := (p.get('papel') or '').upper())
                and (
                    ('PROMOVENTE' in papel or 'AUTOR' in papel)
                    if escopo == 'autores'
                    else ('PROMOVIDO' in papel or 'REU' in papel or 'RÉU' in papel)
                )
            ]
            if not grupo or any(p['status'] not in transited for p in grupo):
                messages.error(
                    request,
                    'Nem todas as partes desse polo estão transitadas.'
                )
                return redirect('projudi:transito_julgado')
            papel = escopo
            nomes = 'autores' if escopo == 'autores' else 'réus'
            selecionadas = grupo
        elif escopo == 'parte':
            parte = next(
                (p for p in partes if p['nome'] == parte_nome), None
            )
            if not parte or parte['status'] not in transited:
                messages.error(
                    request,
                    'A parte selecionada não está transitada.'
                )
                return redirect('projudi:transito_julgado')
            papel = 'parte'
            nomes = parte['nome']
            selecionadas = [parte]
        else:
            messages.error(request, 'Escopo inválido.')
            return redirect('projudi:transito_julgado')

        nome_especifico = (
            partes and next(
                (p['nome'] for p in partes if p['nome'] == parte_nome), '')
            if escopo == 'parte' else '')
        papel_especifico = (
            next((p.get('papel') or '' for p in partes
                  if p['nome'] == parte_nome), '')
            if escopo == 'parte' else '')
        observacao = _intro_certidao(
            resultado['processo'], escopo,
            nome_especifico, papel_especifico)
        detalhes = ' '.join(
            p.get('explicacao', '') for p in selecionadas
            if p.get('explicacao'))
        if detalhes:
            observacao += ' ' + detalhes

        record = MovimentacaoService(request.user).importar(
            processo_numero=resultado['processo'],
            act_verb='transitado em julgado',
            observacao=observacao,
            categoria='registro',
            origem='movimentacao',
            processo_cnj=resultado['processo'],
            parte_nome=parte_nome if escopo == 'parte' else '',
            parte_papel=papel,
            url_processo=resultado['url'],
            codigo_movimentacao='848',
            descricao_movimentacao='Transitado em Julgado',
        )
        messages.success(
            request,
            f'✅ Mov848 criada na fila (#{record.id}) para {nomes}. '
            'Confira e execute na Fila de Movimentações.'
        )

        if (request.POST.get('incluir_certidao_credito') == 'on'
                and escopo == 'todos'):
            try:
                from base.utils import normalize_process_number
                from processes.models import Process
                from projudi.certidao_credito_service import (
                    gerar_certidao_credito,
                )

                numero = normalize_process_number(resultado['processo'])
                proc = Process.objects.filter(
                    number_normalized=numero).first()
                if proc is None:
                    raise ValueError(
                        'processo não encontrado no banco local')
                credito, _ctx, _saida = gerar_certidao_credito(
                    proc,
                    user=request.user,
                    servidor=(
                        (request.user.get_full_name()
                         if hasattr(request.user, 'get_full_name') else '')
                        or request.user.email),
                    servidor_cargo='Servidor',
                    incluir_transito=True,
                    evento_transito='848',
                    proximo='juntar',
                )
                messages.success(
                    request,
                    f'📄 Certidão de Crédito gerada no ato contínuo '
                    f'(#{credito.id}). Confira o exequente e confirme '
                    'Juntar/Intimar.'
                )
                return redirect(
                    'projudi:certidao_juntar_intimar', pk=credito.id)
            except Exception as exc:
                messages.warning(
                    request,
                    'A Mov848 foi criada, mas a Certidão de Crédito não '
                    f'pôde ser gerada automaticamente: {exc}. '
                    'Use “Nova Certidão de Crédito” para gerar manualmente.'
                )

        return redirect('projudi:movimentacao_fila')
