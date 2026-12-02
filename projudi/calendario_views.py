"""Calendário forense: feriados, suspensões e dias úteis."""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta

from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse
from django.views import View
from django.views.generic import TemplateView


MESES = [
    'Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho',
    'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro',
]


def _eventos_do_mes(tenant, ano: int, mes: int):
    """Retorna {date: [{'texto', 'tipo'}, ...]} para o mês."""
    from projudi.models import Feriado, SuspensaoPrazo

    feriados = Feriado.objects.filter(is_active=True)
    suspensoes = SuspensaoPrazo.objects.filter(is_active=True)
    if tenant:
        feriados = feriados.filter(tenant=tenant)
        suspensoes = suspensoes.filter(tenant=tenant)

    eventos = {}

    def adicionar(dia, texto, tipo, objeto_id=None):
        if dia.year == ano and dia.month == mes:
            eventos.setdefault(dia, []).append({
                'texto': texto,
                'tipo': tipo,
                'id': objeto_id,
            })

    for feriado in feriados:
        if feriado.tipo == 'fixo':
            if feriado.mes == mes and feriado.dia:
                try:
                    adicionar(
                        date(ano, mes, feriado.dia),
                        feriado.nome,
                        'feriado',
                        feriado.id,
                    )
                except ValueError:
                    continue
        elif feriado.data:
            adicionar(
                feriado.data, feriado.nome, 'feriado', feriado.id)

    for suspensao in suspensoes:
        if not suspensao.data_inicio or not suspensao.data_fim:
            continue
        dia = max(suspensao.data_inicio, date(ano, mes, 1))
        fim = min(
            suspensao.data_fim,
            date(ano, mes, calendar.monthrange(ano, mes)[1]),
        )
        while dia <= fim:
            adicionar(dia, suspensao.nome, 'suspensao', suspensao.id)
            dia += timedelta(days=1)
    return eventos


class CalendarioForenseView(LoginRequiredMixin, TemplateView):
    template_name = 'projudi/calendario_forense.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from projudi.models import Feriado, SuspensaoPrazo

        hoje = date.today()
        try:
            ano = int(self.request.GET.get('ano') or hoje.year)
            mes = int(self.request.GET.get('mes') or hoje.month)
        except (TypeError, ValueError):
            ano, mes = hoje.year, hoje.month
        if not 1 <= mes <= 12:
            mes = hoje.month
        if not 1900 <= ano <= 2200:
            ano = hoje.year

        tenant = getattr(self.request.user, 'tenant', None)
        feriados = Feriado.objects.filter(is_active=True)
        suspensoes = SuspensaoPrazo.objects.filter(is_active=True)
        if tenant:
            feriados = feriados.filter(tenant=tenant)
            suspensoes = suspensoes.filter(tenant=tenant)

        eventos = {}

        def adicionar(dia, texto, tipo):
            if dia.year == ano and dia.month == mes:
                eventos.setdefault(dia, []).append({
                    'texto': texto,
                    'tipo': tipo,
                })

        for feriado in feriados:
            if feriado.tipo == 'fixo':
                if feriado.mes == mes and feriado.dia:
                    try:
                        dia = date(ano, mes, feriado.dia)
                    except ValueError:
                        continue
                    adicionar(
                        dia, feriado.nome, 'feriado')
            elif feriado.data:
                adicionar(feriado.data, feriado.nome, 'feriado')

        for suspensao in suspensoes:
            if not suspensao.data_inicio or not suspensao.data_fim:
                continue
            dia = max(suspensao.data_inicio, date(ano, mes, 1))
            fim = min(suspensao.data_fim, date(
                ano, mes, calendar.monthrange(ano, mes)[1]))
            while dia <= fim:
                adicionar(dia, suspensao.nome, 'suspensao')
                dia += timedelta(days=1)

        cal = calendar.Calendar(firstweekday=6)
        semanas = []
        for semana in cal.monthdatescalendar(ano, mes):
            celulas = []
            for dia in semana:
                eventos_dia = eventos.get(dia, [])
                celulas.append({
                    'data': dia,
                    'numero': dia.day,
                    'no_mes': dia.month == mes,
                    'fim_semana': dia.weekday() >= 5,
                    'hoje': dia == hoje,
                    'feriado': any(
                        e['tipo'] == 'feriado' for e in eventos_dia),
                    'suspensao': any(
                        e['tipo'] == 'suspensao' for e in eventos_dia),
                    'eventos': eventos_dia,
                })
            semanas.append(celulas)

        primeiro = date(ano, mes, 1)
        anterior = primeiro - timedelta(days=1)
        proximo = date(
            ano + (1 if mes == 12 else 0),
            1 if mes == 12 else mes + 1,
            1,
        )

        eventos_mes = []
        for dia in sorted(eventos):
            for ev in eventos[dia]:
                eventos_mes.append({
                    'data': dia,
                    'texto': ev['texto'],
                    'tipo': ev['tipo'],
                })

        context.update({
            'ano': ano,
            'mes': mes,
            'mes_nome': MESES[mes - 1],
            'semanas': semanas,
            'hoje': hoje,
            'eventos_mes': eventos_mes,
            'ano_anterior': anterior.year,
            'mes_anterior': anterior.month,
            'ano_proximo': proximo.year,
            'mes_proximo': proximo.month,
            'dias_uteis': sum(
                1 for d in calendar.Calendar().itermonthdates(ano, mes)
                if d.month == mes
                and d.weekday() < 5
                and d not in eventos
            ),
        })
        return context


