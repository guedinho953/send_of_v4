from django.urls import path
from . import views
from . import oficio_views
from . import mandado_views
from . import cumprimento_views
from . import movimentacao_views
from . import certidao_views
from . import decurso_views
from . import impugnacao_embargos_views
from . import juntar_views
from . import peticoes_views
from . import certidao_modelo_views
from . import certidao_credito_views
from . import transito_julgado_views
from . import calendario_views
from . import processo_snapshot_views
from . import requerimento_views

app_name = 'projudi'

urlpatterns = [
    path('sessao/sincronizar/', views.SyncSessionView.as_view(), name='sync'),
    path('sessao/status/', views.SessionStatusView.as_view(), name='session_status'),
    path('sessao/', views.SyncSessionTemplateView.as_view(), name='sync_session'),
    path('calendario/', calendario_views.CalendarioForenseView.as_view(), name='calendario_forense'),
    path('calendario/dados/', calendario_views.CalendarioDadosView.as_view(), name='calendario_dados'),
    path('calendario/calcular/', calendario_views.CalcularPrazoView.as_view(), name='calcular_prazo'),
    path('calendario/marcar/', calendario_views.MarcarDiaView.as_view(), name='marcar_dia'),
    path('calendario/remover/', calendario_views.RemoverDiaView.as_view(), name='remover_dia'),
    path('movimentacoes/', views.MovimentacoesListView.as_view(), name='movimentacoes'),
    path(
        'processos/importar/',
        processo_snapshot_views.ImportarProcessoView.as_view(),
        name='importar_processo',
    ),
    path(
        'processos/importado/<str:processo>/',
        processo_snapshot_views.ProcessoImportadoView.as_view(),
        name='processo_importado',
    ),
    path(
        'processos/importado/<str:processo>/reconstruido/',
        processo_snapshot_views.ProcessoImportadoHtmlView.as_view(),
        name='processo_importado_html',
    ),
    path(
        'movimentacoes/certidao/gerar/',
        peticoes_views.CertidaoMovimentacaoFilaGerarView.as_view(),
        name='certidao_movimentacao_fila_gerar',
    ),
    path(
        'movimentacoes/rag/criar/',
        certidao_views.CriarRagMovimentacaoView.as_view(),
        name='movimentacao_criar_rag',
    ),
    path(
        'movimentacoes/rag/executar/',
        certidao_views.ExecutarRagMovimentacaoView.as_view(),
        name='executar_rag_movimentacao',
    ),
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
    path('mandados/expedicao/', mandado_views.MandadoExpedicaoView.as_view(), name='mandado_expedicao'),
    path(
        'mandados/cartas-adjudicacao/',
        mandado_views.MandadoExpedicaoView.as_view(tipo='cartaAdju'),
        name='mandado_cartas_adjudicacao',
    ),
    path(
        'mandados/cartas-adjudicacao/nova/',
        mandado_views.CartaAdjudicacaoNovaView.as_view(),
        name='carta_adjudicacao_nova',
    ),
    path(
        'mandados/cartas-adjudicacao/expedir/',
        mandado_views.CartaAdjudicacaoExpedirView.as_view(),
        name='carta_adjudicacao_expedir',
    ),
    path('mandados/expedicao/preview/', mandado_views.MandadoPreviewView.as_view(), name='mandado_preview'),
    path('mandados/lista/', mandado_views.MandadoListView.as_view(), name='mandado_list'),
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
    path('rastrear-movimentacoes-simples/', mandado_views.RastrearMovimentacoesSimplesView.as_view(), name='rastrear_movimentacoes_simples'),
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

    # Dashboard de certidões/prazos DJEN (controle interno)
    path('certidoes/', certidao_views.CertidaoDashboardView.as_view(), name='certidao_dashboard'),
    path(
        'certidoes/transito-julgado/',
        transito_julgado_views.TransitoJulgadoView.as_view(),
        name='transito_julgado',
    ),
    path(
        'certidoes/transito-julgado/criar/',
        transito_julgado_views.TransitoJulgadoCriarView.as_view(),
        name='transito_julgado_criar',
    ),
    path('certidoes/peticoes/', certidao_views.CertidaoPeticaoView.as_view(), name='certidao_peticoes'),
    path(
        'certidoes/peticoes/fila/',
        peticoes_views.CertidaoPeticaoFilaView.as_view(),
        name='certidao_peticoes_fila',
    ),
    path(
        'certidoes/peticoes/fila/gerar/',
        peticoes_views.CertidaoPeticaoFilaGerarView.as_view(),
        name='certidao_peticoes_fila_gerar',
    ),
    path('certidoes/movimentacoes/', certidao_views.CertidaoMovimentacaoView.as_view(), name='certidao_movimentacoes'),
    path(
        'certidoes/credito/nova/',
        certidao_credito_views.CertidaoCreditoView.as_view(),
        name='certidao_credito_nova',
    ),
    path(
        'certidoes/movimentacoes/decurso-pagamento/',
        decurso_views.CertidaoDecursoPagamentoView.as_view(),
        name='certidao_decurso_pagamento',
    ),
    path(
        'certidoes/movimentacoes/impugnacao-embargos/',
        impugnacao_embargos_views.CertidaoImpugnacaoEmbargosView.as_view(),
        name='certidao_impugnacao_embargos',
    ),
    path(
        'certidoes/movimentacoes/sugerir/',
        certidao_views.CertidaoSugestaoMovimentacaoView.as_view(),
        name='certidao_sugestao_movimentacao',
    ),
    path(
        'certidoes/modelos/',
        certidao_modelo_views.CertidaoModeloListView.as_view(),
        name='certidao_modelos',
    ),
    path(
        'certidoes/modelos/novo/',
        certidao_modelo_views.CertidaoModeloCreateView.as_view(),
        name='certidao_modelo_novo',
    ),
    path(
        'certidoes/modelos/<int:pk>/editar/',
        certidao_modelo_views.CertidaoModeloUpdateView.as_view(),
        name='certidao_modelo_editar',
    ),
    path(
        'certidoes/modelos/<int:pk>/preview/',
        certidao_modelo_views.CertidaoModeloPreviewView.as_view(),
        name='certidao_modelo_preview',
    ),
    path(
        'certidoes/modelos/<int:pk>/duplicar/',
        certidao_modelo_views.CertidaoModeloDuplicarView.as_view(),
        name='certidao_modelo_duplicar',
    ),
    path(
        'certidoes/modelos/<int:pk>/toggle/',
        certidao_modelo_views.CertidaoModeloToggleView.as_view(),
        name='certidao_modelo_toggle',
    ),
    path(
        'certidoes/rags/',
        certidao_views.RagCertidaoListView.as_view(),
        name='rag_certidoes',
    ),
    path(
        'certidoes/rags/nova/',
        certidao_views.RagCertidaoCreateView.as_view(),
        name='rag_certidao_nova',
    ),
    path('certidoes/<int:pk>/', certidao_views.CertidaoDetailView.as_view(), name='certidao_detail'),
    path(
        'certidoes/<int:pk>/juntar-intimar/',
        juntar_views.CertidaoJuntarIntimarView.as_view(),
        name='certidao_juntar_intimar',
    ),
    path('certidoes/<int:pk>/preview/', certidao_views.CertidaoPreviewView.as_view(), name='certidao_preview'),

    # Aba Movimentações (NOVO — atos internos via Mov581)
    path('movimentacoes/dashboard/', movimentacao_views.MovimentacaoDashboardView.as_view(), name='movimentacao_dashboard'),
    path('movimentacoes/fila/', movimentacao_views.MovimentacaoFilaView.as_view(), name='movimentacao_fila'),
    path('movimentacoes/lista/', movimentacao_views.MovimentacaoListView.as_view(), name='movimentacao_list'),
    path('movimentacoes/sync/', movimentacao_views.MovimentacaoSyncView.as_view(), name='movimentacao_sync'),
    path('movimentacoes/<int:pk>/', movimentacao_views.MovimentacaoDetailView.as_view(), name='movimentacao_detail'),
    path('movimentacoes/<int:pk>/executar/', movimentacao_views.MovimentacaoExecutarView.as_view(), name='movimentacao_executar'),
    path('movimentacoes/<int:pk>/intimar/', movimentacao_views.MovimentacaoIntimarView.as_view(), name='movimentacao_intimar'),
    path('movimentacoes/<int:pk>/dispensar/', movimentacao_views.MovimentacaoDispensarView.as_view(), name='movimentacao_dispensar'),
    path('movimentacoes/executar-todos/', movimentacao_views.MovimentacaoBatchView.as_view(), name='movimentacao_batch'),
    path('movimentacoes/<int:pk>/logs/json/', movimentacao_views.MovimentacaoLogsJsonView.as_view(), name='movimentacao_logs_json'),

    # Requerimentos e assinaturas de partes
    path(
        'requerimentos/',
        requerimento_views.RequerimentoListView.as_view(),
        name='requerimentos',
    ),
    path(
        'requerimentos/modelos/',
        requerimento_views.ModeloRequerimentoListView.as_view(),
        name='modelos_requerimento',
    ),
    path(
        'requerimentos/novo/',
        requerimento_views.RequerimentoCreateView.as_view(),
        name='requerimento_novo',
    ),
    path(
        'requerimentos/<int:pk>/',
        requerimento_views.RequerimentoDetailView.as_view(),
        name='requerimento_detail',
    ),
    path(
        'requerimentos/<int:pk>/duplicar/',
        requerimento_views.RequerimentoDuplicarView.as_view(),
        name='requerimento_duplicar',
    ),
    path(
        'requerimentos/<int:pk>/assinar/',
        requerimento_views.RequerimentoAssinarView.as_view(),
        name='requerimento_assinar',
    ),
    path(
        'requerimentos/<int:pk>/gerar/',
        requerimento_views.RequerimentoGerarView.as_view(),
        name='requerimento_gerar',
    ),
    path(
        'requerimentos/<int:pk>/documento/',
        requerimento_views.RequerimentoDocumentoView.as_view(),
        name='requerimento_documento',
    ),
]

