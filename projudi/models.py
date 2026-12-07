from django.db import models

from base.models import TimeStampedModel, TenantModel, ActiveModel


class ProjudiSession(TenantModel, TimeStampedModel):
    STATUS_CHOICES = [
        ('active', 'Ativa'),
        ('expired', 'Expirada'),
        ('invalid', 'Inválida'),
    ]

    # Sobrescreve tenant do TenantModel para permitir null
    tenant = models.ForeignKey(
        'accounts.Tenant',
        on_delete=models.CASCADE,
        related_name='projudi_sessions',
        null=True,
        blank=True
    )

    user = models.ForeignKey(
        'accounts.User',
        on_delete=models.CASCADE,
        related_name='projudi_sessions'
    )
    cookies = models.JSONField('Cookies', default=dict)
    status = models.CharField('Status', max_length=20, choices=STATUS_CHOICES, default='active')
    last_activity = models.DateTimeField('Última atividade', auto_now=True)
    session_data = models.JSONField('Dados da sessão', default=dict)

    class Meta:
        verbose_name = 'Sessão Projudi'
        verbose_name_plural = 'Sessões Projudi'
        ordering = ['-last_activity']

    def __str__(self):
        return f'Sessão {self.user.email} - {self.status}'

    @property
    def is_valid(self):
        return self.status == 'active'


class Court(TenantModel, TimeStampedModel, ActiveModel):
    name = models.CharField('Nome', max_length=200)
    code = models.CharField('Código', max_length=50, unique=True)
    state = models.CharField('Estado', max_length=2, default='BA')
    projudi_url = models.URLField('URL Projudi', blank=True)

    class Meta:
        verbose_name = 'Tribunal'
        verbose_name_plural = 'Tribunais'
        ordering = ['name']

    def __str__(self):
        return self.name


class Vara(TenantModel, TimeStampedModel, ActiveModel):
    court = models.ForeignKey(
        Court,
        on_delete=models.CASCADE,
        related_name='varas'
    )
    name = models.CharField('Nome', max_length=200)
    code = models.CharField('Código', max_length=50)
    comarca = models.CharField('Comarca', max_length=200)
    address = models.TextField('Endereço', blank=True)
    phone = models.CharField('Telefone', max_length=20, blank=True)
    email = models.EmailField('Email', blank=True)

    class Meta:
        verbose_name = 'Vara'
        verbose_name_plural = 'Varas'
        ordering = ['name']

    def __str__(self):
        return f'{self.name} - {self.comarca}'


class Judge(TenantModel, TimeStampedModel, ActiveModel):
    vara = models.ForeignKey(
        Vara,
        on_delete=models.CASCADE,
        related_name='judges'
    )
    name = models.CharField('Nome', max_length=200)
    email = models.EmailField('Email', blank=True)

    class Meta:
        verbose_name = 'Juiz'
        verbose_name_plural = 'Juízes'
        ordering = ['name']

    def __str__(self):
        return self.name


class OficioRecord(TimeStampedModel):
    STATUS_CHOICES = [
        ('pendente', 'Pendente'),
        ('enviado', 'Enviado'),
        ('juntado', 'Juntado'),
        ('falhou_email', 'Falha no E-mail'),
        ('falhou_juntada', 'Falha na Juntada'),
        ('ignorado', 'Ignorado'),
        ('dispensado', 'Dispensado'),
    ]

    STATUS_RETORNO_CHOICES = [
        ('sem_retorno', 'Sem Retorno'),
        ('recebido', 'Recebido'),
        ('lido', 'Lido'),
        ('processado', 'Processado'),
        ('pendente_acao', 'Pendente de Ação'),
    ]

    processo = models.CharField('Processo (Interno)', max_length=30, db_index=True)
    numero_processo_cnj = models.CharField('Nº Processo (CNJ)', max_length=25, blank=True, db_index=True)
    numero_oficio = models.CharField('Número Ofício', max_length=50, db_index=True)
    email_destino = models.EmailField('E-mail Destino', blank=True)
    assunto = models.CharField('Assunto', max_length=300, blank=True)
    status = models.CharField('Status', max_length=20, choices=STATUS_CHOICES, default='pendente')
    baixado_em = models.DateTimeField('Baixado em', null=True, blank=True)

    # URLs Projudi
    url_oficio = models.URLField('URL Ofício', blank=True)
    url_processo = models.URLField('URL Processo', blank=True)
    url_recebimento = models.URLField('URL Recebimento', blank=True)
    url_baixa = models.URLField('URL Baixa', blank=True)

    # Dados de envio
    msg_id = models.CharField('Message-ID', max_length=200, blank=True)
    data_envio = models.DateField('Data Envio', null=True, blank=True)
    hora_envio = models.TimeField('Hora Envio', null=True, blank=True)

    # Conteúdo extraído (para exibição e fallback)
    texto_html = models.TextField('HTML Ofício', blank=True)

    # Usuário que executou
    user = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='oficios_executados'
    )

    # Campos de RETORNO (resposta por email)
    status_retorno = models.CharField(
        'Status do Retorno',
        max_length=20,
        choices=STATUS_RETORNO_CHOICES,
        default='sem_retorno'
    )
    data_retorno = models.DateTimeField('Data do Retorno', null=True, blank=True)
    remetente_retorno = models.EmailField('Remetente do Retorno', blank=True)
    assunto_retorno = models.CharField('Assunto do Retorno', max_length=300, blank=True)
    conteudo_retorno = models.TextField('Conteúdo do Retorno', blank=True)
    anexos_retorno = models.JSONField('Anexos do Retorno', default=list, blank=True)
    observacao_retorno = models.TextField('Observação do Retorno', blank=True)

    class Meta:
        verbose_name = 'Ofício'
        verbose_name_plural = 'Ofícios'
        ordering = ['-created_at']
        unique_together = ['processo', 'numero_oficio']

    def __str__(self):
        return f'{self.numero_oficio} — {self.processo}'

    @property
    def enviado(self):
        return self.status in ('enviado', 'juntado')

    @property
    def juntado(self):
        return self.status == 'juntado'

    @property
    def pode_enviar(self):
        return self.status in ('pendente', 'falhou_email', 'falhou_juntada')

    @property
    def dispensado(self):
        return self.status == 'dispensado'

    @property
    def baixado(self):
        return self.baixado_em is not None

    @property
    def tem_retorno(self):
        return self.status_retorno != 'sem_retorno'


