"""Prévia e criação da movimentação 848 — Trânsito em Julgado."""
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.views import View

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

        if escopo == 'autores':
            alvo = [
                p for p in partes
                if 'PROMOVENTE' in (p.get('papel') or '').upper()
                or 'AUTOR' in (p.get('papel') or '').upper()
            ]
            rotulo = 'partes autoras'
        elif escopo == 'res':
            alvo = [
                p for p in partes
                if 'PROMOVIDO' in (p.get('papel') or '').upper()
                or 'REU' in (p.get('papel') or '').upper()
            ]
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
        if ocorrido:
            intro = (
                'Certifico para os devidos fins o Trânsito em Julgado do '
                f'Processo n° {resultado["processo"]}, tendo em vista o '
                'decurso do prazo de 10 (dez) dias úteis para '
                f'{rotulo}, conforme as observações a seguir:'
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
                'Certifico para os devidos fins que o Trânsito em Julgado '
                f'do Processo n° {resultado["processo"]}, para {rotulo}, '
                'ainda NÃO OCORREU, tendo em vista o decurso do prazo de '
                '10 (dez) dias úteis, conforme as observações a seguir:'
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

        template = (
            DocumentTemplate.objects.filter(
                name__icontains='Tempestividade / Trânsito',
                template_type='certidao',
                active=True,
            ).order_by('-id').first()
            or DocumentTemplate.objects.filter(
                name__icontains='Trânsito',
                template_type='certidao',
                active=True,
            ).order_by('-id').first()
        )
        from .documento_logo import logo_data_uri
        from .certidao_layout import html_certidao_padrao
        servidor = (
            getattr(request.user, 'full_name', '')
            or getattr(request.user, 'get_full_name', lambda: '')()
            or getattr(request.user, 'email', '')
        )
        contexto = {
            'processo': resultado['processo'],
            'parte': rotulo,
            'observacao_prazo': mark_safe(observacao),
            'data': datetime.now().strftime('%d/%m/%Y'),
            'servidor': servidor,
            'servidor_cargo': 'Servidor(a) de Secretaria',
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
                servidor_cargo='Servidor(a) de Secretaria',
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
