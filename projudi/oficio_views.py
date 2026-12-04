import json
from datetime import datetime
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse, HttpResponseRedirect
from django.shortcuts import render, get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import ListView, DetailView, TemplateView
from django.contrib import messages
from django.conf import settings
from django.db.models import Q
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt

from .models import OficioDestinatario, OficioRecord, OficioLog
from .oficio_service import OficioService
from .services import ProjudiService
from .assinantes import ASSINANTE_PADRAO, ASSINANTES


class OficioDashboardView(LoginRequiredMixin, TemplateView):
    """
    Dashboard / aba Oficios: exibe cards de estatisticas + lista dos ultimos oficios.
    """
    template_name = 'projudi/oficio_dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        # Estatisticas
        qs = OficioRecord.objects.filter(user=user)
        context['total'] = qs.count()
        context['pendentes'] = qs.filter(status='pendente').count()
        context['pendentes_dispensar'] = qs.filter(status='pendente').count()
        context['enviados_para_juntar'] = qs.filter(status='enviado').count()
        context['enviados'] = qs.filter(status__in=['enviado', 'juntado']).count()
        context['juntados'] = qs.filter(status='juntado').count()
        context['baixados'] = qs.filter(baixado_em__isnull=False).count()
        context['falhas'] = qs.filter(status__in=['falhou_email', 'falhou_juntada']).count()
        context['dispensados'] = qs.filter(status='dispensado').count()
        context['juntados_para_dispensar'] = qs.filter(status='juntado').count()
        context['elegiveis_baixa'] = qs.filter(
            status='juntado',
            status_retorno='processado',
        ).exclude(url_baixa='').count()
        context['recebidos_pendentes_juntar'] = qs.filter(
            status_retorno='recebido',
        ).count()

        # Filtragem por status
        status_filter = self.request.GET.get('status', '')
        if status_filter == 'expedido':
            qs = qs.filter(status__in=['enviado', 'juntado'])
        elif status_filter == 'baixado':
            qs = qs.filter(baixado_em__isnull=False)
        elif status_filter == 'falhas':
            qs = qs.filter(status__in=['falhou_email', 'falhou_juntada'])
        elif status_filter and status_filter in dict(OficioRecord.STATUS_CHOICES):
            qs = qs.filter(status=status_filter)

        # Oficios (ultimos 50 para melhor visualizacao)
        context['oficios'] = qs.order_by('-created_at')[:50]

        # Modelos de ofício disponíveis (para o seletor "Expedir por tipo")
        try:
            from processes.models import DocumentTemplate
            context['tipos_oficio'] = list(
                DocumentTemplate.objects
                .filter(template_type='oficio', active=True)
                .order_by('name')
                .values_list('name', flat=True)
            )
        except Exception:
            context['tipos_oficio'] = []

        try:
            context['destinatarios'] = list(
                OficioDestinatario.objects.filter(
                    tenant=user.tenant, ativo=True
                ).order_by('nome')
            )
        except Exception:
            context['destinatarios'] = []

        context['assinante_padrao'] = ASSINANTE_PADRAO
        context['assinantes'] = [
            {'chave': chave, 'nome': dados[0], 'cargo': dados[1]}
            for chave, dados in ASSINANTES.items()
        ]

        # Planilha Google configurada?
        try:
            from .oficio_planilha_service import obter_servico_planilha
            context['planilha_configurada'] = bool(obter_servico_planilha())
        except Exception:
            context['planilha_configurada'] = False

        # Sessao ativa?
        context['session_active'] = self._session_ativa(user)
        return context

    def _session_ativa(self, user):
        try:
            from .models import ProjudiSession
            sessao = ProjudiSession.objects.filter(user=user, status='active').first()
            if sessao:
                svc = ProjudiService(user)
                return svc.check_session()
        except Exception:
            pass
        return False