class CalendarioDadosView(LoginRequiredMixin, View):
    """Dados do calendário para o modal da fila de movimentações."""

    def get(self, request):
        hoje = date.today()
        try:
            ano = int(request.GET.get('ano') or hoje.year)
            mes = int(request.GET.get('mes') or hoje.month)
        except (TypeError, ValueError):
            ano, mes = hoje.year, hoje.month
        mes = max(1, min(12, mes))
        ano = max(1900, min(2200, ano))
        tenant = getattr(request.user, 'tenant', None)
        eventos = _eventos_do_mes(tenant, ano, mes)
        dias = {}
        for dia, lista in eventos.items():
            dias[dia.isoformat()] = {
                'feriado': any(e['tipo'] == 'feriado' for e in lista),
                'suspensao': any(e['tipo'] == 'suspensao' for e in lista),
                'eventos': lista,
            }
        return JsonResponse({
            'ano': ano,
            'mes': mes,
            'hoje': hoje.isoformat(),
            'dias': dias,
        })


class CalcularPrazoView(LoginRequiredMixin, View):
    """Calculadora de prazo usada pelo modal da fila."""

    def post(self, request):
        from projudi.prazo_service import PrazoService

        def _data(valor):
            for formato in ('%Y-%m-%d', '%d/%m/%Y'):
                try:
                    return datetime.strptime(valor, formato).date()
                except (TypeError, ValueError):
                    continue
            return None

        inicio = _data((request.POST.get('data_inicio') or '').strip())
        if inicio is None:
            return JsonResponse(
                {'erro': 'Informe a data de início.'}, status=400)
        try:
            dias = int(request.POST.get('dias') or 0)
        except (TypeError, ValueError):
            dias = 0
        if dias <= 0 or dias > 3650:
            return JsonResponse(
                {'erro': 'Informe um prazo entre 1 e 3650 dias.'},
                status=400,
            )
        modo = (request.POST.get('modo') or 'uteis').strip().lower()
        if modo not in ('uteis', 'corridos', 'decadencial'):
            modo = 'uteis'
        djen = request.POST.get('djen') in ('1', 'true', 'on', 'sim')
        tenant = getattr(request.user, 'tenant', None)
        try:
            if tenant is not None:
                svc = PrazoService.from_db(
                    tenant=tenant,
                    anos=list(range(inicio.year, inicio.year + 3)),
                )
            else:
                svc = PrazoService()
            resultado = svc.contar_prazo(
                inicio, dias, modo=modo, djen=djen)
        except Exception as exc:
            return JsonResponse(
                {'erro': f'Não foi possível calcular: {exc}'}, status=400)
        return JsonResponse({
            'ultimo_dia': resultado.ultimo_dia.isoformat(),
            'data_decurso': resultado.data_decurso.isoformat(),
            'relatorio': resultado.relatorio(),
        })


class MarcarDiaView(LoginRequiredMixin, View):
    """Marca um dia como feriado/sem expediente ou suspensão de prazo."""

    def post(self, request):
        from accounts.models import Tenant
        from projudi.models import Feriado, SuspensaoPrazo

        def _data(valor):
            for formato in ('%Y-%m-%d', '%d/%m/%Y'):
                try:
                    return datetime.strptime(valor, formato).date()
                except (TypeError, ValueError):
                    continue
            return None

        dia = _data((request.POST.get('data') or '').strip())
        fim = _data((request.POST.get('data_fim') or '').strip()) or dia
        if dia is None:
            return JsonResponse({'erro': 'Informe o dia.'}, status=400)
        if fim < dia:
            return JsonResponse(
                {'erro': 'A data final não pode ser anterior à inicial.'},
                status=400,
            )
        tenant = getattr(request.user, 'tenant', None)
        if tenant is None:
            tenant = Tenant.objects.first()
        if tenant is None:
            return JsonResponse(
                {'erro': 'Nenhum tenant cadastrado.'}, status=400)
        tipo = (request.POST.get('tipo') or 'feriado').strip().lower()
        nome = (request.POST.get('nome') or '').strip()
        observacao = (request.POST.get('observacao') or '').strip()
        if tipo == 'suspensao':
            nome = nome or 'Suspensão de prazo'
            obj = SuspensaoPrazo.objects.create(
                tenant=tenant,
                nome=nome[:120],
                tipo='outro',
                escopo='nacional',
                data_inicio=dia,
                data_fim=fim,
                observacao=observacao,
            )
            return JsonResponse({
                'ok': True,
                'id': obj.id,
                'tipo': 'suspensao',
            })
        nome = nome or 'Feriado / sem expediente'
        obj = Feriado.objects.create(
            tenant=tenant,
            nome=nome[:120],
            tipo='unico',
            escopo='nacional',
            data=dia,
            observacao=observacao,
        )
        return JsonResponse({'ok': True, 'id': obj.id, 'tipo': 'feriado'})


class RemoverDiaView(LoginRequiredMixin, View):
    """Desfaz uma marcação de feriado/suspensão feita no calendário."""

    def post(self, request):
        from projudi.models import Feriado, SuspensaoPrazo

        try:
            objeto_id = int(request.POST.get('id') or 0)
        except (TypeError, ValueError):
            objeto_id = 0
        tipo = (request.POST.get('tipo') or '').strip().lower()
        tenant = getattr(request.user, 'tenant', None)
        if not objeto_id or not tenant:
            return JsonResponse(
                {'erro': 'Marcação inválida.'}, status=400)
        if tipo == 'suspensao':
            obj = SuspensaoPrazo.objects.filter(
                id=objeto_id, tenant=tenant).first()
        else:
            obj = Feriado.objects.filter(
                id=objeto_id, tenant=tenant).first()
        if obj is None:
            return JsonResponse(
                {'erro': 'Marcação não encontrada.'}, status=404)
        obj.is_active = False
        obj.save(update_fields=['is_active'])
        return JsonResponse({'ok': True})
