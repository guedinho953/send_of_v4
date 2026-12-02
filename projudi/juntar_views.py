"""Plano e execução de juntada/intimação da certidão."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, render
from django.views import View

from projudi.acoes_agendadas import agendar_pos_intimacao
from projudi.juntar_service import (
    executar_contadoria, executar_conclusao, executar_intimacao,
    executar_juntada, executar_juntada_e_intimacao, montar_plano,
)
from projudi.models import PrazoDjenRecord

CONCLUSAO_OPCOES = [
    ('1', 'Despacho'),
    ('2', 'Decisão'),
    ('3', 'Sentença'),
    ('5', 'Decisão Urgente'),
    ('17', 'Embargos de Declaração'),
    ('18', 'Embargos de Execução'),
    ('19', 'Sentença Extintiva'),
    ('22', 'Exceção de Pré-executividade'),
]
LOCALIZADORES = [
    ('22614', 'Bacenjud / SISBAJUD'),
    ('11916', 'Renajud'),
]
JUIZ_CONCLUSAO_PADRAO = '41201'
JUIZES_CONCLUSAO = [
    ('41201', 'MARTINHO FERRAZ DA NOBREGA JUNIOR'),
    ('bsaraiva', 'BALTAZAR MIRANDA SARAIVA'),
    ('juiz.plantonista', 'JUIZ DESIGNADO'),
    ('37470', 'LEANDRO FERREIRA DE MORAES'),
    ('pachenaud', 'PAULO ALBERTO NUNES CHENAUD'),
    ('7946', 'PAULO EDUARDO DE MENEZES MOREIRA'),
    ('24575', 'REGINALDO COELHO CAVALCANTE'),
]


class CertidaoJuntarIntimarView(LoginRequiredMixin, View):
    template_name = 'projudi/certidao_juntar_intimar.html'

    @staticmethod
    def _alvo_intimacao(registro, plano):
        if registro.tipo_prazo == 'inominado':
            if plano.get('situacao') == 'intempestivo':
                return 'o recorrente (ciência da intempestividade)'
            if plano.get('situacao') == 'preparo_irregular':
                return 'o(s) recorrente(s) irregular(es) (preparo em 48h)'
            return 'o recorrido (contrarrazões)'
        if registro.tipo_prazo == 'certidao_credito':
            return 'o(a) exequente/promovente (ciência da certidão de crédito)'
        return 'o(a) embargado(a)'

    def _contexto(self, registro, plano, **extra):
        acoes = [
            ('simular', 'Simular plano'),
            ('so_certificar', 'Só certificar (não juntar)'),
        ]
        if plano.get('pode_juntar', True) or plano.get('ja_juntada'):
            acoes.append(('juntar', 'Juntar certidão'))
            acoes.extend([
                ('juntar_contadoria', 'Juntar + contadoria'),
                ('juntar_conclusao', 'Juntar + conclusão'),
                ('juntar_localizador', 'Juntar + localizador'),
            ])
        if plano.get(
                'pode_juntar_intimar',
                plano.get('pode_intimar') and not plano.get('ja_juntada')):
            acoes.append(('juntar_intimar', 'Juntar + intimar'))
        elif plano.get('pode_intimar') and plano.get('ja_juntada'):
            acoes.append(('intimar', 'Apenas intimar'))
        embargos = registro.tipo_prazo == 'impugnacao_embargos_execucao'
        credito = registro.tipo_prazo == 'certidao_credito'
        fluxo = registro.acoes_fluxo or []
        if 'intimar' in fluxo and plano.get('pode_intimar'):
            acao_padrao = (
                'intimar' if plano.get('ja_juntada')
                else 'juntar_intimar')
        elif 'juntar' in fluxo and plano.get('pode_juntar', True):
            acao_padrao = 'juntar'
        else:
            acao_padrao = 'simular'
        context = {
            'registro': registro,
            'plano': plano,
            'acoes': acoes,
            'polos': [
                ('autores', 'Embargado(a) / Exequente'
                 if embargos else (
                     'Exequente/Promovente' if credito
                     else 'Autoras/Autores')),
                ('res', 'Embargante / Executado(a)'
                 if embargos else (
                     'Executado(a)' if credito else 'Réus/Rés')),
            ],
            'prazos': (
                [('15', '15 dias úteis')]
                if embargos else [
                    ('5', '5 dias úteis'),
                    ('10', '10 dias úteis'),
                    ('15', '15 dias úteis'),
                ]
            ),
            'processo_url': plano.get('processo_url', ''),
            'localizadores': LOCALIZADORES,
            'tipo_localizador': plano.get('tipo_localizador', ''),
            'polo': plano.get('polo', ''),
            'prazo': plano.get('prazo', '10'),
            'fazer_conclusao': plano.get(
                'fazer_conclusao', 'conclusao' in fluxo),
            'agendar_localizador': plano.get(
                'agendar_localizador', 'localizador' in fluxo),
            'agendar_contadoria': plano.get(
                'agendar_contadoria', 'contadoria' in fluxo),
            'enviar_mp': plano.get('enviar_mp', 'mp' in fluxo),
            'forcar_rejuntada': plano.get('forcar_rejuntada', False),
            'tipo_conclusao': plano.get('tipo_conclusao', '18'),
            'conclusao_opcoes': CONCLUSAO_OPCOES,
            'juiz_conclusao': plano.get(
                'juiz_conclusao', JUIZ_CONCLUSAO_PADRAO),
            'juizes_conclusao': JUIZES_CONCLUSAO,
            'acao': acao_padrao,
        }
        context.update(extra)
        return context

    def get(self, request, pk):
        registro = get_object_or_404(PrazoDjenRecord, pk=pk)
        plano = montar_plano(registro, request.user)
        return render(
            request, self.template_name, self._contexto(registro, plano))

    def post(self, request, pk):
        registro = get_object_or_404(PrazoDjenRecord, pk=pk)
        acao = (request.POST.get('acao') or 'simular').strip()
        processo_url = (request.POST.get('processo_url') or '').strip()
        polo = (request.POST.get('polo') or '').strip()
        prazo = (request.POST.get('prazo') or '').strip()
        confirmo = request.POST.get('confirmo') == 'on'
        forcar_rejuntada = (
            request.POST.get('forcar_rejuntada') == 'on')
        fazer_conclusao = request.POST.get('fazer_conclusao') == 'on'
        agendar_localizador = (
            request.POST.get('agendar_localizador') == 'on'
            and registro.tipo_prazo == 'impugnacao_embargos_execucao'
        )
        agendar_contadoria = (
            request.POST.get('agendar_contadoria') == 'on'
            and registro.tipo_prazo in (
                'impugnacao_embargos_execucao', 'certidao_credito')
        )
        enviar_mp = request.POST.get('enviar_mp') == 'on'
        tipo_localizador = (
            request.POST.get('tipo_localizador') or '').strip()
        localizador = (request.POST.get('localizador') or '').strip()
        tipo_conclusao = (
            request.POST.get('tipo_conclusao') or '18').strip()
        juiz_conclusao = (
            request.POST.get('juiz_conclusao')
            or JUIZ_CONCLUSAO_PADRAO).strip()

        plano = montar_plano(
            registro,
            request.user,
            processo_url=processo_url,
            polo=polo,
            prazo=prazo,
        )
        plano['fazer_conclusao'] = fazer_conclusao
        plano['forcar_rejuntada'] = forcar_rejuntada
        plano['tipo_conclusao'] = tipo_conclusao
        plano['juiz_conclusao'] = juiz_conclusao
        if tipo_localizador:
            plano['tipo_localizador'] = tipo_localizador
        if localizador:
            plano['localizador'] = localizador
        plano['agendar_localizador'] = agendar_localizador
        plano['agendar_contadoria'] = agendar_contadoria
        plano['enviar_mp'] = enviar_mp
        # Só aplica localizador na ação explícita Juntar + localizador.
        # Na juntada simples, o localizador existente não pode fazer o
        # sistema pular a juntada da certidão.
        plano['aplicar_localizador'] = (acao == 'juntar_localizador')

        if acao in ('intimar', 'juntar_intimar') and not plano.get('polo'):
            messages.error(
                request,
                'Não foi possível identificar o polo da intimação. '
                'Selecione se o recorrido está em Autoras/Autores ou '
                'Réus/Rés antes de executar.')
            return render(
                request,
                self.template_name,
                self._contexto(
                    registro, plano, acao=acao,
                    processo_url=processo_url, polo=polo, prazo=prazo),
            )

        if acao == 'simular':
            messages.info(
                request,
                'Simulação gerada. Nada foi enviado ao Projudi.',
            )
            return render(
                request,
                self.template_name,
                self._contexto(
                    registro, plano, acao=acao,
                    processo_url=processo_url, polo=polo, prazo=prazo),
            )

        if acao == 'so_certificar':
            messages.info(
                request,
                'Certidão mantida apenas no controle interno. '
                'Nada foi enviado ao Projudi.',
            )
            return render(
                request,
                self.template_name,
                self._contexto(
                    registro, plano, acao=acao,
                    processo_url=processo_url, polo=polo, prazo=prazo),
            )

        if acao == 'juntar_localizador' and not (
                plano.get('tipo_localizador') or plano.get('localizador')):
            messages.error(
                request,
                'Escolha o localizador (Bacenjud/SISBAJUD ou Renajud) '
                'antes de executar Juntar + localizador.',
            )
            return render(
                request,
                self.template_name,
                self._contexto(
                    registro, plano, acao=acao,
                    processo_url=processo_url, polo=polo, prazo=prazo),
            )

        if not confirmo:
            messages.warning(
                request,
                'Marque a confirmação para executar. Nada foi enviado.',
            )
            return render(
                request,
                self.template_name,
                self._contexto(
                    registro, plano, acao=acao,
                    processo_url=processo_url, polo=polo, prazo=prazo),
            )

        if acao in (
                'juntar_localizador', 'juntar_contadoria',
                'juntar_conclusao'):
            if plano.get('ja_juntada') and not forcar_rejuntada:
                messages.info(
                    request,
                    f'Certidão já juntada (movimentação '
                    f'#{plano.get("movimentacao_id")}). Marque '
                    '"Juntar novamente" para repetir.',
                )
                return render(
                    request,
                    self.template_name,
                    self._contexto(
                        registro, plano, acao=acao,
                        processo_url=processo_url, polo=polo, prazo=prazo),
                )
            if plano.get('erros'):
                messages.error(request, '; '.join(plano['erros']))
                return render(
                    request,
                    self.template_name,
                    self._contexto(
                        registro, plano, acao=acao,
                        processo_url=processo_url, polo=polo, prazo=prazo),
                )

            try:
                ok, record = executar_juntada(
                    registro, request.user, plano=plano,
                    enviar_contador=(acao == 'juntar_contadoria'))
            except Exception as exc:
                messages.error(
                    request, f'Erro ao juntar a certidão: {exc}')
                return render(
                    request,
                    self.template_name,
                    self._contexto(
                        registro, plano, acao=acao,
                        processo_url=processo_url, polo=polo, prazo=prazo),
                )

            if not ok:
                messages.error(
                    request,
                    'A juntada não foi confirmada. Confira a movimentação '
                    f'#{record.id} e os logs.',
                )
            elif acao == 'juntar_localizador':
                if not (plano.get('tipo_localizador')
                        or plano.get('localizador')):
                    messages.warning(
                        request,
                        'A certidão foi juntada, mas não há localizador '
                        'definido para aplicar.',
                    )
                else:
                    messages.success(
                        request,
                        '✅ Certidão juntada com localizador no Projudi '
                        f'(movimentação #{record.id}).',
                    )
            elif acao == 'juntar_contadoria':
                messages.success(
                    request,
                    '✅ Certidão juntada e autos remetidos à contadoria '
                    f'na mesma movimentação (#{record.id}).',
                )
            elif acao == 'juntar_conclusao':
                try:
                    extra_ok, extra_rec = executar_conclusao(
                        registro, request.user, plano,
                        tipo_conclusao=tipo_conclusao,
                        juiz_conclusao=juiz_conclusao)
                except Exception as exc:
                    messages.warning(
                        request,
                        'A certidão foi juntada, mas a conclusão falhou: '
                        f'{exc}',
                    )
                else:
                    if extra_ok:
                        messages.success(
                            request,
                            '✅ Certidão juntada e conclusão ao Juiz '
                            f'registrada (movimentação #{extra_rec.id}).',
                        )
                    else:
                        messages.warning(
                            request,
                            'A certidão foi juntada, mas a conclusão não '
                            'foi confirmada.',
                        )

            novo_plano = montar_plano(
                registro,
                request.user,
                processo_url=processo_url,
                polo=polo,
                prazo=prazo,
            )
            return render(
                request,
                self.template_name,
                self._contexto(
                    registro, novo_plano, acao=acao,
                    processo_url=processo_url, polo=polo, prazo=prazo),
            )

        if acao == 'intimar':
            if not plano.get('pode_intimar'):
                messages.error(
                    request,
                    'A intimação só é feita quando a situação da '
                    'certidão permite: embargos TEMPESTIVOS ou recurso '
                    'inominado com preparo/gratuidade (recorrido para '
                    'contrarrazões) ou preparo irregular (recorrente para '
                    'complementar em 48h).',
                )
            elif not plano.get('ja_juntada'):
                messages.error(
                    request,
                    'A certidão ainda não foi juntada. Use '
                    '"Juntar + intimar" para juntar e intimar na mesma '
                    'ação.',
                )
            elif plano.get('erros'):
                messages.error(request, '; '.join(plano['erros']))
            else:
                ok_int, erro_int = executar_intimacao(
                    registro, request.user, plano)
                alvo = self._alvo_intimacao(registro, plano)
                if ok_int:
                    messages.success(
                        request,
                        f'✅ {alvo.capitalize()} intimado(a) no Projudi. '
                        'A certidão já estava juntada.',
                    )
                else:
                    messages.warning(
                        request,
                        f'A intimação de {alvo} não foi confirmada. '
                        f'Confira o Projudi e os logs. {erro_int}',
                    )
            return render(
                request,
                self.template_name,
                self._contexto(
                    registro, plano, acao=acao,
                    processo_url=processo_url, polo=polo, prazo=prazo),
            )

        if acao == 'juntar_intimar':
            if not plano.get('pode_intimar'):
                messages.error(
                    request,
                    'A intimação só é feita quando a certidão ainda não '
                    'foi juntada e a situação permite: embargos '
                    'TEMPESTIVOS ou recurso inominado com preparo/'
                    'gratuidade (intimação do recorrido para '
                    'contrarrazões) ou preparo irregular (recorrente '
                    'para complementar em 48h).',
                )
                return render(
                    request,
                    self.template_name,
                    self._contexto(
                        registro, plano, acao=acao,
                        processo_url=processo_url, polo=polo, prazo=prazo),
                )
            if plano.get('erros'):
                messages.error(request, '; '.join(plano['erros']))
                return render(
                    request,
                    self.template_name,
                    self._contexto(
                        registro, plano, acao=acao,
                        processo_url=processo_url, polo=polo, prazo=prazo),
                )

            try:
                ok, record, intimacao_ok, erro_intimacao = (
                    executar_juntada_e_intimacao(
                        registro, request.user, plano=plano))
            except Exception as exc:
                messages.error(
                    request, f'Erro ao juntar/intimar a certidão: {exc}')
                return render(
                    request,
                    self.template_name,
                    self._contexto(
                        registro, plano, acao=acao,
                        processo_url=processo_url, polo=polo, prazo=prazo),
                )

            alvo_intimacao = self._alvo_intimacao(registro, plano)

            if ok and intimacao_ok:
                messages.success(
                    request,
                    f'✅ Certidão juntada e {alvo_intimacao} intimado(a) '
                    f'no Projudi (movimentação #{record.id}).',
                )
            elif ok:
                messages.warning(
                    request,
                    'A certidão foi juntada, mas a intimação de '
                    f'{alvo_intimacao} não foi confirmada. Confira o '
                    f'Projudi e os logs. {erro_intimacao}',
                )
            else:
                messages.error(
                    request,
                    'A juntada não foi confirmada. Confira a movimentação '
                    f'#{getattr(record, "id", "?")} e os logs.',
                )

            if ok and intimacao_ok:
                tipos = []
                if agendar_localizador:
                    if (plano.get('tipo_localizador')
                            or plano.get('localizador')):
                        tipos.append('localizador')
                    else:
                        messages.warning(
                            request,
                            'O localizador não foi agendado porque não há '
                            'código de localizador definido na RAG.',
                        )
                if agendar_contadoria:
                    tipos.append('contadoria')
                if fazer_conclusao:
                    tipos.append('conclusao')
                if tipos:
                    try:
                        data_ag, acoes = agendar_pos_intimacao(
                            registro,
                            request.user,
                            tipos,
                            tipo_localizador=plano.get(
                                'tipo_localizador') or '',
                            localizador=plano.get('localizador') or '',
                            tipo_conclusao=tipo_conclusao,
                            juiz_conclusao=juiz_conclusao,
                        )
                    except Exception as exc:
                        messages.warning(
                            request,
                            'A juntada/intimação foi feita, mas não foi '
                            f'possível agendar as ações: {exc}',
                        )
                    else:
                        messages.success(
                            request,
                            f'📅 {len(acoes)} ação(ões) agendada(s) para '
                            f'{data_ag.strftime("%d/%m/%Y")}: '
                            + ', '.join(
                                a.get_tipo_display() for a in acoes) + '.',
                        )

            novo_plano = montar_plano(
                registro,
                request.user,
                processo_url=processo_url,
                polo=polo,
                prazo=prazo,
            )
            novo_plano['fazer_conclusao'] = fazer_conclusao
            novo_plano['tipo_conclusao'] = tipo_conclusao
            novo_plano['juiz_conclusao'] = juiz_conclusao
            return render(
                request,
                self.template_name,
                self._contexto(
                    registro, novo_plano, acao=acao,
                    processo_url=processo_url, polo=polo, prazo=prazo),
            )

        if acao == 'juntar':
            if plano.get('ja_juntada') and not forcar_rejuntada:
                messages.info(
                    request,
                    f'Certidão já juntada (movimentação '
                    f'#{plano.get("movimentacao_id")}). '
                    'Marque "Juntar novamente" para repetir.',
                )
                return render(
                    request,
                    self.template_name,
                    self._contexto(
                        registro, plano, acao=acao,
                        processo_url=processo_url, polo=polo, prazo=prazo),
                )
            if plano.get('erros'):
                messages.error(request, '; '.join(plano['erros']))
                return render(
                    request,
                    self.template_name,
                    self._contexto(
                        registro, plano, acao=acao,
                        processo_url=processo_url, polo=polo, prazo=prazo),
                )
            try:
                ok, record = executar_juntada(
                    registro, request.user, plano=plano,
                    enviar_contador=(acao == 'juntar_contadoria'))
            except Exception as exc:
                messages.error(
                    request, f'Erro ao juntar a certidão: {exc}')
                return render(
                    request,
                    self.template_name,
                    self._contexto(
                        registro, plano, acao=acao,
                        processo_url=processo_url, polo=polo, prazo=prazo),
                )

            if ok:
                messages.success(
                    request,
                    f'✅ Juntada concluída no Projudi '
                    f'(movimentação #{record.id}).',
                )
                if (agendar_localizador or agendar_contadoria
                        or fazer_conclusao):
                    messages.info(
                        request,
                        'As ações pós-prazo só são agendadas na ação '
                        '"Juntar + intimar".',
                    )
            else:
                messages.error(
                    request,
                    f'A juntada não foi confirmada. Confira a movimentação '
                    f'#{record.id} e os logs.',
                )

            novo_plano = montar_plano(
                registro,
                request.user,
                processo_url=processo_url,
                polo=polo,
                prazo=prazo,
            )
            novo_plano['fazer_conclusao'] = fazer_conclusao
            novo_plano['tipo_conclusao'] = tipo_conclusao
            novo_plano['juiz_conclusao'] = juiz_conclusao
            return render(
                request,
                self.template_name,
                self._contexto(
                    registro, novo_plano, acao=acao,
                    processo_url=processo_url, polo=polo, prazo=prazo),
            )

        messages.info(request, 'Ação não reconhecida. Nada foi enviado.')
        return render(
            request,
            self.template_name,
            self._contexto(
                registro, plano, acao='simular',
                processo_url=processo_url, polo=polo, prazo=prazo),
        )