class OficioListView(LoginRequiredMixin, ListView):
    template_name = 'projudi/oficio_list.html'
    context_object_name = 'oficios'
    paginate_by = 20

    def get_queryset(self):
        qs = OficioRecord.objects.filter(user=self.request.user)
        busca = (self.request.GET.get('q') or '').strip()
        if busca:
            qs = qs.filter(
                Q(numero_oficio__icontains=busca)
                | Q(processo__icontains=busca)
                | Q(numero_processo_cnj__icontains=busca)
                | Q(email_destino__icontains=busca)
                | Q(assunto__icontains=busca)
                | Q(remetente_retorno__icontains=busca)
                | Q(assunto_retorno__icontains=busca)
                | Q(conteudo_retorno__icontains=busca)
                | Q(texto_html__icontains=busca)
            )
        status_filter = self.request.GET.get('status', '')
        if status_filter == 'expedido':
            qs = qs.filter(status__in=['enviado', 'juntado'])
        elif status_filter == 'baixado':
            qs = qs.filter(baixado_em__isnull=False)
        elif status_filter == 'falhas':
            qs = qs.filter(status__in=['falhou_email', 'falhou_juntada'])
        elif status_filter and status_filter in dict(OficioRecord.STATUS_CHOICES):
            qs = qs.filter(status=status_filter)
        return qs.order_by('-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['session_active'] = self._session_ativa()
        context['status_atual'] = self.request.GET.get('status', '')
        context['busca'] = (self.request.GET.get('q') or '').strip()
        return context

    def _session_ativa(self):
        try:
            from .models import ProjudiSession
            sessao = ProjudiSession.objects.filter(user=self.request.user, status='active').first()
            if sessao:
                return ProjudiService(self.request.user).check_session()
        except Exception:
            pass
        return False


class OficioDetailView(LoginRequiredMixin, DetailView):
    template_name = 'projudi/oficio_detail.html'
    model = OficioRecord
    context_object_name = 'oficio'
    pk_url_kwarg = 'pk'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        service = OficioService(self.request.user)
        context['logs'] = service.logs_humanizados(self.object)
        return context


@method_decorator(csrf_exempt, name='dispatch')
class OficioSyncView(LoginRequiredMixin, View):
    """
    POST /projudi/oficios/sync/
    Busca oficios no Projudi e importa para o banco.
    """
    def post(self, request):
        service = OficioService(request.user)
        try:
            # 1) Busca os oficios (cookies -> ultima pagina -> 3 ultimas paginas)
            pendentes = service.buscar_oficios_pendentes(quantidade=3)
            print(f"[DEBUG] Oficios encontrados: {len(pendentes)}")

            importados = 0
            for dados in pendentes:
                oficio_data = service.extrair_oficio(dados)
                if oficio_data:
                    service.importar_oficio(oficio_data)
                    importados += 1

            msg = f"Sincronizado! {importados} oficios importados do Projudi (buscou 3 ultimas paginas)."
            if importados == 0:
                msg += " Nenhum oficio encontrado nas paginas consultadas."
            messages.success(request, msg)

        except Exception as e:
            erro_str = str(e)
            if 'expirada' in erro_str.lower() or 'sessao' in erro_str.lower():
                messages.error(request, f"{erro_str} <a href='{reverse('projudi:sync_session')}'>Clique aqui para sincronizar</a>")
            else:
                messages.error(request, f"Erro ao sincronizar: {e}")
        finally:
            try:
                service.fechar()
            except Exception:
                pass
        return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))


class OficioSendView(LoginRequiredMixin, View):
    """POST /projudi/oficios/<pk>/enviar/ - Envia e junta (ou impossibilidade)"""
    def post(self, request, pk):
        record = get_object_or_404(OficioRecord, pk=pk, user=request.user)
        service = OficioService(request.user)
        try:
            resultado = service.processar_oficio(record)
            if resultado.get('enviado') and resultado.get('juntado'):
                messages.success(request,
                    f"Enviado e juntado: {record.numero_oficio}")
            elif resultado.get('juntado'):
                messages.success(request,
                    f"Envio falhou, mas juntada de impossibilidade realizada: {record.numero_oficio}")
            elif resultado.get('enviado'):
                messages.success(request,
                    f"Enviado: {record.numero_oficio} (pendente de juntada)")
            else:
                erro = service.humanizar_erro(resultado.get('erro', 'Erro'))
                messages.error(request, f"{erro}")
        except Exception as e:
            messages.error(request, f"Erro: {service.humanizar_erro(str(e))}")
        finally:
            try:
                service.fechar()
            except Exception:
                pass
        return HttpResponseRedirect(reverse('projudi:oficio_detail', kwargs={'pk': pk}))


class OficioJuntarView(LoginRequiredMixin, View):
    """
    POST /projudi/oficios/<pk>/juntar/
    Junta oficio no Projudi (movimentacao de cumprimento).
    """
    def post(self, request, pk):
        record = get_object_or_404(OficioRecord, pk=pk, user=request.user)
        service = OficioService(request.user)
        try:
            resultado = service.juntar_oficio(record)
            if resultado.get('juntado'):
                messages.success(
                    request,
                    f"✅ Oficio {record.numero_oficio} juntado no processo {record.processo}!"
                )
            else:
                erro_humanizado = service.humanizar_erro(resultado.get('erro', 'Erro na juntada'))
                messages.error(request, f"❌ {erro_humanizado}")
        except Exception as e:
            erro_humanizado = service.humanizar_erro(str(e))
            messages.error(request, f"❌ {erro_humanizado}")
        finally:
            try:
                service.fechar()
            except Exception:
                pass
        return HttpResponseRedirect(reverse('projudi:oficio_detail', kwargs={'pk': pk}))


class OficioDispensarView(LoginRequiredMixin, View):
    """
    POST /projudi/oficios/<pk>/dispensar/
    Marca oficio como dispensado (enviado fora deste sistema).
    """
    def post(self, request, pk):
        record = get_object_or_404(OficioRecord, pk=pk, user=request.user)
        record.status = 'dispensado'
        record.save(update_fields=['status'])

        OficioLog.objects.create(
            oficio=record,
            tipo='info',
            mensagem=f"Oficio dispensado por {request.user.full_name}.",
            detalhes={'status_anterior': record.status}
        )

        messages.success(request, f"Oficio {record.numero_oficio} dispensado com sucesso.")
        return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))