class OficioLog(TimeStampedModel):
    TIPO_CHOICES = [
        ('info', 'Info'),
        ('envio', 'Envio'),
        ('juntada', 'Juntada'),
        ('erro_email', 'Erro E-mail'),
        ('erro_juntada', 'Erro Juntada'),
        ('resposta', 'Resposta Recebida'),
        ('resumo', 'Resumo IA'),
    ]

    oficio = models.ForeignKey(
        OficioRecord,
        on_delete=models.CASCADE,
        related_name='logs',
        null=True, blank=True,
    )
    tipo = models.CharField('Tipo', max_length=20, choices=TIPO_CHOICES, default='info')
    mensagem = models.TextField('Mensagem')
    detalhes = models.JSONField('Detalhes', default=dict, blank=True)

    class Meta:
        verbose_name = 'Log de Ofício'
        verbose_name_plural = 'Logs de Ofícios'
        ordering = ['-created_at']

    def __str__(self):
        return f'[{self.tipo}] {self.oficio.numero_oficio}'


class MandadoRecord(TimeStampedModel):
    STATUS_CHOICES = [
        ('pendente', 'Pendente'),
        ('expedido', 'Expedido'),
        ('juntado', 'Juntado'),
        ('falha', 'Falha'),
        ('dispensado', 'Dispensado'),
    ]

    processo = models.CharField('Processo (Interno)', max_length=30, db_index=True)
    numero_processo_cnj = models.CharField('Nº Processo (CNJ)', max_length=25, blank=True, db_index=True)
    numero_mandado = models.CharField('Número Mandado', max_length=50, db_index=True)
    status = models.CharField('Status', max_length=20, choices=STATUS_CHOICES, default='pendente')

    # URLs Projudi
    url_mandado = models.URLField('URL Mandado', blank=True)
    url_processo = models.URLField('URL Processo', blank=True)

    # Conteúdo extraído
    parte_nome = models.CharField('Nome da Parte', max_length=200, blank=True)
    texto_html = models.TextField('HTML Mandado', blank=True)

    # Usuário que executou
    user = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='mandados_executados'
    )

    class Meta:
        verbose_name = 'Mandado'
        verbose_name_plural = 'Mandados'
        ordering = ['-created_at']
        unique_together = ['processo', 'numero_mandado']

    def __str__(self):
        return f'{self.numero_mandado} — {self.processo}'

    @property
    def expedido(self):
        return self.status in ('expedido', 'juntado')

    @property
    def juntado(self):
        return self.status == 'juntado'

    @property
    def pode_expedir(self):
        return self.status in ('pendente', 'falha')

    @property
    def dispensado(self):
        return self.status == 'dispensado'


class MandadoLog(TimeStampedModel):
    TIPO_CHOICES = [
        ('info', 'Info'),
        ('expedicao', 'Expedição'),
        ('juntada', 'Juntada'),
        ('erro', 'Erro'),
    ]

    mandado = models.ForeignKey(
        MandadoRecord,
        on_delete=models.CASCADE,
        related_name='logs',
        null=True, blank=True,
    )
    tipo = models.CharField('Tipo', max_length=20, choices=TIPO_CHOICES, default='info')
    mensagem = models.TextField('Mensagem')
    detalhes = models.JSONField('Detalhes', default=dict, blank=True)

    class Meta:
        verbose_name = 'Log de Mandado'
        verbose_name_plural = 'Logs de Mandados'
        ordering = ['-created_at']

    def __str__(self):
        return f'[{self.tipo}] {self.mandado.numero_mandado if self.mandado else "?"}'


