# Entrega — modalidade CIAP de acompanhamento da transação penal

Data: 04/12/2026

## Objetivo

Criar a modalidade de ofício:

```text
Ofício CIAP — Solicitação de Informações sobre Cumprimento
```

para pedir ao CIAP informações sobre o efetivo cumprimento da transação
penal pelo beneficiário/cumpridor.

Modelo de texto utilizado:

```text
De ordem do Excelentíssimo Senhor Juiz de Direito da 2ª Vara do Sistema
dos Juizados Especiais da Comarca de Paulo Afonso, Dr. Martinho Ferraz da
Nóbrega Júnior, solicitamos, no prazo de 5 (cinco) dias, informações
acerca do efetivo cumprimento da transação penal pelo(a) beneficiário(a)
Sr.(a) [NOME], portador(a) do RG/CPF nº [DOCUMENTO], filho(a) de [PAI]
e [MÃE].
```

O documento inclui o endereço/e-mail do CIAP e o bloco de destinatário
com:

```text
CENTRAL INTEGRADA DE ALTERNATIVAS PENAIS PAULO AFONSO
Avenida Apolônio Sales, 1059, SL 207 Gráfica dos Padres
BAIRRO: CENTRO
48.601-195 - PAULO AFONSO/BA
```

## Importação de ofícios assinados

O extrator reconhece tanto o layout antigo (`650px/Tahoma`) quanto o
layout atual do Projudi (`Times New Roman/max-width:750px`).

Também normaliza números como:

```text
Ofício nº 265 - SEC → 265/2026- SEC
```

Com isso, a sincronização consegue importar os ofícios recém-assinados e
deixá-los como **pendentes**, disponíveis para envio.

## Juntada de retorno e sessão expirada

A verificação da juntada não presume mais sucesso quando a página não tem
formulário nem mensagem de erro.

Agora só confirma a juntada quando há:

- redirecionamento para `DadosProcesso`/`Historico`;
- mensagem de movimentação incluída ou operação realizada.

Se a página informar sessão expirada, login ou não tiver confirmação
positiva, o retorno permanece pendente e o erro fica registrado no log.

Também foi feita uma auditoria nos retornos recentes: os ofícios
249/2026 e 252/2026 estavam como processados, mas não tinham a juntada
no Projudi. Voltaram para **recebido**, disponíveis para nova juntada.
O 251/2026 foi confirmado como realmente juntado.

## Como o fluxo identifica a pessoa

O sistema usa o despacho mais recente do processo (normalmente o último
despacho, que gerou a pendência do ofício) e reconhece a modalidade pelos
trechos:

```text
efetivo cumprimento da transação penal
cumpridor(a) NOME
```

Na lista de ofícios do Projudi, o CIAP é procurado pelo nome completo:

```text
CENTRAL INTEGRADA DE ALTERNATIVAS PENAIS PAULO AFONSO
```

Isso vale tanto para o encaminhamento inicial quanto para a solicitação
de informações. Também é possível forçar a modalidade na expedição por
tipo:

```text
CIAP - SOLICITAÇÃO DE INFORMAÇÕES SOBRE CUMPRIMENTO
```

O nome extraído é usado para localizar a `Party` do processo. Se faltarem
RG, CPF ou filiação, o fluxo consulta a capa cadastral (`DadosParte`)
e, como fallback, a qualificação do evento 1 (TCO/boletim).

No processo de exemplo, o cadastro do cumpridor ITALO possui apenas
CPF e nome da mãe; RG e nome do pai estão em branco no Projudi. Nesses
casos, o ofício preenche somente os campos disponíveis.

Também foi corrigido o caso de processos importados sem `projudi_url`:
a URL da lista é gravada no processo antes de consultar a capa/evento 1.

## Fluxos adaptados

- `expedir_rapido.py` — execução por RAG/sequência.
- `expedir_oficios_por_tipo.py` — expedição em lote pelo dashboard.
- `expedir_humanizado.py` — expedição do Ofício CIAP por CNJ/fila.
- `projudi/oficio_views.py` — coleta de processos CIAP, incluindo a nova
  modalidade.
- `templates/projudi/oficio_dashboard.html` — novo tipo selecionável.

## RAG 2645

A RAG local:

```text
2645 — OFICIO CIAP - SOLICITANDO INFORMAÇÕES
```

foi configurada com a sequência:

```json
[
  {
    "tipo": "oficio",
    "template_id": "<id do novo modelo>"
  }
]
```

A migração `processes/0054_rag_ciap_cumprimento.py` atualiza essa RAG
quando ela existir. Em outro computador, se a RAG não existir, basta
criar uma RAG com o despacho e vincular o modelo
`Ofício CIAP — Solicitação de Informações sobre Cumprimento`.

## Migrações

```text
processes/0053_oficio_ciap_cumprimento_transacao.py
processes/0054_rag_ciap_cumprimento.py
```

## Testes

```text
116 testes OK
```

Inclui testes de:

- reconhecimento da modalidade;
- extração do cumpridor do texto do despacho;
- não confusão com a homologação inicial da transação;
- preenchimento de RG/CPF/filiação a partir da parte do processo;
- geração do HTML com o nome correto.

## Instalação

```bat
python manage.py migrate
python manage.py check
python manage.py test projudi.tests
```

Depois, gerar o ofício novamente para conferir o modelo novo.