class OficioBulkSendView(LoginRequiredMixin, View):
    """
    POST /projudi/oficios/enviar-em-massa/
    Envia todos os oficios pendentes.
    """
    def post(self, request):
        service = OficioService(request.user)
        pendentes = OficioRecord.objects.filter(user=request.user, status='pendente')
        
        enviados = 0
        falhas = 0
        
        for record in pendentes:
            try:
                resultado = service.enviar_oficio(record)
                if resultado.get('enviado'):
                    enviados += 1
                else:
                    falhas += 1
            except Exception as e:
                falhas += 1
                service.criar_log(record, 'erro_email', service.humanizar_erro(str(e)))
        
        try:
            service.fechar()
        except Exception:
            pass
        
        if enviados > 0:
            messages.success(request, f"✅ {enviados} oficios enviados com sucesso!")
        if falhas > 0:
            messages.warning(request, f"⚠️ {falhas} oficios nao puderam ser enviados. Verifique os logs.")
        if enviados == 0 and falhas == 0:
            messages.info(request, "Nenhum oficio pendente para enviar.")
        
        return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))


class OficioBulkJuntarView(LoginRequiredMixin, View):
    """
    POST /projudi/oficios/juntar-em-massa/
    Junta todos os oficios ja enviados por email.
    """
    def post(self, request):
        service = OficioService(request.user)
        a_juntar = OficioRecord.objects.filter(user=request.user, status='enviado')
        
        juntados = 0
        falhas = 0
        
        for record in a_juntar:
            try:
                resultado = service.juntar_oficio(record)
                if resultado.get('juntado'):
                    juntados += 1
                else:
                    falhas += 1
            except Exception as e:
                falhas += 1
                service.criar_log(record, 'erro_juntada', f"Erro ao juntar em lote: {str(e)[:200]}")
        
        if juntados > 0:
            messages.success(request, f"✅ {juntados} oficios juntados com sucesso!")
        if falhas > 0:
            messages.warning(request, f"⚠️ {falhas} oficios nao puderam ser juntados. Verifique os logs.")
        if juntados == 0 and falhas == 0:
            messages.info(request, "Nenhum oficio pendente de juntada.")
        
        return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))


class OficioBulkDispensarView(LoginRequiredMixin, View):
    """
    POST /projudi/oficios/dispensar-em-massa/
    Dispensa todos os oficios pendentes em lote.
    """
    def post(self, request):
        pendentes = OficioRecord.objects.filter(user=request.user, status='pendente')
        count = pendentes.count()
        
        for record in pendentes:
            record.status = 'dispensado'
            record.save(update_fields=['status'])
            OficioLog.objects.create(
                oficio=record,
                tipo='info',
                mensagem=f"Oficio dispensado em lote por {request.user.full_name or request.user.email}.",
                detalhes={'status_anterior': 'pendente', 'lote': True}
            )
        
        if count > 0:
            messages.success(request, f"🚫 {count} oficios dispensados em lote.")
        else:
            messages.info(request, "Nenhum oficio pendente para dispensar.")
        
        return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))


class OficioBulkDispensarJuntadosView(LoginRequiredMixin, View):
    """
    POST /projudi/oficios/dispensar-juntados/
    Dispensa todos os oficios ja juntados (limpa a lista).
    """
    def post(self, request):
        juntados = OficioRecord.objects.filter(user=request.user, status='juntado')
        count = juntados.count()

        for record in juntados:
            record.status = 'dispensado'
            record.save(update_fields=['status'])
            OficioLog.objects.create(
                oficio=record,
                tipo='info',
                mensagem=f"Oficio juntado dispensado em lote por {request.user.full_name or request.user.email}.",
                detalhes={'status_anterior': 'juntado', 'lote': True}
            )

        if count > 0:
            messages.success(request, f"🚫 {count} oficios juntados dispensados (arquivados).")
        else:
            messages.info(request, "Nenhum oficio juntado para arquivar.")

        return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))


class OficioLogsJsonView(LoginRequiredMixin, View):
    """
    GET /projudi/oficios/<pk>/logs/json/
    Retorna logs em JSON para atualizacao dinamica.
    """
    def get(self, request, pk):
        record = get_object_or_404(OficioRecord, pk=pk, user=request.user)
        service = OficioService(request.user)
        logs = service.logs_humanizados(record)
        return JsonResponse({'logs': logs})