class BensEventoAdjudicacao(TimeStampedModel):
    """Transcrição confirmada dos bens de um evento (carta de adjudicação).

    Serve de cache para PDFs digitalizados/manuscritos: na primeira vez o
    usuário confere/edita; nas próximas o formulário já abre preenchido.
    """
    processo = models.CharField('Processo (CNJ)', max_length=25, db_index=True)
    evento = models.CharField('Evento', max_length=20)
    pagina = models.PositiveIntegerField('Página', default=1)
    bens_texto = models.TextField('Bens (texto editável)', blank=True)
    valor_total = models.CharField('Valor total', max_length=50, blank=True)
    valor_extenso = models.CharField('Valor por extenso', max_length=250, blank=True)
    user = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='bens_eventos_adjudicacao',
    )

    class Meta:
        verbose_name = 'Bens de evento (adjudicação)'
        verbose_name_plural = 'Bens de eventos (adjudicação)'
        unique_together = [('processo', 'evento', 'pagina')]
        ordering = ['-updated_at']

    def __str__(self):
        return f'{self.processo} — evento {self.evento}, p. {self.pagina}'


class CumprimentoRecord(TimeStampedModel):
    """Registro de cumprimento de ato de secretaria (não mandado/ofício).

    Análogo a MandadoRecord / OficioRecord, mas para fluxos como:
    - eletronico (DJEN)
    - advogado (intimação ao advogado)
    - email / email_condicional
    - ar (Aviso de Recebimento)
    - mandado_precatorio
    - edital
    - movimentacao_simples (certidões internas)
    """

    FLUXO_CHOICES = [
        ('eletronico', 'Eletrônico (DJEN)'),
        ('advogado', 'Advogado Constituído'),
        ('email', 'E-mail'),
        ('email_condicional', 'E-mail Condicional'),
        ('ar', 'Aviso de Recebimento'),
        ('mandado', 'Mandado'),
        ('mandado_precatorio', 'Mandado Prec.'),
        ('edital', 'Edital'),
        ('movimentacao_simples', 'Movimentação Simples'),
    ]

    STATUS_CHOICES = [
        ('pendente', 'Pendente'),
        ('processando', 'Processando'),
        ('cumprido', 'Cumprido'),
        ('falha', 'Falha'),
        ('dispensado', 'Dispensado'),
    ]

    processo = models.CharField('Processo (Interno)', max_length=30, db_index=True)
    numero_processo_cnj = models.CharField('Nº Processo (CNJ)', max_length=25, blank=True, db_index=True)

    # Fluxo escolhido pelo FluxoDecisor
    fluxo = models.CharField('Fluxo', max_length=25, choices=FLUXO_CHOICES)
    fluxo_justificativa = models.TextField('Justificativa do Fluxo', blank=True)

    # Dados da decisão
    parte_nome = models.CharField('Nome da Parte', max_length=200, blank=True)
    parte_papel = models.CharField('Papel da Parte', max_length=20, blank=True)
    endereco_analisado = models.JSONField('Endereço Analisado', default=dict, blank=True)

    # Comando / ato de origem
    act_verb = models.CharField('Ato', max_length=50, blank=True)
    snippet = models.TextField('Trecho da Decisão', blank=True)

    # Template/Documento gerado
    template_used = models.ForeignKey(
        'processes.DocumentTemplate',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='cumprimentos'
    )
    rag_example = models.ForeignKey(
        'processes.RAGExample',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='cumprimentos_gerados'
    )
    texto_html = models.TextField('HTML Gerado', blank=True)

    # ── Análise de prazo (observação / certidão controladas por JSON) ──
    prazo_info = models.JSONField(
        'Análise de Prazo (JSON)',
        default=dict, blank=True,
        help_text='Resultado serializável do PrazoService '
                  '(último dia, decurso, dias contados/excluídos, modo, djen).',
    )
    observacao_prazo = models.TextField(
        'Observação de Prazo', blank=True,
        help_text='Texto controlado gerado a partir de prazo_info, '
                  'usado na observação do Mov581 e/ou na certidão.',
    )

    # URLs Projudi
    url_processo = models.URLField('URL Processo', max_length=500, blank=True)
    url_movimentacao = models.URLField('URL Movimentação', max_length=500, blank=True)

    # Status
    status = models.CharField('Status', max_length=20, choices=STATUS_CHOICES, default='pendente')

    # Usuário que executou
    user = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='cumprimentos_executados'
    )

    class Meta:
        verbose_name = 'Cumprimento'
        verbose_name_plural = 'Cumprimentos'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.get_fluxo_display()} — {self.processo}'

    @property
    def cumprido(self):
        return self.status == 'cumprido'

    @property
    def pode_executar(self):
        return self.status in ('pendente', 'falha')

    @property
    def dispensado(self):
        return self.status == 'dispensado'


class CumprimentoLog(TimeStampedModel):
    TIPO_CHOICES = [
        ('info', 'Info'),
        ('decisao', 'Decisão'),
        ('execucao', 'Execução'),
        ('erro', 'Erro'),
    ]

    cumprimento = models.ForeignKey(
        CumprimentoRecord,
        on_delete=models.CASCADE,
        related_name='logs',
        null=True, blank=True,
    )
    tipo = models.CharField('Tipo', max_length=20, choices=TIPO_CHOICES, default='info')
    mensagem = models.TextField('Mensagem')
    detalhes = models.JSONField('Detalhes', default=dict, blank=True)

    class Meta:
        verbose_name = 'Log de Cumprimento'
        verbose_name_plural = 'Logs de Cumprimentos'
        ordering = ['-created_at']

    def __str__(self):
        return f'[{self.tipo}] {self.cumprimento_id}'


