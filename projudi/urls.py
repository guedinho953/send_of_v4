from django.urls import path
from . import views
from . import oficio_views
from . import mandado_views
from . import cumprimento_views
from . import movimentacao_views
from . import certidao_views
from . import certidao_credito_views
from . import certidao_peticao_views
from . import certidao_modelo_views
from . import calendario_views
from . import transito_julgado_views
from . import rag_certidao_views
from . import custas_views

app_name = 'projudi'

urlpatterns = [
    path('sessao/sincronizar/', views.SyncSessionView.as_view(), name='sync'),
    path('sessao/status/', views.SessionStatusView.as_view(), name='session_status'),
    path('sessao/', views.SyncSessionTemplateView.as_view(), name='sync_session'),
    path('movimentacoes/', views.MovimentacoesListView.as_view(), name='movimentacoes'),
    path('oficios/', views.OficiosListView.as_view(), name='oficios'),

    # Aba Oficios (ENVIO)
    path('oficios/dashboard/', oficio_views.OficioDashboardView.as_view(), name='oficio_dashboard'),
    path('oficios/lista/', oficio_views.OficioListView.as_view(), name='oficio_list'),
    path('oficios/<int:pk>/', oficio_views.OficioDetailView.as_view(), name='oficio_detail'),
    path('oficios/sync/', oficio_views.OficioSyncView.as_view(), name='oficio_sync'),
    path('oficios/<int:pk>/enviar/', oficio_views.OficioSendView.as_view(), name='oficio_send'),
    path('oficios/<int:pk>/dispensar/', oficio_views.OficioDispensarView.as_view(), name='oficio_dispensar'),
    path('oficios/<int:pk>/juntar/', oficio_views.OficioJuntarView.as_view(), name='oficio_juntar'),
    path('oficios/enviar-em-massa/', oficio_views.OficioBulkSendView.as_view(), name='oficio_bulk_send'),
    path('oficios/juntar-em-massa/', oficio_views.OficioBulkJuntarView.as_view(), name='oficio_bulk_juntar'),
    path('oficios/dispensar-em-massa/', oficio_views.OficioBulkDispensarView.as_view(), name='oficio_bulk_dispensar'),
    path('oficios/dispensar-juntados/', oficio_views.OficioBulkDispensarJuntadosView.as_view(), name='oficio_bulk_dispensar_juntados'),
    path('oficios/<int:pk>/logs/json/', oficio_views.OficioLogsJsonView.as_view(), name='oficio_logs_json'),
    path('oficios/<int:pk>/baixar/', oficio_views.OficioBaixarView.as_view(), name='oficio_baixar'),
    path('oficios/baixar-recebidos/', oficio_views.OficioBulkBaixarView.as_view(), name='oficio_bulk_baixar'),
    path('oficios/expedir-por-tipo/', oficio_views.OficioExpedirPorTipoView.as_view(), name='oficio_expedir_por_tipo'),
    path('oficios/expedir-ciap/', oficio_views.OficioExpedirCiapView.as_view(), name='oficio_expedir_ciap'),
    path('oficios/rastrear-ciap/', oficio_views.OficioRastrearCiapView.as_view(), name='oficio_rastrear_ciap'),
    path('oficios/expedir-ciap-proc/', oficio_views.OficioExpedirCiapProcessoView.as_view(), name='oficio_expedir_ciap_processo'),
    path('oficios/processar-pendentes/', oficio_views.OficioProcessarPendentesView.as_view(), name='oficio_processar_pendentes'),

    # Aba Mandados
    path('mandados/dashboard/', mandado_views.MandadoDashboardView.as_view(), name='mandado_dashboard'),
    path('mandados/lista/', mandado_views.MandadoListView.as_view(), name='mandado_list'),
    path('mandados/expedicao/', mandado_views.MandadoExpedicaoView.as_view(), name='mandado_expedicao'),
    path('mandados/preview/', mandado_views.MandadoPreviewView.as_view(), name='mandado_preview'),
    path('mandados/cartas-adjudicacao/nova/', mandado_views.CartaAdjudicacaoNovaView.as_view(), name='carta_adjudicacao_nova'),
    path('mandados/cartas-adjudicacao/expedir/', mandado_views.CartaAdjudicacaoExpedirView.as_view(), name='carta_adjudicacao_expedir'),
    path('mandados/sync/', mandado_views.MandadoSyncView.as_view(), name='mandado_sync'),
    path('mandados/<int:pk>/', mandado_views.MandadoDetailView.as_view(), name='mandado_detail'),
    path('mandados/<int:pk>/expedir/', mandado_views.MandadoExpedirActionView.as_view(), name='mandado_expedir_action'),
    path('mandados/<int:pk>/solicitar-expedicao/', mandado_views.MandadoSolicitarExpedicaoView.as_view(), name='mandado_solicitar_expedicao'),
    path('mandados/<int:pk>/dispensar/', mandado_views.MandadoDispensarView.as_view(), name='mandado_dispensar'),
    path('mandados/<int:pk>/logs/json/', mandado_views.MandadoLogsJsonView.as_view(), name='mandado_logs_json'),
    path('mandados/<int:pk>/abrir-projudi/', mandado_views.MandadoAbrirProjudiView.as_view(), name='mandado_abrir_projudi'),
    path('mandados/rastrear/', mandado_views.MandadoRastrearView.as_view(), name='mandado_rastrear'),
    path('oficios/rastrear/', mandado_views.OficioRastrearView.as_view(), name='oficio_rastrear'),
    path('rastrear-expedir/', mandado_views.RastrearExpedirView.as_view(), name='rastrear_expedir'),
    path('rastrear-movimentacoes/', mandado_views.RastrearMovimentacoesView.as_view(), name='rastrear_movimentacoes'),
    path('auto-rastrear/toggle/', mandado_views.AutoRastrearToggleView.as_view(), name='auto_rastrear_toggle'),

    # Aba Retornos (GERENCIAMENTO DE RESPOSTAS)
    path('retornos/dashboard/', oficio_views.RetornoDashboardView.as_view(), name='retorno_dashboard'),
    path('retornos/lista/', oficio_views.RetornoListView.as_view(), name='retorno_list'),
    path('retornos/<int:pk>/', oficio_views.RetornoDetailView.as_view(), name='retorno_detail'),
    path('retornos/<int:pk>/processar/', oficio_views.RetornoProcessarView.as_view(), name='retorno_processar'),
    path('retornos/<int:pk>/juntar-resposta/', oficio_views.RetornoJuntarRespostaView.as_view(), name='retorno_juntar_resposta'),
    path('retornos/importar/', oficio_views.RetornoImportarView.as_view(), name='retorno_importar'),
    path('retornos/juntar-todos/', oficio_views.RetornoJuntarTodosView.as_view(), name='retorno_juntar_todos'),

    # Aba Cumprimentos (NOVO FLUXO — atos de secretaria)
    path('cumprimentos/dashboard/', cumprimento_views.CumprimentoDashboardView.as_view(), name='cumprimento_dashboard'),
    path('cumprimentos/lista/', cumprimento_views.CumprimentoListView.as_view(), name='cumprimento_list'),
    path('cumprimentos/sync/', cumprimento_views.CumprimentoSyncView.as_view(), name='cumprimento_sync'),
    path('cumprimentos/<int:pk>/', cumprimento_views.CumprimentoDetailView.as_view(), name='cumprimento_detail'),
    path('cumprimentos/<int:pk>/executar/', cumprimento_views.CumprimentoExecutarView.as_view(), name='cumprimento_executar'),
    path('cumprimentos/<int:pk>/expedir-rapido/', cumprimento_views.CumprimentoExpedirRapidoView.as_view(), name='cumprimento_expedir_rapido'),
    path('cumprimentos/<int:pk>/dispensar/', cumprimento_views.CumprimentoDispensarView.as_view(), name='cumprimento_dispensar'),
    path('cumprimentos/executar-todos/', cumprimento_views.CumprimentoBatchView.as_view(), name='cumprimento_batch'),
    path('cumprimentos/<int:pk>/logs/json/', cumprimento_views.CumprimentoLogsJsonView.as_view(), name='cumprimento_logs_json'),

    # Aba Certidões (separadas por origem: petição x movimentação)
    path('calendario/', calendario_views.CalendarioForenseView.as_view(), name='calendario_forense'),
    path('calendario/dados/', calendario_views.CalendarioDadosView.as_view(), name='calendario_dados'),
    path('calendario/calcular/', calendario_views.CalcularPrazoView.as_view(), name='calcular_prazo'),
    path('calendario/marcar/', calendario_views.MarcarDiaView.as_view(), name='marcar_dia'),
    path('calendario/remover/', calendario_views.RemoverDiaView.as_view(), name='remover_dia'),
    path('certidoes/', certidao_views.CertidaoHubView.as_view(), name='certidao_hub'),
    path('certidoes/dashboard/', certidao_views.CertidaoDashboardView.as_view(), name='certidao_dashboard'),
    path('certidoes/credito/nova/', certidao_credito_views.CertidaoCreditoView.as_view(), name='certidao_credito_nova'),
    path('certidoes/rags/', certidao_views.RagCertidaoListView.as_view(), name='rag_certidoes'),
    path('certidoes/rags/nova/', rag_certidao_views.RagCertidaoCreateView.as_view(), name='rag_certidao_nova'),
    path('certidoes/rags/simples/nova/', rag_certidao_views.NovaRagMovimentacaoView.as_view(), name='rag_movimentacao_nova'),
    path('certidoes/tabela/', certidao_views.CertidaoTabelaView.as_view(), name='certidao_tabela'),
    path('certidoes/registros/<int:pk>/', certidao_views.CertidaoRegistroDetailView.as_view(), name='certidao_registro_detail'),
    path('certidoes/transito-julgado/', transito_julgado_views.TransitoJulgadoView.as_view(), name='transito_julgado'),
    path('certidoes/transito-julgado/criar/', transito_julgado_views.TransitoJulgadoCriarView.as_view(), name='transito_julgado_criar'),
    path('certidoes/transito-julgado/certidao/', transito_julgado_views.TransitoJulgadoCertidaoView.as_view(), name='transito_julgado_certidao'),
    path('certidoes/modelos/', certidao_modelo_views.CertidaoModeloListView.as_view(), name='certidao_modelos'),
    path('certidoes/modelos/novo/', certidao_modelo_views.CertidaoModeloCreateView.as_view(), name='certidao_modelo_novo'),
    path('certidoes/modelos/<int:pk>/editar/', certidao_modelo_views.CertidaoModeloUpdateView.as_view(), name='certidao_modelo_editar'),
    path('certidoes/modelos/<int:pk>/preview/', certidao_modelo_views.CertidaoModeloPreviewView.as_view(), name='certidao_modelo_preview'),
    path('certidoes/modelos/<int:pk>/duplicar/', certidao_modelo_views.CertidaoModeloDuplicarView.as_view(), name='certidao_modelo_duplicar'),
    path('certidoes/modelos/<int:pk>/toggle/', certidao_modelo_views.CertidaoModeloToggleView.as_view(), name='certidao_modelo_toggle'),
    path('certidoes/rastrear-rag/', certidao_views.CertidaoRastrearRagView.as_view(), name='certidao_rastrear_rag'),
    path('certidoes/rag/gerar/', certidao_views.CertidaoGerarViaRagView.as_view(), name='certidao_gerar_rag'),
    path('certidoes/rag/<int:pk>/executar/', certidao_views.CertidaoExecutarRagView.as_view(), name='certidao_executar_rag'),
    path('certidoes/rag/executar-pendentes/', certidao_views.CertidaoExecutarRagPendentesView.as_view(), name='certidao_executar_rag_pendentes'),
    path('certidoes/peticoes/', certidao_peticao_views.CertidaoPeticaoQueueView.as_view(), name='certidao_peticoes'),
    path('custas/recurso-inominado/', custas_views.CustasRecursoInominadoView.as_view(), name='custas_recurso_inominado'),
    path('custas/fases/', custas_views.CustasFasesView.as_view(), name='custas_fases'),
    path('certidoes/peticoes/certificadas/', certidao_views.CertidaoPeticaoTabelaView.as_view(), name='certidao_peticoes_tabela'),
    path('certidoes/movimentacoes/certificadas/', certidao_views.CertidaoMovimentacaoTabelaView.as_view(), name='certidao_movimentacoes_tabela'),
    path('certidoes/peticoes/gerar/', certidao_peticao_views.CertidaoPeticaoGerarView.as_view(), name='certidao_peticao_gerar'),
    path('certidoes/movimentacoes/gerar/', certidao_peticao_views.CertidaoMovimentacaoGerarView.as_view(), name='certidao_movimentacao_gerar'),
    path('certidoes/movimentacoes/custas/inexistencia/', certidao_peticao_views.CertidaoMovimentacaoCustasView.as_view(), name='certidao_movimentacao_custas'),
    path('certidoes/movimentacoes/decurso-pagamento/', certidao_peticao_views.CertidaoDecursoPagamentoView.as_view(), name='certidao_decurso_pagamento'),
    path('certidoes/movimentacoes/sugerir/', certidao_views.CertidaoSugestaoMovimentacaoView.as_view(), name='certidao_sugestao_movimentacao'),
    path('certidoes/peticoes/<int:pk>/preview/', certidao_peticao_views.CertidaoPeticaoPreviewView.as_view(), name='certidao_peticao_preview'),
    path('certidoes/peticoes/acoes/', certidao_peticao_views.CertidaoAcoesView.as_view(), name='certidao_acoes'),
    path('certidoes/peticoes/juntar-intimar/', certidao_peticao_views.CertidaoPeticaoJuntarIntimarView.as_view(), name='certidao_peticao_juntar_intimar'),

    # Aba Movimentações (NOVO — atos internos via Mov581)
    path('movimentacoes/dashboard/', movimentacao_views.MovimentacaoDashboardView.as_view(), name='movimentacao_dashboard'),
    path('movimentacoes/fila/', movimentacao_views.MovimentacaoFilaView.as_view(), name='movimentacao_fila'),
    path('movimentacoes/lista/', movimentacao_views.MovimentacaoListView.as_view(), name='movimentacao_list'),
    path('movimentacoes/sync/', movimentacao_views.MovimentacaoSyncView.as_view(), name='movimentacao_sync'),
    path('movimentacoes/rag/criar/', rag_certidao_views.CriarRagMovimentacaoView.as_view(), name='movimentacao_criar_rag'),
    path('movimentacoes/rag/executar/', rag_certidao_views.ExecutarRagMovimentacaoView.as_view(), name='executar_rag_movimentacao'),
    path('movimentacoes/rag/observacao/', rag_certidao_views.GerarObservacaoRagView.as_view(), name='gerar_observacao_rag'),
    path('movimentacoes/<int:pk>/', movimentacao_views.MovimentacaoDetailView.as_view(), name='movimentacao_detail'),
    path('movimentacoes/<int:pk>/executar/', movimentacao_views.MovimentacaoExecutarView.as_view(), name='movimentacao_executar'),
    path('movimentacoes/<int:pk>/dispensar/', movimentacao_views.MovimentacaoDispensarView.as_view(), name='movimentacao_dispensar'),
    path('movimentacoes/executar-todos/', movimentacao_views.MovimentacaoBatchView.as_view(), name='movimentacao_batch'),
    path('movimentacoes/<int:pk>/logs/json/', movimentacao_views.MovimentacaoLogsJsonView.as_view(), name='movimentacao_logs_json'),
]