class OficioRastrearCiapView(LoginRequiredMixin, View):
    """
    POST /projudi/oficios/rastrear-ciap/
    Varre movimentações do Projudi, identifica CIAP via RAG e expedir ofícios.
    """
    def post(self, request):
        import subprocess, os, sys

        script_path = os.path.join(settings.BASE_DIR, 'expedir_humanizado.py')
        env = {**os.environ, 'DJANGO_ALLOW_ASYNC_UNSAFE': 'true'}

        try:
            result = subprocess.run(
                [sys.executable or 'python3', script_path, '--rastrear', '--paginas', '3'],
                cwd=settings.BASE_DIR, env=env,
                capture_output=True, text=True,
                timeout=600,
            )

            output = (result.stdout or '') + (result.stderr or '')
            linhas_uteis = [
                l.strip() for l in output.split('\n')
                if l.strip() and not l.startswith('[INFO]') and not l.startswith('[16/')
            ]

            if result.returncode == 0:
                messages.success(request, '🔍 Rastreamento concluído! Verifique os ofícios expedidos.')
            else:
                messages.warning(request, f'⚠️ Código {result.returncode}. Verifique o log.')

            for linha in linhas_uteis[-15:]:
                if any(kw in linha.lower() for kw in ['ofi', '✅', '❌', '🔍', 'match', 'exped', 'erro', 'sucess', 'mov', '>>', 'conf', 'documento', 'processo', 'ciap']):
                    messages.info(request, linha[:250])

        except subprocess.TimeoutExpired:
            messages.error(request, '⏱️ Rastreamento excedeu 10 minutos. Tente novamente.')
        except Exception as e:
            messages.error(request, f'❌ Erro: {str(e)[:200]}')

        return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))


class OficioExpedirCiapProcessoView(LoginRequiredMixin, View):
    """
    POST /projudi/oficios/expedir-ciap-proc/?cnj=...
    Expede ofício CIAP para um processo específico (CNJ).
    """
    def post(self, request):
        import subprocess, os, sys

        cnj = request.POST.get('cnj', '').strip()
        if not cnj:
            messages.warning(request, 'CNJ não informado.')
            return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))

        script_path = os.path.join(settings.BASE_DIR, 'expedir_humanizado.py')
        env = {**os.environ, 'DJANGO_ALLOW_ASYNC_UNSAFE': 'true'}

        try:
            result = subprocess.run(
                [sys.executable or 'python3', script_path, cnj],
                cwd=settings.BASE_DIR, env=env,
                capture_output=True, text=True,
                timeout=300,
            )

            output = (result.stdout or '') + (result.stderr or '')
            linhas_uteis = [
                l.strip() for l in output.split('\n')
                if l.strip() and not l.startswith('[INFO]') and not l.startswith('[16/')
            ]

            if result.returncode == 0:
                messages.success(request, f'✅ Ofício CIAP para {cnj} expedido!')
            else:
                messages.warning(request, f'⚠️ Código {result.returncode}. Verifique o log.')

            for linha in linhas_uteis[-10:]:
                if any(kw in linha.lower() for kw in ['ofi', '✅', '❌', '🔍', 'match', 'exped', 'erro', 'sucess', 'mov', '>>', 'conf', 'documento']):
                    messages.info(request, linha[:250])

        except subprocess.TimeoutExpired:
            messages.error(request, '⏱️ Expedição excedeu 5 minutos. Tente novamente.')
        except Exception as e:
            messages.error(request, f'❌ Erro: {str(e)[:200]}')

        return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))


# =============================================================================
# RETORNOS (respostas de e-mail recebidas)
# =============================================================================

class RetornoDashboardView(LoginRequiredMixin, TemplateView):
    """
    Dashboard de Retornos: oficios que receberam resposta por e-mail.
    """
    template_name = 'projudi/retorno_dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        qs = OficioRecord.objects.filter(user=user, status__in=['enviado', 'juntado']).exclude(status='dispensado')

        context['total_enviados'] = qs.count()
        context['sem_retorno'] = qs.filter(status_retorno='sem_retorno').count()
        context['recebidos'] = qs.filter(status_retorno='recebido').count()
        context['lidos'] = qs.filter(status_retorno='lido').count()
        context['processados'] = qs.filter(status_retorno='processado').count()
        context['pendente_acao'] = qs.filter(status_retorno='pendente_acao').count()

        # Filtro: por default mostra todos com retorno (exceto sem_retorno)
        filtro = self.request.GET.get('filtro', 'todos')
        retornos_qs = qs.exclude(status_retorno='sem_retorno')
        if filtro == 'pendentes':
            retornos_qs = retornos_qs.exclude(status_retorno='processado')
        elif filtro == 'arquivados':
            retornos_qs = retornos_qs.filter(status_retorno='processado')
        context['retornos'] = retornos_qs.order_by('-data_retorno', '-updated_at')[:20]
        context['filtro'] = filtro

        return context