class AcaoCertidaoAgendada(TimeStampedModel):
    """Ação pós-intimação que será executada depois do prazo."""

    TIPO_CHOICES = [
        ('localizador', 'Colocar no localizador'),
        ('contadoria', 'Remeter à contadoria'),
        ('conclusao', 'Conclusão ao Juiz'),
    ]
    STATUS_CHOICES = [
        ('pendente', 'Pendente'),
        ('executada', 'Executada'),
        ('falha', 'Falha'),
        ('cancelada', 'Cancelada'),
    ]

    registro = models.ForeignKey(
        'projudi.PrazoDjenRecord', on_delete=models.CASCADE,
        related_name='acoes_agendadas')
    tipo = models.CharField('Ação', max_length=20, choices=TIPO_CHOICES)
    data_agendada = models.DateField('Data agendada', db_index=True)
    status = models.CharField(
        'Status', max_length=20, choices=STATUS_CHOICES,
        default='pendente', db_index=True)
    tipo_localizador = models.CharField(
        'Tipo de localizador', max_length=20, blank=True)
    localizador = models.CharField('Localizador', max_length=20, blank=True)
    tipo_conclusao = models.CharField(
        'Tipo de conclusão', max_length=2, blank=True)
    juiz_conclusao = models.CharField(
        'Juiz da conclusão', max_length=20, blank=True)
    observacao = models.TextField('Observação', blank=True)
    erro = models.TextField('Erro', blank=True)
    executado_em = models.DateTimeField(
        'Executado em', null=True, blank=True)
    user = models.ForeignKey(
        'accounts.User', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='acoes_certidao_agendadas')

    class Meta:
        verbose_name = 'Ação agendada de certidão'
        verbose_name_plural = 'Ações agendadas de certidões'
        ordering = ['data_agendada', 'id']

    def __str__(self):
        return f'{self.get_tipo_display()} — {self.registro_id} — {self.data_agendada}'


class MovimentacaoRecord(TimeStampedModel):
    """Registro de movimentação interna no Projudi (Mov581).

    Análogo a MandadoRecord / OficioRecord, mas para atos que
    não geram documento — apenas registram o cumprimento via Mov581.
    """

    CATEGORIA_CHOICES = [
        ('certidao', 'Certidão'),
        ('intimacao', 'Intimação'),
        ('arquivamento', 'Arquivamento'),
        ('publicacao', 'Publicação'),
        ('registro', 'Registro'),
        ('outro', 'Outro'),
    ]

    STATUS_CHOICES = [
        ('pendente', 'Pendente'),
        ('processando', 'Processando'),
        ('cumprido', 'Cumprido'),
        ('falha', 'Falha'),
        ('dispensado', 'Dispensado'),
    ]

    ORIGEM_CHOICES = [
        ('peticao', 'Petição'),
        ('movimentacao', 'Movimentação'),
        ('outro', 'Outro'),
    ]

    processo = models.CharField('Processo (Interno)', max_length=30, db_index=True)
    numero_processo_cnj = models.CharField('Nº Processo (CNJ)', max_length=25, blank=True, db_index=True)

    # Dados do ato
    act_verb = models.CharField('Ato', max_length=50, blank=True,
        help_text='Ex: certifique-se, arquive-se, publique-se, registre-se')
    categoria = models.CharField('Categoria', max_length=20,
        choices=CATEGORIA_CHOICES, default='outro')
    origem = models.CharField(
        'Origem', max_length=20, choices=ORIGEM_CHOICES,
        default='movimentacao', db_index=True,
        help_text='Separa certidões/procedimentos de petições e de movimentações')
    data_movimentacao = models.DateField(
        'Data da Movimentação', null=True, blank=True, db_index=True,
        help_text='Data mostrada na listagem de movimentações do Projudi')
    observacao = models.TextField('Observação', blank=True,
        help_text='Texto a ser registrado como observação da movimentação')

    # Código e descrição da movimentação no Projudi (seqCategoriaMovimentacao)
    codigo_movimentacao = models.CharField(
        'Código Mov.', max_length=10, default='581',
        help_text='Código da categoria no Projudi (ex: 581 = TD - Tipo Documental)')
    descricao_movimentacao = models.CharField(
        'Descrição Mov.', max_length=100, default='Cumprimento de Decisão',
        help_text='Descrição que aparece no campo descCategoriaMovimentacao do Projudi')

    # Parte (se o ato tiver um destinatário)
    parte_nome = models.CharField('Nome da Parte', max_length=200, blank=True)
    parte_papel = models.CharField('Papel da Parte', max_length=20, blank=True)

    # Origem (RAG + template)
    rag_example = models.ForeignKey(
        'processes.RAGExample',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='movimentacoes_geradas'
    )
    template_used = models.ForeignKey(
        'processes.DocumentTemplate',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='movimentacoes'
    )

    # URLs
    url_processo = models.URLField('URL Processo', max_length=500, blank=True)
    url_movimentacao = models.URLField('URL Movimentação', max_length=500, blank=True)

    # Localizador
    localizador = models.CharField('Localizador', max_length=20, blank=True,
        help_text='Código do localizador (ex: 1, 2, 3...)')
    tipo_localizador = models.CharField('Tipo Localizador', max_length=20, blank=True,
        help_text='Tipo de localizador (ex: 1=Cartório, 2=Físico...)')

    # Status
    status = models.CharField('Status', max_length=20, choices=STATUS_CHOICES, default='pendente')

    # Usuário que executou
    user = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='movimentacoes_executadas'
    )

    class Meta:
        verbose_name = 'Movimentação'
        verbose_name_plural = 'Movimentações'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.act_verb or self.get_categoria_display()} — {self.processo}'

    @property
    def cumprido(self):
        return self.status == 'cumprido'

    @property
    def pode_executar(self):
        return self.status in ('pendente', 'falha')

    @property
    def permite_fluxo_observacao(self):
        """11383 de previsão do trânsito: exige escolha do fluxo.

        O fluxo pode ser somente a observação, observação + intimação
        eletrônica, observação + conclusão, ou os dois juntos. Por isso
        não pode ser executado pelo botão genérico.
        """
        return (
            (self.codigo_movimentacao or '') == '11383'
            and 'PREVIS' in (self.descricao_movimentacao or '').upper()
        )

    @property
    def dispensado(self):
        return self.status == 'dispensado'


