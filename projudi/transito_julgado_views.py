"""Prévia e criação da movimentação 848 — Trânsito em Julgado."""
from datetime import date

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.views import View

from .assinantes import ASSINANTE_PADRAO, ASSINANTES
from .movimentacao_service import MovimentacaoService
from .transito_julgado_service import TransitoJulgadoService


def _contexto_form(processo=''):
    return {'processo': processo}


def _json_serializavel(valor):
    """Converte datas/decimais de um resultado para JSONField."""
    if hasattr(valor, 'isoformat'):
        return valor.isoformat()
    if isinstance(valor, dict):
        return {
            chave: _json_serializavel(item)
            for chave, item in valor.items()
        }
    if isinstance(valor, (list, tuple)):
        return [_json_serializavel(item) for item in valor]
    return valor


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
        resultado = TransitoJulgadoService(request.user).analisar(processo)
        if resultado.get('erro'):
            messages.error(request, resultado['erro'])
            return render(
                request, self.template_name,
                _contexto_form(processo),
            )

        if request.POST.get('acao') == 'renuncia':
            from datetime import datetime
            from base.utils import normalize_process_number
            from processes.models import Process
            from .models import TransitoRenuncia

            parte_nome = (request.POST.get('parte_nome') or '').strip()
            data_txt = (request.POST.get('data') or '').strip()
            if not parte_nome:
                messages.error(request, 'Selecione a parte que renunciou.')
                return redirect('projudi:transito_julgado')
            data_renuncia = datetime.now().date()
            if data_txt:
                for formato in ('%Y-%m-%d', '%d/%m/%Y'):
                    try:
                        data_renuncia = datetime.strptime(
                            data_txt, formato
                        ).date()
                        break
                    except ValueError:
                        continue
                else:
                    messages.error(request, 'Data da renúncia inválida.')
                    return redirect('projudi:transito_julgado')

            digitos = normalize_process_number(
                resultado['processo']
            ).zfill(20)
            processo_local = (
                Process.objects.filter(number_normalized=digitos).first()
                or Process.objects.filter(
                    number__iexact=resultado['processo']
                ).first()
            )
            if processo_local is None:
                processo_local = Process.objects.create(
                    number=resultado['processo'],
                    number_normalized=digitos,
                    tenant=getattr(request.user, 'tenant', None),
                    status='analyzing',
                    projudi_url=resultado.get('url') or '',
                )
            TransitoRenuncia.objects.update_or_create(
                process=processo_local,
                parte_nome=parte_nome,
                defaults={
                    'data': data_renuncia,
                    'user': request.user,
                    'observacao': 'Renúncia ao prazo de recurso.',
                },
            )
            messages.success(
                request,
                f'Renúncia ao prazo de recurso registrada para '
                f'{parte_nome} em {data_renuncia:%d/%m/%Y}.'
            )
            # Atualiza a prévia sem consultar o Projudi novamente.
            for parte in resultado['partes']:
                if parte.get('nome') == parte_nome:
                    parte.update({
                        'status': 'RENÚNCIA/DISPENSA',
                        'data_renuncia': data_renuncia,
                        'observacao': 'Renúncia ao prazo de recurso.',
                    })
                    break
            resultado['status_geral'] = (
                'TRANSITADO'
                if all(
                    p.get('status') in ('TRANSITADO', 'RENÚNCIA/DISPENSA')
                    for p in resultado['partes']
                )
                else 'NÃO TRANSITADO'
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
                'hoje': date.today(),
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

        if escopo == 'todos':
            if resultado['status_geral'] != 'TRANSITADO':
                messages.error(
                    request,
                    'O processo não está transited para todas as partes.'
                )
                return redirect('projudi:transito_julgado')
            papel = 'todos'
            nomes = 'todas as partes'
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
        else:
            messages.error(request, 'Escopo inválido.')
            return redirect('projudi:transito_julgado')

        record = MovimentacaoService(request.user).importar(
            processo_numero=resultado['processo'],
            act_verb='transitado em julgado',
            observacao=f'Transitado em julgado — {nomes}.',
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
        return redirect('projudi:movimentacao_fila')


class TransitoJulgadoCertidaoView(LoginRequiredMixin, View):
    """Gera a certidão de trânsito e abre a prévia com ações de juntada."""

    def post(self, request):
        from datetime import datetime
        from html import escape
        from django.template import Context, Template
        from django.utils.safestring import mark_safe
        from base.utils import normalize_process_number
        from processes.models import (
            DocumentTemplate, GeneratedDocument, Process,
        )

        processo = (request.POST.get('processo') or '').strip()
        escopo = (request.POST.get('escopo') or 'todos').strip().lower()
        if not processo:
            messages.error(request, 'Processo não informado.')
            return redirect('projudi:transito_julgado')

        resultado = TransitoJulgadoService(request.user).analisar(processo)
        if resultado.get('erro'):
            messages.error(request, resultado['erro'])
            return redirect('projudi:transito_julgado')

        transited = {'TRANSITADO', 'RENÚNCIA/DISPENSA'}
        partes = resultado.get('partes') or []

        if escopo == 'certidao_renuncia':
            parte_nome = (request.POST.get('parte_nome') or '').strip()
            parte = next(
                (p for p in partes if p.get('nome') == parte_nome),
                None,
            )
            if not parte:
                messages.error(request, 'Selecione a parte renunciante.')
                return redirect('projudi:transito_julgado')
            if parte.get('status') != 'RENÚNCIA/DISPENSA':
                messages.error(
                    request,
                    'A parte selecionada não está marcada como '
                    'renúncia/dispensa.'
                )
                return redirect('projudi:transito_julgado')

            from .certidao_layout import html_certidao_padrao
            from .documento_logo import logo_data_uri

            data_ren = parte.get('data_renuncia')
            if not hasattr(data_ren, 'strftime'):
                data_ren = datetime.now().date()
            intro = (
                'Certifico para os devidos fins que a parte '
                f'{parte["nome"]} renunciou ao prazo de recurso no '
                f'Processo n° {resultado["processo"]}, em '
                f'{data_ren:%d/%m/%Y}, conforme registro nos autos.'
            )
            detalhes = (
                '<div style="font-size:10pt;font-family:Courier New,monospace;'
                'margin:22px 0 30px;line-height:1.8;">'
                f'<strong>PARTE:</strong> {escape(parte["nome"])}<br>'
                f'<strong>DATA DA RENÚNCIA:</strong> '
                f'{data_ren:%d/%m/%Y}<br>'
                '<strong>ASSINATURA DA PARTE:</strong> '
                '________________________________________'
                '</div>'
            )
            servidor = (
                getattr(request.user, 'full_name', '')
                or getattr(request.user, 'get_full_name', lambda: '')()
                or getattr(request.user, 'email', '')
            ).lower()
            html = html_certidao_padrao(
                intro,
                titulo='CERTIDÃO DE RENÚNCIA AO PRAZO RECURSAL',
                detalhes=detalhes,
            )
            html = Template(html).render(Context({
                'processo': resultado['processo'],
                'data': datetime.now().strftime('%d/%m/%Y'),
                'servidor': servidor,
                'servidor_cargo': ASSINANTES.get(
                    ASSINANTE_PADRAO,
                    ('', 'Servidor(a) de Secretaria'),
                )[1],
                'logo_data_uri': logo_data_uri(),
            }))

            numero = normalize_process_number(processo).zfill(20)
            proc = (
                Process.objects.filter(number_normalized=numero).first()
                or Process.objects.filter(number=processo).first()
            )
            if proc is None:
                proc = Process.objects.create(
                    number=resultado['processo'],
                    number_normalized=numero,
                    tenant=getattr(request.user, 'tenant', None),
                    status='analyzing',
                    projudi_url=resultado.get('url') or '',
                )
            template_salvar = (
                DocumentTemplate.objects.filter(
                    name__icontains='Renúncia',
                    template_type='certidao',
                    active=True,
                ).order_by('-id').first()
                or DocumentTemplate.objects.filter(
                    name='Certidão de Prazo', active=True).first()
            )
            seq = GeneratedDocument.proximo_numero(template_salvar)
            doc = GeneratedDocument.objects.create(
                tenant=getattr(request.user, 'tenant', None),
                process=proc,
                template=template_salvar,
                sequential_number=seq,
                year=datetime.now().year,
                recipient_name=(
                    'Movimentação: Certidão de Renúncia ao Prazo Recursal'
                ),
                html_content=html,
            )
            try:
                from .certidao_registro_service import registrar_documento
                registrar_documento(
                    request.user, doc,
                    tipo_prazo='renuncia_prazo',
                    origem='movimentacao',
                    parte=parte['nome'],
                    status='gerada',
                    prazo_info={
                        'renuncia': {
                            'parte': parte['nome'],
                            'data': str(data_ren),
                        },
                    },
                    servidor=servidor,
                    servidor_cargo=ASSINANTES.get(
                        ASSINANTE_PADRAO,
                        ('', 'Servidor(a) de Secretaria'),
                    )[1],
                )
            except Exception:
                pass
            messages.success(
                request,
                f'✅ Certidão de renúncia #{doc.id} gerada. '
                'Confira a prévia e escolha juntar, localizador, '
                'contadoria ou conclusão.'
            )
            return redirect('projudi:certidao_peticao_preview', pk=doc.id)

        autores = [
            p for p in partes
            if 'PROMOVENTE' in (p.get('papel') or '').upper()
            or 'AUTOR' in (p.get('papel') or '').upper()
            or 'EXEQUENTE' in (p.get('papel') or '').upper()
        ]
        res = [
            p for p in partes
            if 'PROMOVIDO' in (p.get('papel') or '').upper()
            or 'REU' in (p.get('papel') or '').upper()
            or 'EXECUTADO' in (p.get('papel') or '').upper()
        ]
        selecionadas = request.POST.getlist('partes')
        if selecionadas:
            nomes = {str(n).strip() for n in selecionadas if str(n).strip()}
            alvo = [
                p for p in partes
                if str(p.get('nome') or '').strip() in nomes
            ]
            if not alvo:
                messages.error(
                    request,
                    'Selecione pelo menos uma parte elegível.'
                )
                return redirect('projudi:transito_julgado')
            if {p['nome'] for p in alvo} == {p['nome'] for p in autores}:
                escopo = 'autores'
                rotulo = 'partes autoras'
            elif {p['nome'] for p in alvo} == {p['nome'] for p in res}:
                escopo = 'res'
                rotulo = 'partes rés'
            elif len(alvo) == len(partes):
                escopo = 'todos'
                rotulo = 'todas as partes'
            else:
                escopo = 'selecionadas'
                rotulo = 'partes selecionadas'
        elif escopo == 'autores':
            alvo = autores
            rotulo = 'partes autoras'
        elif escopo == 'res':
            alvo = res
            rotulo = 'partes rés'
        else:
            alvo = partes
            rotulo = 'todas as partes'

        if not alvo:
            messages.error(request, 'Não há partes para gerar a certidão.')
            return redirect('projudi:transito_julgado')

        ocorrido = all(
            p.get('status') in transited for p in alvo
        )
        previsao = None
        pendentes = []
        if escopo == 'res':
            parte_relacao = 'PARTE(S) RÉ(S)'
        elif escopo == 'autores':
            parte_relacao = 'PARTE(S) AUTORA(S)'
        elif escopo == 'selecionadas':
            parte_relacao = 'PARTE(S) SELECIONADA(S)'
        else:
            parte_relacao = 'TODAS AS PARTES'
        nomes_alvo = ' / '.join(
            str(p.get('nome') or '').strip()
            for p in alvo if str(p.get('nome') or '').strip()
        )

        def _papel(p):
            return (
                str(p.get('papel') or p.get('tipo') or '').upper()
            )

        promoventes = ' / '.join(
            str(p.get('nome') or '').strip()
            for p in alvo
            if any(k in _papel(p) for k in (
                'PROMOVENTE', 'EXEQUENTE', 'AUTOR', 'AUTORA',
            ))
            and 'AUTOR DO FATO' not in _papel(p)
            and 'AUTORA DO FATO' not in _papel(p)
            and str(p.get('nome') or '').strip()
        )
        promovidos = ' / '.join(
            str(p.get('nome') or '').strip()
            for p in alvo
            if any(k in _papel(p) for k in (
                'PROMOVIDO', 'EXECUTADO', 'REU', 'RÉU',
            ))
            and str(p.get('nome') or '').strip()
        )
        outras_partes = ' / '.join(
            str(p.get('nome') or '').strip()
            for p in alvo
            if any(k in _papel(p) for k in (
                'AUTOR DO FATO', 'AUTORA DO FATO', 'VITIMA', 'VÍTIMA',
            ))
            and str(p.get('nome') or '').strip()
        )
        if ocorrido:
            intro = (
                'Certifico para os devidos fins o TRÂNSITO EM JULGADO do '
                f'Processo n° {resultado["processo"]}, EM RELAÇÃO ÀS '
                'PARTES INDICADAS NESTA CERTIDÃO, tendo em vista o decurso '
                'do prazo de 10 (dez) dias úteis, conforme as observações '
                'a seguir:'
            )
            titulo = 'CERTIDÃO DE TRÂNSITO EM JULGADO'
        else:
            pendentes = [
                p for p in alvo
                if p.get('status') not in transited
            ]
            datas = [
                p.get('decurso') for p in pendentes if p.get('decurso')
            ]
            previsao = max(datas) if datas else None
            intro = (
                'Certifico para os devidos fins que NÃO HOUVE O TRÂNSITO '
                f'EM JULGADO do Processo n° {resultado["processo"]}, '
                'EM RELAÇÃO ÀS PARTES INDICADAS NESTA CERTIDÃO, tendo em '
                'vista o decurso do prazo de 10 (dez) dias úteis, conforme '
                'as observações a seguir:'
            )
            if previsao:
                previsao_txt = (
                    previsao.strftime('%d/%m/%Y')
                    if hasattr(previsao, 'strftime') else str(previsao)
                )
                intro += (
                    ' A previsão do trânsito em julgado geral é '
                    f'{previsao_txt}, após o decurso do '
                    'prazo da última parte intimada.'
                )
            nomes_pendentes = ', '.join(
                str(p.get('nome') or '') for p in pendentes
            )
            if nomes_pendentes:
                intro += f' Partes pendentes: {nomes_pendentes}.'
            renunciadas = [
                p for p in alvo
                if p.get('status') == 'RENÚNCIA/DISPENSA'
            ]
            if renunciadas:
                nomes_ren = '; '.join(
                    str(p.get('nome') or '') for p in renunciadas)
                intro += (
                    ' Ressalte-se que há registro de renúncia ao prazo de '
                    f'recurso da parte: {nomes_ren}.'
                )
            titulo = 'CERTIDÃO DE PREVISÃO DE TRÂNSITO EM JULGADO'

        linhas = []
        for p in alvo:
            def _data(valor):
                return valor.strftime('%d/%m/%Y') if valor else ''
            linhas.append(
                '<tr>'
                f'<td>{escape(str(p.get("nome") or ""))}</td>'
                f'<td>{escape(str(p.get("status") or ""))}</td>'
                f'<td>{_data(p.get("data_intimacao"))}</td>'
                f'<td>{_data(p.get("ultimo_dia"))}</td>'
                f'<td>{_data(p.get("decurso"))}</td>'
                '</tr>'
            )
        detalhes = (
            '<table style="width:100%;border-collapse:collapse;'
            'font-size:8pt;font-family:Courier New,monospace;">'
            '<tr><th style="text-align:left">PARTE</th>'
            '<th style="text-align:left">STATUS</th>'
            '<th style="text-align:left">INTIMAÇÃO</th>'
            '<th style="text-align:left">ÚLTIMO DIA</th>'
            '<th style="text-align:left">TRÂNSITO</th></tr>'
            + ''.join(linhas) + '</table>'
        )
        observacao = intro + detalhes
        if escopo == 'todos':
            intro = intro.replace(
                'EM RELAÇÃO ÀS PARTES INDICADAS NESTA CERTIDÃO',
                'EM RELAÇÃO A TODAS AS PARTES',
            )
            intro_html = mark_safe(intro)
        else:
            intro = intro.replace(
                'EM RELAÇÃO ÀS PARTES INDICADAS NESTA CERTIDÃO',
                'APENAS EM RELAÇÃO ÀS PARTES INDICADAS NESTA CERTIDÃO',
            )
            intro_html = mark_safe(
                intro.replace(
                    'APENAS EM RELAÇÃO ÀS PARTES INDICADAS NESTA CERTIDÃO',
                    '<strong>APENAS EM RELAÇÃO ÀS PARTES INDICADAS NESTA '
                    'CERTIDÃO</strong>',
                )
            )

        template = (
            DocumentTemplate.objects.filter(
                name='Certidão de Trânsito em Julgado',
                template_type='certidao',
                active=True,
            ).first()
            or DocumentTemplate.objects.filter(
                name='Certidão de Tempestividade / Trânsito (DJEN)',
                template_type='certidao',
                active=True,
            ).first()
        )
        from .documento_logo import logo_data_uri
        from .certidao_layout import html_certidao_padrao
        servidor = (
            getattr(request.user, 'full_name', '')
            or getattr(request.user, 'get_full_name', lambda: '')()
            or getattr(request.user, 'email', '')
        ).lower()
        contexto = {
            'processo': resultado['processo'],
            'parte': rotulo,
            'titulo_certidao': titulo,
            'promoventes': promoventes,
            'promovidos': promovidos,
            'outras_partes': outras_partes,
            'intro': intro,
            'intro_html': intro_html,
            'detalhes': mark_safe(detalhes),
            'observacao_prazo': mark_safe(observacao),
            'data': datetime.now().strftime('%d/%m/%Y'),
            'servidor': servidor,
            'servidor_cargo': ASSINANTES.get(
                ASSINANTE_PADRAO,
                ('', 'Servidor(a) de Secretaria'),
            )[1],
            'logo_data_uri': logo_data_uri(),
        }
        if template:
            html = template.render(contexto)
        else:
            html = html_certidao_padrao(
                intro,
                titulo=titulo,
                detalhes=detalhes,
            )
            html = Template(html).render(Context(contexto))

        numero = normalize_process_number(processo).zfill(20)
        proc = Process.objects.filter(number_normalized=numero).first()
        if proc is None:
            proc = Process.objects.filter(number=processo).first()
        if proc is None:
            proc = Process.objects.create(
                number=resultado['processo'],
                number_normalized=numero,
                tenant=getattr(request.user, 'tenant', None),
                status='analyzing',
                projudi_url=resultado.get('url') or '',
            )
        template_salvar = template or DocumentTemplate.objects.filter(
            name='Certidão de Prazo', active=True).first()
        seq = GeneratedDocument.proximo_numero(template_salvar)
        doc = GeneratedDocument.objects.create(
            tenant=getattr(request.user, 'tenant', None),
            process=proc,
            template=template_salvar,
            sequential_number=seq,
            year=datetime.now().year,
            recipient_name=f'Movimentação: {titulo}',
            html_content=html,
        )
        try:
            from .certidao_registro_service import registrar_documento
            registrar_documento(
                request.user, doc,
                tipo_prazo='transito_julgado',
                origem='movimentacao',
                parte=rotulo,
                status='gerada',
                evento_despacho=(resultado.get('sentenca') or {}).get(
                    'evento', ''),
                prazo_info={
                    'transito': _json_serializavel(alvo),
                    **(
                        {'previsao': str(previsao)}
                        if previsao else {}
                    ),
                },
                servidor=servidor,
                servidor_cargo=ASSINANTES.get(
                    ASSINANTE_PADRAO,
                    ('', 'Servidor(a) de Secretaria'),
                )[1],
            )
        except Exception:
            pass
        messages.success(
            request,
            f'✅ Certidão de trânsito #{doc.id} gerada. '
            'Confira a prévia e escolha juntar, localizador, '
            'contadoria ou conclusão.'
        )
        return redirect('projudi:certidao_peticao_preview', pk=doc.id)