class RetornoListView(LoginRequiredMixin, ListView):
    template_name = 'projudi/retorno_list.html'
    context_object_name = 'retornos'
    paginate_by = 20

    def get_queryset(self):
        qs = OficioRecord.objects.filter(
            user=self.request.user,
            status__in=['enviado', 'juntado']
        )
        mostrar_arquivados = self.request.GET.get('arquivados') == '1'
        if not mostrar_arquivados:
            qs = qs.exclude(status_retorno='processado')
        return qs.order_by('-data_retorno', '-updated_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['mostrar_arquivados'] = self.request.GET.get('arquivados') == '1'
        context['pendentes_juntar'] = OficioRecord.objects.filter(
            user=self.request.user,
            status__in=['enviado', 'juntado'],
            status_retorno__in=['recebido', 'lido', 'pendente_acao'],
        ).count()
        return context


class RetornoDetailView(LoginRequiredMixin, DetailView):
    template_name = 'projudi/retorno_detail.html'
    model = OficioRecord
    context_object_name = 'oficio'
    pk_url_kwarg = 'pk'

    def get_queryset(self):
        return OficioRecord.objects.filter(
            user=self.request.user,
            status__in=['enviado', 'juntado']
        )


class RetornoJuntarRespostaView(LoginRequiredMixin, View):
    """
    POST /projudi/retornos/<pk>/juntar-resposta/
    Registra acuse de recebimento da resposta no Projudi.
    """
    def post(self, request, pk):
        record = get_object_or_404(OficioRecord, pk=pk, user=request.user)
        service = OficioService(request.user)
        try:
            resultado = service.juntar_resposta(record)
            if resultado.get('juntado'):
                messages.success(request, f"Resposta do oficio {record.numero_oficio} juntada no Projudi!")
            else:
                messages.error(request, f"Falha ao juntar resposta: {resultado.get('erro', 'Erro desconhecido')}")
        except Exception as e:
            messages.error(request, f"Erro ao juntar resposta: {str(e)[:100]}")
        finally:
            try:
                service.fechar()
            except Exception:
                pass
        return HttpResponseRedirect(reverse('projudi:retorno_detail', kwargs={'pk': pk}))


class RetornoProcessarView(LoginRequiredMixin, View):
    """
    POST /projudi/retornos/<pk>/processar/
    Atualiza status de retorno e observacao.
    """
    def post(self, request, pk):
        record = get_object_or_404(OficioRecord, pk=pk, user=request.user)

        novo_status = request.POST.get('status_retorno', 'processado')
        observacao = request.POST.get('observacao_retorno', '').strip()

        record.status_retorno = novo_status
        if observacao:
            if record.observacao_retorno:
                record.observacao_retorno += f"\n\n{request.user.full_name} em {datetime.now().strftime('%d/%m/%Y %H:%M')}:\n{observacao}"
            else:
                record.observacao_retorno = f"{request.user.full_name} em {datetime.now().strftime('%d/%m/%Y %H:%M')}:\n{observacao}"

        if novo_status == 'processado' and not record.data_retorno:
            record.data_retorno = timezone.now()

        record.save()

        OficioLog.objects.create(
            oficio=record,
            tipo='resposta',
            mensagem=f"Retorno marcado como '{record.get_status_retorno_display()}' por {request.user.full_name}.",
            detalhes={'observacao': observacao, 'status': novo_status}
        )

        messages.success(request, f"Retorno do oficio {record.numero_oficio} atualizado com sucesso!")
        return HttpResponseRedirect(reverse('projudi:retorno_detail', kwargs={'pk': pk}))


class RetornoJuntarTodosView(LoginRequiredMixin, View):
    """
    POST /projudi/retornos/juntar-todos/
    Registra acuse no Projudi para todos os retornos pendentes.
    """
    def post(self, request):
        service = OficioService(request.user)
        pendentes = OficioRecord.objects.filter(
            user=request.user,
            status__in=['enviado', 'juntado', 'dispensado'],
            status_retorno__in=['recebido', 'lido', 'pendente_acao'],
        )

        juntados = 0
        falhas = 0

        for record in pendentes:
            try:
                resultado = service.juntar_resposta(record)
                if resultado.get('juntado'):
                    juntados += 1
                else:
                    falhas += 1
            except Exception as e:
                falhas += 1
                service.criar_log(record, 'erro_juntada', str(e)[:100])

        try:
            service.fechar()
        except Exception:
            pass

        if juntados > 0:
            messages.success(request, f"{juntados} retornos juntados no Projudi com sucesso!")
        if falhas > 0:
            messages.warning(request, f"{falhas} retornos nao puderam ser juntados. Verifique os logs.")
        if juntados == 0 and falhas == 0:
            messages.info(request, "Nenhum retorno pendente para juntar.")

        return HttpResponseRedirect(reverse('projudi:retorno_dashboard'))


class RetornoImportarView(LoginRequiredMixin, View):
    """
    POST /projudi/retornos/importar/
    Importa respostas de e-mail e vincula aos oficios.
    Renderiza o dashboard com o log da importacao.
    """
    def post(self, request):
        from django.core.management import call_command
        from io import StringIO

        out = StringIO()
        limite = request.POST.get('limite', '30')

        try:
            call_command('receber_respostas', stdout=out, stderr=out, limite=int(limite))
            log_output = out.getvalue()
        except Exception as e:
            log_output = f"Erro na importacao: {e}"

        # Renderiza o dashboard com o log
        view = RetornoDashboardView()
        view.setup(request)
        context = view.get_context_data()
        context['log_importacao'] = log_output
        return render(request, 'projudi/retorno_dashboard.html', context)


class OficioExpedirCiapView(LoginRequiredMixin, View):
    """
    POST /projudi/oficios/expedir-ciap/
    Executa expedição CIAP sincronamente igual "Enviar Pendentes".
    """
    def post(self, request):
        import subprocess, os, json, sys

        # Coletar CNJs dos processos com RAG CIAP do tenant do usuario.
        # Inclui tanto o modelo inicial (id 5) quanto o de acompanhamento
        # (Ofício CIAP — Informações sobre Cumprimento).
        from processes.models import DocumentTemplate, RAGExample

        ids_ciap = list(
            DocumentTemplate.objects.filter(
                template_type='oficio',
                active=True,
                name__icontains='CIAP',
            ).values_list('id', flat=True)
        )
        rags = (
            RAGExample.objects
            .filter(
                process__isnull=False,
                tenant=request.user.tenant,
                active=True,
            )
            .select_related('process')
            .prefetch_related('suggested_templates')
        )

        cnjs = set()
        for rag in rags:
            tem_sugerido = any(
                template.id in ids_ciap
                for template in rag.suggested_templates.all()
            )
            tem_sequencia = any(
                passo.get('tipo') == 'oficio'
                and passo.get('template_id') in ids_ciap
                for passo in (rag.sequencia_cumprimento or [])
            )
            if (tem_sugerido or tem_sequencia) and rag.process.number:
                cnjs.add(rag.process.number)
        cnjs = sorted(cnjs)

        if not cnjs:
            messages.warning(request, 'Nenhum processo com RAG CIAP encontrado para este usuário.')
            return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))

        # Escrever fila
        fila_path = '/tmp/fila_expedir_ciap.json'
        with open(fila_path, 'w') as f:
            json.dump(cnjs, f)
        
        print(f'[DEBUG] Fila CIAP: {cnjs}')
        
        # Executar script sincronamente (bloqueante, igual Enviar Pendentes)
        script_path = os.path.join(settings.BASE_DIR, 'expedir_humanizado.py')
        env = {**os.environ, 'DJANGO_ALLOW_ASYNC_UNSAFE': 'true'}

        try:
            result = subprocess.run(
                [sys.executable or 'python3', script_path, '--fila'],
                cwd=settings.BASE_DIR, env=env,
                capture_output=True, text=True,
                timeout=300,
            )

            output = (result.stdout or '') + (result.stderr or '')
            linhas_uteis = [
                l.strip() for l in output.split('\n')
                if l.strip() and not l.startswith('[INFO]') and not l.startswith('[16/')
            ]

            if result.returncode == 0:
                messages.success(request, '✅ Ofício(s) CIAP expedido(s) com sucesso!')
            else:
                messages.warning(request, f'⚠️ Código {result.returncode}. Verifique o log.')

            for linha in linhas_uteis[-10:]:
                if any(kw in linha.lower() for kw in ['ofi', '✅', '❌', '🔍', 'match', 'exped', 'erro', 'sucess', 'mov', '>>', 'conf', 'documento']):
                    messages.info(request, linha[:250])

        except subprocess.TimeoutExpired:
            messages.error(request, '⏱️ Expedição excedeu 5 minutos. Tente novamente.')
        except Exception as e:
            messages.error(request, f'❌ Erro: {str(e)[:200]}')

        return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))