class MovimentacaoLog(TimeStampedModel):
    TIPO_CHOICES = [
        ('info', 'Info'),
        ('execucao', 'Execução'),
        ('erro', 'Erro'),
    ]

    movimentacao = models.ForeignKey(
        MovimentacaoRecord,
        on_delete=models.CASCADE,
        related_name='logs',
        null=True, blank=True,
    )
    tipo = models.CharField('Tipo', max_length=20, choices=TIPO_CHOICES, default='info')
    mensagem = models.TextField('Mensagem')
    detalhes = models.JSONField('Detalhes', default=dict, blank=True)

    class Meta:
        verbose_name = 'Log de Movimentação'
        verbose_name_plural = 'Logs de Movimentações'
        ordering = ['-created_at']

    def __str__(self):
        return f'[{self.tipo}] {self.movimentacao_id}'


class Feriado(TenantModel, TimeStampedModel, ActiveModel):
    """Feriado ou data especial que NÃO conta como dia útil.

    Usado pelo PrazoService para excluir dias do cômputo de prazos.

    Tipos:
      - fixo: recorre todo ano (só mês/dia importam; o ano é ignorado
        na comparação). Ex: 01/01, 25/12.
      - unico: data pontual (exige ano). Ex: carnaval 04/03/2025.
      - movel: data pontual computada por regra (exige ano). Ex: Sexta
        Santa, Corpus Christi. O campo 'ano' marca em qual ano vale,
        pois a data muda a cada ano.

    'escopo' controla a abrangência: nacional, estadual (BA),
    comarca ou vara específica. Suspensões de âmbito menor (comarca/vara)
    são filtradas por Court/Vara quando o chamador as informa.
    """

    TIPO_CHOICES = [
        ('fixo', 'Fixo (todo ano)'),
        ('unico', 'Data única (ano específico)'),
        ('movel', 'Móvel (data calculada por ano)'),
    ]
    ESCOPO_CHOICES = [
        ('nacional', 'Nacional'),
        ('estadual', 'Estadual (BA)'),
        ('comarca', 'Comarca'),
        ('vara', 'Vara específica'),
    ]

    nome = models.CharField('Nome', max_length=120,
        help_text='Ex: Confraternização Universal, Carnaval, Sexta Santa')
    tipo = models.CharField('Tipo', max_length=10, choices=TIPO_CHOICES,
        default='fixo')
    escopo = models.CharField('Escopo', max_length=10,
        choices=ESCOPO_CHOICES, default='nacional')
    data = models.DateField('Data', null=True, blank=True,
        help_text='Obrigatória p/ tipos "unico" e "movel". Ignorada em "fixo".')
    mes = models.PositiveSmallIntegerField('Mês', null=True, blank=True,
        help_text='Obrigatório p/ "fixo" (1-12).')
    dia = models.PositiveSmallIntegerField('Dia', null=True, blank=True,
        help_text='Obrigatório p/ "fixo" (1-31).')

    # Filtros de escopo estreito (opcionais)
    court = models.ForeignKey(
        'projudi.Court', on_delete=models.CASCADE,
        null=True, blank=True, related_name='feriados',
        help_text='Usar p/ escopo=estadual/comarca/vara.')
    vara = models.ForeignKey(
        'projudi.Vara', on_delete=models.CASCADE,
        null=True, blank=True, related_name='feriados',
        help_text='Usar p/ escopo=vara.')

    observacao = models.TextField('Observação', blank=True)

    class Meta:
        verbose_name = 'Feriado'
        verbose_name_plural = 'Feriados'
        ordering = ['tipo', 'mes', 'dia', 'data']

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.tipo == 'fixo':
            if not (self.mes and self.dia):
                raise ValidationError(
                    'Feriado fixo exige mês e dia.')
        else:
            if not self.data:
                raise ValidationError(
                    'Feriado único/móvel exige a data completa.')

    def as_date(self, ano: int):
        """Devolve a data efetiva no ano informado (p/ tipo fixo)."""
        if self.tipo == 'fixo':
            from datetime import date
            return date(ano, self.mes, self.dia)
        return self.data

    def __str__(self):
        if self.tipo == 'fixo':
            return f'{self.nome} ({self.mes:02d}/{self.dia:02d})'
        return f'{self.nome} ({self.data})'


class SuspensaoPrazo(TenantModel, TimeStampedModel, ActiveModel):
    """Suspensão de prazos (ponto facultativo, greve, recesso local, etc.).

    Diferente do feriado, aqui há um PERÍODO [data_inicio, data_fim]
    (inclusive) em que NENHUM prazo corre — nem dias úteis, nem
    corridos (exceto se marcada como 'parcial').

    Exemplos:
      - Ponto facultativo (dia único): data_inicio == data_fim.
      - Greve do Judiciário: intervalo de vários dias.
      - Recesso local da comarca/vara.
      - Semana de baixa (suspensão administrativa).

    'motivo' é livre; 'escopo' segue a mesma lógica de Feriado.
    """

    TIPO_CHOICES = [
        ('ponto_facultativo', 'Ponto Facultativo'),
        ('greve', 'Greve / Paralisação'),
        ('recesso_local', 'Recesso Local'),
        ('baixa', 'Semana de Baixa'),
        ('outro', 'Outro'),
    ]
    ESCOPO_CHOICES = Feriado.ESCOPO_CHOICES

    nome = models.CharField('Nome', max_length=120,
        help_text='Ex: Ponto Facultativo, Greve Geral, Recesso Comarca X')
    tipo = models.CharField('Tipo', max_length=20, choices=TIPO_CHOICES,
        default='ponto_facultativo')
    escopo = models.CharField('Escopo', max_length=10,
        choices=ESCOPO_CHOICES, default='nacional')
    data_inicio = models.DateField('Data Início (inclusive)')
    data_fim = models.DateField('Data Fim (inclusive)')

    court = models.ForeignKey(
        'projudi.Court', on_delete=models.CASCADE,
        null=True, blank=True, related_name='suspensoes_prazo',
        help_text='Usar p/ escopo=estadual/comarca/vara.')
    vara = models.ForeignKey(
        'projudi.Vara', on_delete=models.CASCADE,
        null=True, blank=True, related_name='suspensoes_prazo',
        help_text='Usar p/ escopo=vara.')

    observacao = models.TextField('Observação', blank=True)

    class Meta:
        verbose_name = 'Suspensão de Prazo'
        verbose_name_plural = 'Suspensões de Prazo'
        ordering = ['data_inicio']

    def __str__(self):
        if self.data_inicio == self.data_fim:
            return f'{self.nome} ({self.data_inicio})'
        return f'{self.nome} ({self.data_inicio} a {self.data_fim})'


class PrazoDjenRecord(models.Model):
    """Memória de cálculo dos prazos DJEN (controle interno, não vai na certidão)."""

    PREPARO_CHOICES = [
        ('gratuidade', 'Gratuidade / assistência judiciária'),
        ('completo', 'Preparo completo'),
        ('incompleto', 'Preparo incompleto'),
        ('nao_pago', 'Não houve preparo'),
        ('nao_verificado', 'Não verificado'),
    ]

    ORIGEM_CHOICES = [
        ('peticao', 'Petição'),
        ('movimentacao', 'Movimentação'),
    ]

    SEGURANCA_CHOICES = [
        ('integral', 'Integral'),
        ('parcial', 'Depósito parcial'),
        ('nenhuma', 'Não houve'),
    ]

    processo = models.CharField(
        'Processo (CNJ)', max_length=25, blank=True, db_index=True)
    processo_url = models.URLField(
        'URL do processo', max_length=500, blank=True)
    parte = models.CharField('Parte', max_length=300, blank=True)
    origem = models.CharField(
        'Origem', max_length=20, choices=ORIGEM_CHOICES,
        default='movimentacao', db_index=True)
    peticao_documento = models.CharField(
        'Documento da petição', max_length=300, blank=True)
    peticao_url = models.URLField(
        'URL da petição', max_length=500, blank=True)
    tipo_prazo = models.CharField('Tipo de prazo', max_length=40, blank=True)
    prazo_dias = models.PositiveSmallIntegerField(
        'Prazo (dias úteis)', default=0)
    data_disponibilizacao = models.DateField(
        'Disponibilização', null=True, blank=True)
    data_disponibilizacao_efetiva = models.DateField(
        'Disponibilização considerada', null=True, blank=True)
    data_publicacao = models.DateField(
        'Publicação DJEN', null=True, blank=True)
    data_inicio_contagem = models.DateField(
        'Início do prazo', null=True, blank=True)
    ultimo_dia = models.DateField('Último dia', null=True, blank=True)
    data_decurso = models.DateField('Decurso/trânsito', null=True, blank=True)
    data_protocolo = models.DateField(
        'Protocolo', null=True, blank=True)
    evento_recurso = models.CharField(
        'Evento do recurso', max_length=20, blank=True)
    evento_origem = models.CharField(
        'Evento de origem', max_length=20, blank=True)
    evento_intimacao = models.CharField(
        'Evento da intimação', max_length=20, blank=True)
    preparo_status = models.CharField(
        'Preparo', max_length=20, choices=PREPARO_CHOICES, blank=True)
    seguranca_juizo = models.CharField(
        'Segurança do juízo', max_length=20,
        choices=SEGURANCA_CHOICES, blank=True)
    tipo_localizador = models.CharField(
        'Tipo de localizador', max_length=20, blank=True)
    localizador = models.CharField(
        'Localizador', max_length=20, blank=True)
    tipo_conclusao = models.CharField(
        'Tipo de conclusão', max_length=2, blank=True)
    juiz_conclusao = models.CharField(
        'Juiz da conclusão', max_length=20, blank=True)
    habilitacao_regular = models.BooleanField(
        'Habilitação regular', null=True, blank=True)
    texto_certidao = models.TextField(
        'Texto da certidão', blank=True)
    tempestivo = models.BooleanField(
        'Tempestivo', null=True, blank=True)
    acoes_fluxo = models.JSONField(
        'Fluxo escolhido', default=list, blank=True,
        help_text='Ações escolhidas na geração: juntar, intimar, '
                  'localizador, contadoria, conclusão, MP.')
    motivo = models.TextField('Memória / motivo', blank=True)
    prazo_info = models.JSONField(
        'Cálculo (JSON)', default=dict, blank=True)
    certidao_path = models.CharField(
        'Arquivo da certidão', max_length=500, blank=True)
    servidor = models.CharField('Servidor', max_length=200, blank=True)
    created_at = models.DateTimeField('Criado em', auto_now_add=True)

    class Meta:
        verbose_name = 'Controle de Prazo DJEN'
        verbose_name_plural = 'Controles de Prazo DJEN'
        ordering = ['-created_at']

    def __str__(self):
        return (
            f'{self.processo or "sem processo"} — {self.tipo_prazo} — '
            f'{self.ultimo_dia or "s/ prazo"}'
        )

    @property
    def status_tempestividade(self):
        if self.tempestivo is True:
            return 'TEMPESTIVO'
        if self.tempestivo is False:
            return 'INTEMPESTIVO'
        return 'SEM PROTOCOLO'