class OficioExpedirPorTipoView(LoginRequiredMixin, View):
    """
    POST /projudi/oficios/expedir-por-tipo/
    Percorre CumprimentoCartorio?tipo=oficio&acao=expedir e expede apenas
    os ofícios cujo modelo/tipo corresponda ao selecionado
    (CIAP, RPV, Ofício comum etc.).
    """
    def post(self, request):
        import subprocess, os, sys

        tipos = [
            t.strip() for t in request.POST.getlist('tipos')
            if t.strip()
        ]
        tipo_outro = (request.POST.get('tipo_outro') or '').strip()
        if tipo_outro:
            tipos.append(tipo_outro)
        if request.POST.get('oficio_20bpm') == '1':
            tipos.append('20BPM')
        if not tipos:
            tipo_legacy = (request.POST.get('tipo') or '').strip()
            if tipo_legacy:
                tipos.append(tipo_legacy)
        # Remove duplicados preservando a ordem.
        vistos = set()
        tipos = [
            t for t in tipos
            if not (t in vistos or vistos.add(t))
        ]
        if not tipos:
            messages.warning(
                request,
                'Selecione pelo menos um tipo de ofício para expedir.'
            )
            return HttpResponseRedirect(
                reverse('projudi:oficio_dashboard'))
        # "Todos" é representado por string vazia no script.
        if '__todos__' in tipos:
            tipos = ['']

        try:
            limite = int(request.POST.get('limite') or 20)
        except (TypeError, ValueError):
            limite = 20
        limite = max(1, min(limite, 100))
        limite_por_tipo = max(
            1, limite // max(1, len(tipos))
        )

        assinante = (
            request.POST.get('assinante') or ASSINANTE_PADRAO
        ).strip().lower()
        if assinante not in ASSINANTES:
            assinante = ASSINANTE_PADRAO

        usar_planilha = request.POST.get('planilha') == '1'
        depol_copia = (request.POST.get('depol_copia') or 'auto').strip()
        if depol_copia not in ('auto', 'com', 'sem'):
            depol_copia = 'auto'

        # Destinatário salvo/manual (Carta Precatória e afins)
        dest_id = (request.POST.get('destinatario_id') or '').strip()
        dest = None
        if dest_id:
            try:
                dest = OficioDestinatario.objects.get(
                    pk=int(dest_id), tenant=request.user.tenant)
            except (ValueError, OficioDestinatario.DoesNotExist):
                dest = None
        dest_nome = (request.POST.get('destinatario_nome') or '').strip()
        if not dest_nome and dest:
            dest_nome = dest.nome
        dest_cargo = (request.POST.get('destinatario_cargo') or '').strip()
        if not dest_cargo and dest:
            dest_cargo = dest.cargo
        dest_email = (request.POST.get('destinatario_email') or '').strip()
        if not dest_email and dest:
            dest_email = dest.email
        dest_endereco = (
            request.POST.get('destinatario_endereco') or ''
        ).strip()
        if not dest_endereco and dest:
            dest_endereco = dest.endereco

        salvar_dest = request.POST.get('salvar_destinatario') == '1'
        if salvar_dest and dest_nome:
            OficioDestinatario.objects.update_or_create(
                tenant=request.user.tenant,
                nome=dest_nome,
                defaults={
                    'cargo': dest_cargo,
                    'email': dest_email,
                    'endereco': dest_endereco,
                    'ativo': True,
                },
            )

        prec_numero = (request.POST.get('numero_precatoria') or '').strip()
        prec_processo = (request.POST.get('processo_vosso') or '').strip()
        prec_evento = (request.POST.get('evento_cumprimento') or '').strip()
        prec_modalidade = (
            request.POST.get('modalidade_precatoria') or 'informacoes'
        ).strip().lower()
        if prec_modalidade not in ('informacoes', 'devolucao'):
            prec_modalidade = 'informacoes'
        parte_nome = (request.POST.get('parte_nome') or '').strip()
        parte_papel = (request.POST.get('parte_papel') or '').strip()
        prazo_prec = (request.POST.get('prazo_precatoria') or '').strip()

        script_path = os.path.join(
            settings.BASE_DIR, 'expedir_oficios_por_tipo.py')
        env = {**os.environ, 'DJANGO_ALLOW_ASYNC_UNSAFE': 'true'}
        cmd_base = [
            sys.executable or 'python3', script_path,
            '--user-id', str(request.user.id),
            '--limite', str(limite_por_tipo),
            '--assinante', assinante,
            '--depol-copia', depol_copia,
        ]
        if usar_planilha:
            cmd_base += ['--planilha']
        if dest_nome:
            cmd_base += ['--destinatario-nome', dest_nome]
        if dest_cargo:
            cmd_base += ['--destinatario-cargo', dest_cargo]
        if dest_email:
            cmd_base += ['--destinatario-email', dest_email]
        if dest_endereco:
            cmd_base += ['--destinatario-endereco', dest_endereco]
        if prec_numero:
            cmd_base += ['--numero-precatoria', prec_numero]
        if prec_processo:
            cmd_base += ['--processo-vosso', prec_processo]
        if prec_evento:
            cmd_base += ['--evento-cumprimento', prec_evento]
        cmd_base += ['--modalidade-precatoria', prec_modalidade]
        if parte_nome:
            cmd_base += ['--parte-nome', parte_nome]
        if parte_papel:
            cmd_base += ['--parte-papel', parte_papel]
        if prazo_prec:
            cmd_base += ['--prazo-precatoria', prazo_prec]

        for tipo in tipos:
            rotulo = tipo or 'Todos os modelos'
            cmd = list(cmd_base)
            if tipo:
                cmd += ['--tipo', tipo]
            try:
                result = subprocess.run(
                    cmd,
                    cwd=settings.BASE_DIR, env=env,
                    capture_output=True, text=True,
                    timeout=900,
                )
            except subprocess.TimeoutExpired:
                messages.error(
                    request,
                    f'⏱️ Expedição de "{rotulo}" excedeu 15 minutos.'
                )
                break
            except Exception as exc:
                messages.error(
                    request,
                    f'❌ Erro em "{rotulo}": {str(exc)[:200]}')
                continue

            output = (result.stdout or '') + (result.stderr or '')
            linhas_uteis = [
                l.strip() for l in output.split('\n')
                if l.strip()
                and not l.startswith('[INFO]')
                and not l.startswith('[WARN]')
            ]

            if 'SESSAO_EXPIRADA' in output:
                messages.error(
                    request,
                    '🔒 Sessão do Projudi expirada. Sincronize a sessão '
                    'e tente novamente.'
                )
                break
            if 'NENHUM_OFICIO_PENDENTE' in output:
                messages.info(
                    request,
                    f'📭 Nenhum ofício pendente para "{rotulo}".')
            elif 'NENHUM_OFICIO_DO_TIPO' in output:
                messages.warning(
                    request,
                    f'⚠️ Nenhum ofício pendente do tipo "{rotulo}".'
                )
            elif result.returncode == 0:
                assinante_nome, assinante_cargo = ASSINANTES.get(
                    assinante, ASSINANTES[ASSINANTE_PADRAO]
                )
                signatario = f'{assinante_nome} ({assinante_cargo})'
                messages.success(
                    request,
                    f'✅ Expedição concluída em "{rotulo}" — '
                    f'assinatura: {signatario}.'
                )
            else:
                messages.warning(
                    request,
                    f'⚠️ "{rotulo}" retornou código '
                    f'{result.returncode}.'
                )

            for linha in linhas_uteis[-10:]:
                if any(kw in linha.lower() for kw in [
                    'exped', 'ofício', 'oficio', 'registr', 'submet',
                    'modelo', 'tipo', 'processo', '✅', '❌', '⚠️', 'ℹ️',
                ]):
                    messages.info(
                        request, f'[{rotulo}] {linha[:280]}')

        return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))