class TransitoRenuncia(models.Model):
    """Renúncia/dispensa manual ao prazo de recurso, por parte."""

    process = models.ForeignKey(
        'processes.Process', on_delete=models.CASCADE,
        related_name='transito_renuncias')
    parte_nome = models.CharField('Parte', max_length=300)
    data = models.DateField('Data da renúncia')
    observacao = models.TextField('Observação', blank=True)
    user = models.ForeignKey(
        'accounts.User', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='transito_renuncias')
    created_at = models.DateTimeField('Criado em', auto_now_add=True)

    class Meta:
        verbose_name = 'Renúncia ao prazo de recurso'
        verbose_name_plural = 'Renúncias ao prazo de recurso'
        ordering = ['-created_at']
        unique_together = ('process', 'parte_nome')

    def __str__(self):
        return f'{self.parte_nome} — {self.data:%d/%m/%Y}'


class TransitoIntimacaoManual(models.Model):
    """Data de intimação informada manualmente (AR/mandado) por parte."""

    MEIO_CHOICES = [
        ('ar', 'AR / Correios'),
        ('mandado', 'Mandado / Oficial'),
        ('outro', 'Outro'),
    ]

    process = models.ForeignKey(
        'processes.Process', on_delete=models.CASCADE,
        related_name='transito_intimacoes_manuais')
    parte_nome = models.CharField('Parte', max_length=300)
    data = models.DateField('Data da intimação')
    evento = models.CharField('Evento', max_length=20, blank=True)
    meio = models.CharField(
        'Meio', max_length=20, choices=MEIO_CHOICES, default='ar')
    observacao = models.TextField('Observação', blank=True)
    user = models.ForeignKey(
        'accounts.User', on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='transito_intimacoes_manuais')
    created_at = models.DateTimeField('Criado em', auto_now_add=True)

    class Meta:
        verbose_name = 'Intimação manual do trânsito'
        verbose_name_plural = 'Intimações manuais do trânsito'
        ordering = ['-created_at']
        unique_together = ('process', 'parte_nome')

    def __str__(self):
        return (
            f'{self.parte_nome} — {self.data:%d/%m/%Y} '
            f'({self.get_meio_display()})')


class AssinaturaParte(TimeStampedModel):
    """Assinatura visual reutilizável de uma parte.

    Guarda o traço capturado na mesa digitalizadora. A assinatura é vinculada
    por CPF quando disponível; sem CPF, exige o processo para evitar
    reaproveitamento indevido entre homônimos.
    """

    ORIGEM_CHOICES = [
        ('tablet', 'Mesa digitalizadora'),
        ('importada', 'Importada'),
    ]

    tenant = models.ForeignKey(
        'accounts.Tenant', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='assinaturas_partes')
    nome = models.CharField('Nome', max_length=200)
    cpf = models.CharField('CPF', max_length=20, blank=True, db_index=True)
    processo = models.CharField(
        'Processo', max_length=30, blank=True, db_index=True)
    imagem = models.TextField('Imagem (data URI)')
    hash = models.CharField('Hash', max_length=64, blank=True)
    consentimento = models.BooleanField('Consentimento', default=True)
    ativo = models.BooleanField('Ativa', default=True)
    origem = models.CharField(
        'Origem', max_length=20, choices=ORIGEM_CHOICES, default='tablet')

    class Meta:
        verbose_name = 'Assinatura de Parte'
        verbose_name_plural = 'Assinaturas de Partes'
        ordering = ['nome']

    def __str__(self):
        return f'{self.nome} ({self.cpf or "sem CPF"})'


class ModeloRequerimento(TimeStampedModel):
    """Modelo reutilizável de requerimento."""

    MODO_ASSINATURA_CHOICES = [
        ('parte', 'Assinatura da parte'),
        ('servidor', 'Só servidor — fé pública'),
        ('ambos', 'Parte + servidor'),
    ]

    tenant = models.ForeignKey(
        'accounts.Tenant', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='modelos_requerimento')
    nome = models.CharField('Nome do modelo', max_length=200)
    descricao = models.CharField('Descrição', max_length=300, blank=True)
    tipo = models.CharField('Tipo', max_length=100, blank=True)
    corpo = models.TextField('Corpo')
    serie = models.CharField(
        'Série periódica', max_length=30, blank=True,
        help_text='Ex.: TET. Se preenchida, cada requerimento recebe número '
                  'sequencial por ano (01/26, 02/26...).')
    modo_assinatura = models.CharField(
        'Modo de assinatura', max_length=20,
        choices=MODO_ASSINATURA_CHOICES, default='parte')
    ativo = models.BooleanField('Ativo', default=True)
    criado_por = models.ForeignKey(
        'accounts.User', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='modelos_requerimento_criados')

    class Meta:
        verbose_name = 'Modelo de Requerimento'
        verbose_name_plural = 'Modelos de Requerimento'
        ordering = ['nome']

    def __str__(self):
        return self.nome


class Requerimento(TimeStampedModel):
    STATUS_CHOICES = [
        ('rascunho', 'Rascunho'),
        ('assinado', 'Assinado'),
        ('gerado', 'Documento gerado'),
        ('juntado', 'Juntado manualmente'),
        ('descartado', 'Descartado'),
    ]
    MODO_ASSINATURA_CHOICES = [
        ('parte', 'Assinatura da parte'),
        ('servidor', 'Só servidor — fé pública'),
        ('ambos', 'Parte + servidor'),
    ]

    tenant = models.ForeignKey(
        'accounts.Tenant', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='requerimentos')
    process = models.ForeignKey(
        'processes.Process', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='requerimentos')
    numero_processo = models.CharField(
        'Processo', max_length=30, db_index=True)
    titulo = models.CharField('Título', max_length=200)
    tipo = models.CharField('Tipo', max_length=100, blank=True)
    corpo = models.TextField('Corpo')
    serie = models.CharField(
        'Série periódica', max_length=30, blank=True, db_index=True)
    numero_sequencial = models.PositiveIntegerField(
        'Número na série', null=True, blank=True)
    ano_sequencial = models.PositiveSmallIntegerField(
        'Ano da série', null=True, blank=True)
    signatarios = models.JSONField('Signatários', default=list, blank=True)
    modo_assinatura = models.CharField(
        'Modo de assinatura', max_length=20,
        choices=MODO_ASSINATURA_CHOICES, default='parte')
    servidor_nome = models.CharField(
        'Servidor responsável', max_length=200, blank=True)
    servidor_cargo = models.CharField(
        'Cargo do servidor', max_length=200, blank=True)
    html_final = models.TextField('HTML final assinado', blank=True)
    status = models.CharField(
        'Situação', max_length=20, choices=STATUS_CHOICES,
        default='rascunho')
    hash = models.CharField('Hash', max_length=64, blank=True)
    criado_por = models.ForeignKey(
        'accounts.User', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='requerimentos_criados')

    class Meta:
        verbose_name = 'Requerimento'
        verbose_name_plural = 'Requerimentos'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.titulo} — {self.numero_processo}'

    @property
    def numero_formatado(self):
        if not self.numero_sequencial or not self.ano_sequencial:
            return ''
        return (
            f'{self.numero_sequencial:02d}/'
            f'{self.ano_sequencial % 100:02d}'
        )


class RequerimentoAssinatura(TimeStampedModel):
    """Cópia da assinatura no momento da assinatura do requerimento.

    A cópia é intencional: se a assinatura salva for atualizada depois, o
    documento antigo não muda.
    """

    requerimento = models.ForeignKey(
        Requerimento, on_delete=models.CASCADE,
        related_name='assinaturas')
    assinatura = models.ForeignKey(
        AssinaturaParte, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='usos')
    nome = models.CharField('Nome', max_length=200)
    cpf = models.CharField('CPF', max_length=20, blank=True)
    imagem = models.TextField('Imagem (data URI)')
    hash = models.CharField('Hash', max_length=64, blank=True)
    assinado_em = models.DateTimeField('Assinado em')
    ip = models.CharField('IP', max_length=64, blank=True)
    user_agent = models.CharField('Dispositivo', max_length=300, blank=True)
    termo = models.TextField('Termo de assinatura', blank=True)

    class Meta:
        verbose_name = 'Assinatura de Requerimento'
        verbose_name_plural = 'Assinaturas de Requerimentos'
        unique_together = [('requerimento', 'nome')]
        ordering = ['nome']

    def __str__(self):
        return f'{self.nome} — {self.requerimento_id}'