class OficioProcessarPendentesView(LoginRequiredMixin, View):
    def post(self, request):
        from projudi.oficio_service import OficioService
        service = OficioService(request.user)
        pendentes = OficioRecord.objects.filter(
            user=request.user,
            status__in=['pendente', 'falhou_email']
        )[:10]
        cont = {'env': 0, 'junt': 0, 'err': 0}
        for r in pendentes:
            try:
                res = service.processar_oficio(r)
                if res.get('enviado'): cont['env'] += 1
                if res.get('juntado'): cont['junt'] += 1
                if res.get('erro') and not res.get('juntado'): cont['err'] += 1
            except Exception:
                cont['err'] += 1
        msgs = []
        if cont['env']: msgs.append(f"Enviados: {cont['env']}")
        if cont['junt']: msgs.append(f"Juntados: {cont['junt']}")
        if cont['err']: msgs.append(f"Erros: {cont['err']}")
        if msgs:
            messages.success(request, ' | '.join(msgs))
        else:
            messages.info(request, 'Nenhum pendente.')
        return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))


class OficioBaixarView(LoginRequiredMixin, View):
    """
    POST /projudi/oficios/<pk>/baixar/
    Da baixa no oficio via MarcaRecebimento (dataLeitura + Submeter).
    """
    def post(self, request, pk):
        record = get_object_or_404(OficioRecord, pk=pk, user=request.user)
        service = OficioService(request.user)
        try:
            sucesso, msg = service.realizar_baixa(record)
            if sucesso:
                messages.success(request,
                    f"Baixa realizada: {record.numero_oficio} - {msg}")
            else:
                messages.error(request,
                    f"Erro na baixa {record.numero_oficio}: {msg}")
        except Exception as e:
            messages.error(request, f"Erro: {str(e)[:200]}")
        finally:
            try:
                service.fechar()
            except Exception:
                pass
        return HttpResponseRedirect(reverse('projudi:oficio_detail', kwargs={'pk': pk}))


class OficioBulkBaixarView(LoginRequiredMixin, View):
    """
    POST /projudi/oficios/baixar-recebidos/
    Da baixa em lote nos oficios com retorno recebido, ja juntados,
    com url_baixa disponivel e com data_retorno ha mais de N dias.
    """
    def post(self, request):
        from django.conf import settings
        dias_espera = getattr(settings, 'OFICIO_BAIXA_DIAS_ESPERA', 90)
        from datetime import timedelta

        elegiveis = OficioRecord.objects.filter(
            user=request.user,
            status='juntado',               # ja teve resposta registrada no Projudi
            status_retorno='processado',     # resposta juntada no Projudi
        ).exclude(url_baixa='')

        # Filtra por data de retorno >= dias_espera
        if dias_espera > 0:
            limite = timezone.now() - timedelta(days=dias_espera)
            elegiveis = elegiveis.filter(data_retorno__lte=limite)

        total = elegiveis.count()
        if total == 0:
            messages.info(request,
                f"Nenhum oficio com retorno recebido ha mais de {dias_espera} dias para baixar.")
            return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))

        service = OficioService(request.user)
        baixados = 0
        erros = 0

        for record in elegiveis:
            try:
                sucesso, msg = service.realizar_baixa(record)
                if sucesso:
                    baixados += 1
                else:
                    erros += 1
                    service.criar_log(record, 'erro_baixa',
                        f"Falha na baixa em lote: {msg[:200]}")
            except Exception as e:
                erros += 1
                try:
                    service.criar_log(record, 'erro_baixa',
                        f"Excecao na baixa em lote: {str(e)[:200]}")
                except Exception:
                    pass

        try:
            service.fechar()
        except Exception:
            pass

        if baixados > 0:
            messages.success(request, f"✅ {baixados} oficios baixados com sucesso!")
        if erros > 0:
            messages.warning(request, f"⚠️ {erros} oficios com erro na baixa.")
        if baixados == 0 and erros == 0:
            messages.info(request, "Nenhum oficio elegivel para baixa.")

        return HttpResponseRedirect(reverse('projudi:oficio_dashboard'))
