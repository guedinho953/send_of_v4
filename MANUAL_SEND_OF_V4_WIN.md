# Manual do Send of v4 — Windows

Manual rápido para retomar o projeto em outro PC, entender os códigos
importantes e implementar novas funcionalidades sem quebrar os fluxos que já
funcionam.

> **Regra de ouro:** nada é juntado, intimado ou concluído no Projudi sem
> conferência e confirmação. A tela de prévia/plano existe para isso.

---

## 1. Caminhos usados

| Item | Caminho |
| --- | --- |
| Projeto principal | `D:\send_of_v4_win` |
| Portátil (código) | `D:\send_of_v4_portable_win\app` |
| Pendrive (quando presente) | `F:\send_of_v4_win` e `F:\send_of_v4_portable_win\app` |
| Banco local | `D:\send_of_v4_win\db.sqlite3` |
| Certidões geradas | `D:\send_of_v4_win\var\` |
| Cookies do Projudi | valor de `PROJUDI_COOKIES_FILE` no `.env` |
| Ambiente virtual | `D:\send_of_v4_win\.venv` |

---

## 2. Primeira execução em outro PC

### 2.1 Instalar

1. Instalar **Python 3.12** (o projeto foi usado com 3.12.10).
2. Instalar **Git**.
3. Instalar o **Firefox** usado pelo Playwright.
4. Copiar a pasta do projeto para `D:\send_of_v4_win`.

### 2.2 Criar o ambiente virtual

```powershell
cd D:\send_of_v4_win
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-windows.txt
```

Se o PowerShell bloquear a ativação:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### 2.3 Copiar arquivos que não ficam no Git

Copiar **manualmente e com segurança** do PC antigo:

- `.env`
- `db.sqlite3` (se for usar o mesmo banco)
- cookies do Projudi, se existirem no caminho configurado
- pasta `var/` (certidões já geradas), se quiser manter o histórico visual

Nunca commitar `.env`, cookies, senhas, chaves de API ou banco de dados.

### 2.4 Migrar e validar

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Acessar: `http://127.0.0.1:8000`

### 2.5 Playwright/Firefox

Se o Playwright reclamar do navegador:

```powershell
.\.venv\Scripts\python.exe -m playwright install firefox
```

Conferir no `.env`:

- `PLAYWRIGHT_FIREFOX_EXECUTABLE`
- `FIREFOX_PATH`
- `FIREFOX_PROFILE`
- `PLAYWRIGHT_HEADLESS`

### 2.6 Sessão do Projudi

O sistema depende de sessão autenticada no Projudi. Se expirar:

- usar o fluxo de captura de cookies do projeto (`CAPTURAR_COOKIES.bat` ou a
  tela de sessão do Projudi);
- conferir o caminho em `PROJUDI_COOKIES_FILE`;
- testar uma leitura simples antes de executar qualquer movimentação.

---

## 3. Variáveis do `.env` (somente os nomes)

Nunca colar os valores em documentação, chat ou commit.

```text
ALLOWED_HOSTS
CSRF_TRUSTED_ORIGINS
DATABASE_URL
DEBUG
SECRET_KEY
PROJUDI_COOKIES_FILE
PROJUDI_DOMAIN
PLAYWRIGHT_FIREFOX_EXECUTABLE
PLAYWRIGHT_HEADLESS
FIREFOX_PATH
FIREFOX_PROFILE
EMAIL_BACKEND
EMAIL_HOST
EMAIL_HOST_USER
EMAIL_HOST_PASSWORD
EMAIL_PORT
EMAIL_USE_TLS
CELERY_BROKER_URL
CELERY_RESULT_BACKEND
OPENAI_API_KEY
GOOGLE_OFICIOS_DOC_ID
GOOGLE_OFICIOS_DOC_URL
GOOGLE_OFICIOS_TABLE_INDEX
GOOGLE_OFICIOS_WEBHOOK_TOKEN
GOOGLE_OFICIOS_WEBHOOK_URL
GOOGLE_SERVICE_ACCOUNT_FILE
QWEN_MODEL_PATH
QWEN_SERVER_URL
```

Banco local atual: **SQLite** (`db.sqlite3`).
Se `DATABASE_URL` apontar para PostgreSQL, subir o banco antes de migrar.

---

## 4. Comandos do dia a dia

```powershell
# Ativar ambiente
.\.venv\Scripts\Activate.ps1

# Verificar o projeto
python manage.py check

# Ver migrations pendentes
python manage.py showmigrations

# Aplicar migrations
python manage.py migrate

# Rodar o servidor
python manage.py runserver 127.0.0.1:8000

# Testes principais (29/11/2026: 56 testes OK)
python manage.py test test_juntar_intimar test_peticoes_fila_views test_certidao_modelos test_cumprimento_simples
python test_prazo_djen.py

# Shell do Django
python manage.py shell
```

---

## 5. Mapa das partes importantes

### 5.1 Movimentações e juntada

| Arquivo | Responsabilidade |
| --- | --- |
| `projudi/movimentacao_service.py` | Executa movimentações no Projudi via Playwright/requests. Contém 581, 11383, 848, intimação, conclusão e contadoria. |
| `projudi/movimentacao_views.py` | Execução pela fila/detalhe, escolha de fluxo da 11383, lote. |
| `projudi/juntar_service.py` | Monta o plano de juntada, observação, intimação e conclusão. |
| `projudi/juntar_views.py` | Tela Juntar/Intimar, ações e confirmação. |
| `projudi/acoes_agendadas.py` | Ações pós-intimação (localizador, contadoria, conclusão). |
| `expedir_rapido.py` | Executa a sequência da RAG (movimentação, localizador, contadoria, intimação) e escolhe o fluxo do inominado. |
| `projudi_client.py` | Cliente HTTP/Selenium do Projudi; paginação de movimentações (`obter_paginas_movimentacoes`). |
| `processes/rag_movimentacao.py` | Define o que é RAG de movimentação simples (sem certidão/mandado/ofício/AR). |
| `processes/management/commands/configurar_rag_intimacao_simples.py` | Grava a configuração da RAG de intimação no banco de outro PC. |

### 5.2 Certidões, prazos e RAGs

| Arquivo | Responsabilidade |
| --- | --- |
| `projudi/prazo_service.py` | Cálculo de prazos, dias úteis, DJEN, recesso, feriados e motivos dos dias excluídos. |
| `projudi/transito_julgado_service.py` | Trânsito por parte, sentença, DJEN, revelia, renúncia e art. 436 do CPC. |
| `projudi/transito_julgado_views.py` | Prévia de trânsito, previsão, renúncia e certidões. |
| `projudi/peticoes_views.py` | Fila de Petições e Movimentações; geração de certidões. |
| `projudi/certidao_views.py` | Dashboard/detalhe de certidões e exibição dos dias excluídos. |
| `projudi/certidao_sugestao.py` | Sugestão por RAG, similaridade e alternativas. |
| `projudi/certidao_layout.py` | Layouts HTML das certidões. |
| `projudi/processo_lookup.py` | Localiza o processo no Projudi pelo CNJ e descobre o `numeroProcesso`. |
| `projudi/assinantes_certidao.py` | Assinantes, cargos e resolução do nome/cargo. |
| `projudi/partes_inominado.py` | Extração e normalização das partes do recurso inominado. |

### 5.3 Modelos e templates

| Arquivo | Responsabilidade |
| --- | --- |
| `projudi/models.py` | `MovimentacaoRecord`, `PrazoDjenRecord`, `TransitoRenuncia`, `Feriado`, `SuspensaoPrazo`. |
| `processes/models.py` | `DocumentTemplate`, `RAGExample`, `Process`, `Party`, `GeneratedDocument`. |
| `templates/projudi/certidao_juntar_intimar.html` | Plano e execução de juntar/intimar. |
| `templates/projudi/certidao_detail.html` | Dias contados/excluídos, preview e logs. |
| `templates/projudi/transito_julgado_preview.html` | Partes, previsão, renúncia e opções de fluxo. |
| `templates/projudi/movimentacoes_list.html` | Fila de movimentações e geração de certidão. |
| `templates/projudi/certidao_peticoes_fila.html` | Fila de Petições e geração de certidão. |

---

## 6. Códigos e seletores importantes do Projudi

### 6.1 Códigos de movimentação

| Código | Uso |
| --- | --- |
| `581` | TD / Tipo Documental. Para **intimação**, o Tipo de Documento no grid precisa ser **`Intimação`** (valor `5` no select `codTipoDocumento`). Para certidão/observação, usar o tipo correspondente. |
| `11383` | Cumprimento de Ofício / observação direta. Usado na previsão de trânsito e conclusão/contadoria. |
| `848` | Trânsito em Julgado (Mov848), por parte ou por polo. |
| `493` | Vistas ao Ministério Público. |

> **Regra prática do 581:** 581 com Tipo de Documento diferente de
> `Intimação` não intima; ele só registra a movimentação. No fluxo automático,
> use o passo `intimacao_eletronica` (ele abre o grid, seleciona `Intimação`,
> abre o painel Autoras/Rés e conclui).

### 6.2 Conclusão

- Tipo `18` = Embargos de Execução (usado por padrão).
- Juiz padrão `41201` = MARTINHO FERRAZ DA NOBREGA JUNIOR.
- Outros tipos disponíveis: 1 Despacho, 2 Decisão, 3 Sentença, 5 Decisão
  Urgente, 17 Embargos de Declaração, 19 Sentença Extintiva, 22 Exceção de
  Pré-executividade.

### 6.3 Intimação

- Prazo no Projudi: `5` dias → código `2`; `10` dias → `3`; `15` dias → `4`.
- Motivo padrão: `3`.
- Painel: `#imgBotao_painelIntimacao`.
- Abas: `#Autoras` e `#Res`.
- Motivo/prazo: `#codMotivoAutor`, `#codPrazoAutor`, `#codMotivoReu`,
  `#codPrazoReu`.
- Partes individuais: `input[name="partesAutora"]` e
  `input[name="partesRe"]`.
- Tipo de Documento no grid do 581: `select[name="codTipoDocumento"]`
  (selecionar pelo rótulo **`Intimação`**, não por valor fixo).
- Botão Concluir: `#Concluir` (input type=image; clicar com
  `position={'x':5,'y':5}` e ter fallback de `form.submit()`).

**Fluxo genérico da intimação (o mesmo do recurso inominado):**

1. Abrir `MovimentarProcesso?numeroProcesso=<interno>`.
2. Clicar em **Movimentar Genericamente**.
3. Injetar `581` em `#seqCategoriaMovimentacao`.
4. Clicar em `#btnBuscaMovimentacao` e selecionar **Intimação** no
   `codTipoDocumento`.
5. Preencher `#observacao`.
6. Abrir `#imgBotao_painelIntimacao`.
7. Na aba do polo (`#Autoras`/`#Res`), preencher motivo e prazo.
8. Se for intimação individual, desmarcar o polo inteiro e marcar só as
   partes eletrônicas (`partesAutora`/`partesRe`).
9. Clicar em `#Concluir` e conferir a mensagem
   **“Processo movimentado com sucesso.”** ou o redirecionamento para
   `DadosProcesso`/`Historico`.

**Fluxo por análise (`MovimentarAnalise?codAnalise=...`):** continua
disponível para RAGs que precisam retirar a análise da fila. Para
movimentação simples, o padrão é o fluxo genérico acima, porque é o que
seleciona corretamente o Tipo de Documento = Intimação e é o mesmo usado
no recurso inominado.

**Não confundir:** clicar em “Concluir” não é prova de sucesso. O sistema
só deve marcar sucesso quando `_intimacao_confirmada` encontrar
“Processo movimentado com sucesso” ou navegação para
`DadosProcesso`/`Historico`.

### 6.4 Conclusão na tela

- Botão do painel: `#imgBotao_panelConclusao`.
- Radio: `input[name="conclusao"]`.
- Juiz: `#loginConclusaoPessoal`.

### 6.5 Busca e campos da movimentação

- Buscar movimentação: `#btnBuscaMovimentacao`.
- Código: `#seqCategoriaMovimentacao`.
- Descrição: `#descCategoriaMovimentacao`.
- Observação: `#observacao`.
- Concluir: `#Concluir`.

**11383 de previsão:** clicar em `#btnBuscaMovimentacao` para o Projudi
preencher “Ato ordinatório”. Nas demais 11383, a descrição é injetada
diretamente.

**11383 não usa painel de cumprimento.** Não clicar em
`#btnAddCumprimento` nem abrir `divPanelCumprimento` nesse fluxo.

---

## 7. Regras de negócio já implementadas

- **Nunca juntar automaticamente.** Gerar prévia/plano e confirmar.
- **848** somente quando todas as partes estiverem transitadas ou tiverem
  renunciado.
- Ainda não transitado: **11383** com observação de previsão.
- **11383 de previsão** aceita fluxos:
  - só juntar observação;
  - observação + intimação eletrônica;
  - observação + conclusão;
  - observação + intimação + conclusão.
- Intimação individual: somente partes com intimação eletrônica.
- Conclusão só no fluxo “juntar observação + conclusão”.
- **Trânsito por parte**, com DJEN e regra do 1º dia útil.
- Réu revel sem advogado conta da publicação da sentença no Projudi, a partir
  do 1º dia útil.
- Citar **art. 436 do CPC** na explicação do trânsito.
- **Embargos de Declaração não acolhidos** passam a ser a decisão considerada
  para o trânsito (a última decisão da fase).
- Renúncia ao prazo recursal: detectar em petições, permitir formulário manual
  e gerar certidão própria.
- Evitar falso positivo de renúncia em procuração/substabelecimento.
- Similaridade mínima configurável por RAG; mostrar as 3 melhores opções.

---

## 7.1 RAGs de movimentação simples

As RAGs de movimentação simples executam passos `movimentacao`
(581/11383), `localizar` (altera o localizador do processo), `contadoria`
(11383 + envio ao contador) e, quando necessário, `intimacao_eletronica`
sem AR/mandado/ofício/certidão.

Para a intimação eletrônica funcionar pela fila, a RAG precisa do passo
`intimacao_eletronica`. Em **movimentação simples**, usar
`"fluxo": "movimentar"`: o código abre o `MovimentarProcesso` genérico,
seleciona `581` + Tipo de Documento = `Intimação`, abre o painel
Autoras/Rés e conclui — o mesmo caminho do recurso inominado.

O fluxo `"analisar"` (link `MovimentarAnalise?codAnalise=...`) continua
válido para RAGs que precisam remover a análise da fila, mas não é o
padrão de movimentação simples.

### Exportar do PC do master para JSON

Se o master tiver **SQLite**, rodar (não precisa de Django):

```powershell
python exportar_rags_movimentacao_json.py `
  --sqlite "C:\caminho\do\master\db.sqlite3" `
  --output rags_movimentacao.json
```

Se o master tiver só **dump PostgreSQL** (`.sql.gz`):

```powershell
python exportar_rags_movimentacao_dump.py `
  --dump "F:\Ivan Guedes\send_of_v4_backup_2026-08-21\backups\sendof_20260821_194802.sql.gz" `
  --output rags_movimentacao_simples.json
```

O exportador de dump extrai somente sequências de movimentação/localizador
(sem certidão, mandado, ofício, intimação ou AR, por padrão).

No backup `sendof_20260821_194802.sql.gz` foram encontradas **108 RAGs**;
destas, **9** são de movimentação/localizador simples e já foram importadas
para o banco local. As demais envolvem intimação, mandado, ofício, certidão,
solicitação de expedição ou sequência vazia.

O JSON leva os despachos, textos de matching, documentos, partes e a
`sequencia_cumprimento` intacta. Copiar o `rags_movimentacao.json` para
este PC.

### Importar o JSON

```powershell
# Simulação (não grava)
python manage.py importar_rags_movimentacao `
  --json rags_movimentacao.json --tenant-id 1 --dry-run

# Importação real
python manage.py importar_rags_movimentacao `
  --json rags_movimentacao.json --tenant-id 1 `
  --incluir-intimacao-eletronica
```

### Importar direto do SQLite (se o banco estiver acessível)

```powershell
python manage.py importar_rags_movimentacao `
  --sqlite "C:\caminho\do\master\db.sqlite3" `
  --tenant-id 1 --dry-run
```

O comando lê `processes_ragexample` e `processes_process` do SQLite do
master, cria/atualiza os processos locais e importa só as RAGs cuja
sequência é 100% de movimentação simples. RAGs com mandado, ofício,
certidão, AR ou sequência vazia ficam de fora.

Opções úteis:

- `--atualizar`: atualiza RAGs já existentes.
- `--incluir-intimacao-eletronica`: inclui passos de intimação eletrônica,
  desde que sem AR/mandado/ofício/certidão. A checagem é feita pelo
  **polo/parte destinatário do ato**: se a intimação é para o réu e o réu
  recebe por meio eletrônico, entra mesmo que o autor não receba.
- `--limite N`: limita a leitura.

### Pacote completo: RAGs + modelos + bens (JSON)

Para levar **tudo que fica no banco** sem substituir o banco inteiro:

```powershell
# No PC de origem
python manage.py exportar_dados_rag `
  --saida E:\send_of_v4_db_2026-11-30\dados_rag.json

# No outro PC — simulação
python manage.py importar_dados_rag `
  --arquivo E:\send_of_v4_db_2026-11-30\dados_rag.json `
  --tenant-id 1 --dry-run

# No outro PC — importação real
python manage.py importar_dados_rag `
  --arquivo E:\send_of_v4_db_2026-11-30\dados_rag.json `
  --tenant-id 1
```

O JSON contém `DocumentTemplate`, `RAGExample` e
`BensEventoAdjudicacao`. A importação:

- cria/atualiza modelos pelo nome;
- cria processos que não existirem;
- usa `import_key` para ser **idempotente** e não duplicar RAGs;
- cria o tenant se não existir;
- preserva as 45 RAGs mesmo quando há despachos repetidos.

Migrações necessárias: `processes.0045_ragexample_import_key` e
`projudi.0029_benseventoadjudicacao`.

### Criar uma RAG nova a partir de uma RAG base

Na lista de movimentações:

1. Escolha uma RAG no campo **“Nova RAG simples (sem base)”**.
2. Clique em **⚙️ Nova RAG de movimentação**.

Se escolher uma RAG base, o sistema copia o `sequencia_cumprimento` dela
para a nova RAG. O texto de matching (`despacho_observacao`) vem da
movimentação atual. Se não escolher base, ele cria uma RAG simples com um
único passo de movimentação.

**RAG de certidão a partir de outra RAG de certidão:** na mesma caixa de
criação, escolha uma opção em **“RAG de certidão base (opcional)”** antes
de clicar em **🧠 RAG de certidão**. O sistema copia:

- tipo de certidão;
- tipo de localizador e localizador;
- tipo de conclusão e juiz;
- segurança do juízo;
- similaridade mínima, prazo e modo de saída;
- observações tempestiva/intempestiva;
- ações do fluxo;
- autor do despacho, eventos da petição/intimação e intimações por
  evento;
- modelo(s) de certidão vinculados.

A RAG base só é aceita se tiver `tipo_certidao` ou modelo de certidão
ativo.

**Campos condicionais da fila (versão enxuta):**
- **Impugnação/embargos:** mostra evento da impugnação, data do protocolo
  e segurança do juízo;
- **Decurso:** mostra o executado e mantém o evento/data da
  petição-protocolo como **opcionais**, para indicar a qual
  petição/protocolo o decurso se refere, se houver;
- **Segurança do juízo:** só aparece em impugnação/embargos;
- os demais tipos mantêm o formulário atual.

Na própria fila de movimentações, quando o despacho casa com uma RAG de
movimentação simples, aparece:

- o rótulo **⚙️ RAG de movimentação**;
- o botão **⚙️ Executar RAG de movimentação** para rodar aquela RAG
  específica no processo.

A sugestão inclui RAGs sem certidão, desde que a sequência seja só de
movimentação/localizador.

## 7.2 Intimação em movimentação simples (modelo do recurso inominado)

Este é o fluxo validado em **29/11/2026** no processo
`0002522-86.2026.8.05.0191` (RAG #37):

- movimentação `581`;
- Tipo de Documento = **Intimação** (valor `5` no `codTipoDocumento`);
- polo `res` (executado);
- prazo 15 dias = código `4`;
- motivo `3`;
- `"fluxo": "movimentar"` (MovimentarProcesso genérico, sem `codAnalise`);
- intimação individual: marca só as partes eletrônicas do polo.

**JSON do passo:**

```json
{
  "tipo": "intimacao_eletronica",
  "fluxo": "movimentar",
  "codigo_mov": "581",
  "descricao_mov": "Intimação",
  "polo": "res",
  "prazo_intimacao": "4",
  "motivo_intimacao": "3",
  "tipo_intimacao": "geral",
  "intimacao_individual": true,
  "observacao": "Intimem-se o(a)(s) executado(a)(s) na pessoa de seu advogado(a) ou, não o tendo, pessoalmente, para, querendo, no prazo de 15 (quinze) dias, apresentar(em) manifestação/impugnação/embargos à execução acerca do(a) bloqueio/indisponibilidade efetivado(a), por meio eletrônico (SISBAJUD)."
}
```

O campo `observacao` é o texto que vai para o campo `#observacao` do
Projudi. Se ele não existir no passo, o executor usa o texto da
movimentação/documento como fallback. O texto é limitado a **500
caracteres** no formulário.

> O prazo do texto (`15 (quinze) dias`) e o código
> `"prazo_intimacao": "4"` precisam estar coerentes: `4` = 15 dias no
> painel do Projudi.

**Exemplo — intimar somente o credor/exequente (5 dias):**

```json
{
  "tipo": "intimacao_eletronica",
  "fluxo": "movimentar",
  "codigo_mov": "581",
  "descricao_mov": "Intimação",
  "polo": "autores",
  "prazo_intimacao": "2",
  "motivo_intimacao": "3",
  "tipo_intimacao": "geral",
  "intimacao_individual": true,
  "exigir_todos_eletronicos": true,
  "observacao": "DESPACHO ¹ Intime(m)-se o(a) credor(a) para apresentar manifestação no prazo de 05 (cinco) dias, sob pena de arquivamento, conforme o Despacho retro."
}
```

O executor só marca as partes eletrônicas do polo `autores`. Se nenhuma
parte do polo receber por meio eletrônico, ele **não executa** a
movimentação — não intima os réus nem usa fallback.

Com **`exigir_todos_eletronicos: true`**, a regra é “todos ou nada”: se
um autor recebe eletronicamente e outro não, **não executa nenhum**. Se
a chave for `false`, ele intima somente os que recebem eletronicamente.

**Regra padrão das movimentações simples:** exigir **todos** do polo
destinatário no meio eletrônico — e-mail habilitado (opt-in/envelope),
ADV ou domicílio CNJ. Se alguma parte do polo não tiver canal eletrônico,
não executa. Exceções podem gravar `"exigir_todos_eletronicos": false`
no passo.

**Exemplo — custas do desarquivamento:** no despacho “INTIMEM-SE AS
PARTES PARA CIÊNCIA DO DESPACHO REF. A CUSTAS DO DESARQUIVAMENTO”, o
passo usa `"polo": "todos"` e `"exigir_todos_eletronicos": true`: intima
autor e réu (inclusive o réu que pediu o desarquivamento) somente se
**todos** tiverem canal eletrônico. Se algum não tiver, não executa e a
intimação é feita manualmente. Não usar fallback AR/mandado nesse caso.
Script: `criar_rag_custas_desarquivamento_partes.py`.

**Exemplo — um réu específico (ex.: BANCO INBURSA):**

```json
{
  "tipo": "intimacao_eletronica",
  "fluxo": "movimentar",
  "codigo_mov": "581",
  "descricao_mov": "Intimação",
  "polo": "res",
  "partes_intimar": ["INBURSA"],
  "prazo_intimacao": "4",
  "motivo_intimacao": "3",
  "tipo_intimacao": "geral",
  "intimacao_individual": true,
  "exigir_todos_eletronicos": true,
  "observacao": "DESPACHO: Conforme enunciado 142 do FONAJE, intimem-se o(a)(s) executado(a)(s) Banco INBURSA S.A na pessoa de seu advogado(a) ou, não o tendo, pessoalmente, para, querendo, no prazo de 15 (quinze) dias, apresentar(em) manifestação/impugnação/embargos à execução acerca do(a) bloqueio/indisponibilidade efetivado(a), por meio eletrônico (SISBAJUD)."
}
```

- `partes_intimar` aceita um trecho do nome; use um trecho único
  (`"INBURSA"`) para não depender de pontuação (`S.A.`/`SA`).
- O painel abre o polo `res`, desmarca os demais réus e marca só o alvo.
- Com a correção de 30/11/2026, a regra “todos ou nada” passa a valer
  **apenas para a parte escolhida**: outro réu sem canal eletrônico não
  bloqueia mais a intimação do INBURSA.
- Se o próprio alvo não tiver canal eletrônico, não executa — fazer
  manualmente. Se quiser intimar mais de um réu específico, coloque os
  trechos na lista: `["INBURSA", "BRADESCO"]`.
- Para incluir **também a autora/exequente no estado atual**, troque o
  polo para `"polo": "todos"` e acrescente o nome (ou trecho único) dela:
  `"partes_intimar": ["INBURSA", "MARIA"]`. O painel abre Autoras e Rés e
  marca somente esses alvos.
- O `polo` precisa ser o polo do alvo (`res` para executado/réu;
  `autores` para exequente/autor).

> **Planejado — não implementado no momento:** para não gravar o nome da
> autora em cada RAG (os processos e nomes mudam), a ideia é aceitar
> tokens de polo em `partes_intimar`, por exemplo
> `["__AUTORAS__", "INBURSA"]`. Os tokens `__AUTORAS__`/`__EXEQUENTES__`
> seriam trocados por todos os autores/exequentes do processo, e
> `__REUS__`/`__EXECUTADOS__` por todos os réus/executados. Até a
> implementação, use o nome/trecho literal da autora ou faça a intimação
> manualmente.

**ADV e e-mail habilitado contam como eletrônico:** parte com advogado
constituído (`tem_advogado`/`has_lawyer`) ou com **e-mail habilitado para
receber intimações** (`recebe_intimacao_email`/`receives_email_intimation`
— ícone de envelope/opt-in) recebe pelo DJEN/meio eletrônico. Não basta
ter e-mail cadastrado sem o opt-in.

O sistema considera canal eletrônico apenas:

`domicilio_cnj`, `has_domicilio_cnj`, `recebe_intimacao_email`,
`receives_email_intimation`, `tem_advogado` ou `has_lawyer`.

**Configurar em outro PC (RAG #37 ou pelo processo):**

```powershell
# Conferir sem gravar
python manage.py configurar_rag_intimacao_simples `
  --rag-id 37 --dry-run

# Gravar (o ID pode ser outro no outro PC; use --processo se necessário)
python manage.py configurar_rag_intimacao_simples --rag-id 37

python manage.py configurar_rag_intimacao_simples `
  --processo 0002522-86.2026.8.05.0191

# Com observação própria (15 dias)
python manage.py configurar_rag_intimacao_simples `
  --rag-id 37 --prazo 4 `
  --observacao "Intimem-se o(a)(s) executado(a)(s) ... no prazo de 15 (quinze) dias ..."

# Ou, para texto longo/acentuado, salvar em um .txt e passar o arquivo
python manage.py configurar_rag_intimacao_simples `
  --rag-id 37 --observacao-arquivo .\observacao_intimacao.txt
```

O comando substitui a sequência da RAG por **um passo** de intimação.
Sem `--observacao`/`--observacao-arquivo`, ele preserva a observação atual
da RAG. Ele aceita:

- `--polo res|autores|todos` (default `res`);
- `--prazo 4` (15 dias), `--motivo 3`;
- `--fluxo movimentar|analisar` (default `movimentar`);
- `--observacao "texto"` ou `--observacao-arquivo .\arquivo.txt`;
- `--sem-individual` (marca o polo inteiro, sem seleção individual);
- `--dry-run`.

**Código envolvido:**

| Arquivo/função | Papel |
| --- | --- |
| `expedir_rapido._fluxo_intimacao_padrao` | Em RAG simples sem `fluxo`, escolhe `movimentar` (inominado) em vez de `analisar`. |
| `expedir_rapido._partes_intimar_do_passo` | Lê `partes_intimar`, `parte_especifica` ou `parte_nome`. |
| `expedir_rapido._intimacao_individual_padrao` | Ativa intimação individual em RAG de movimentação simples. |
| `movimentacao_service.executar_com_intimacao` | Fluxo 581 + tipo Intimação + painel + Concluir. |
| `movimentacao_service._selecionar_partes_intimacao` | Desmarca o polo e marca só as partes eletrônicas. |
| `movimentacao_service._intimacao_confirmada` | Confere “Processo movimentado com sucesso” ou `DadosProcesso`/`Historico`. |
| `juntar_service.executar_intimacao` | Usa o mesmo fluxo nas contrarrazões do inominado. |
| `transito_julgado_views._executar_fluxo_observacao` | Origem do modelo de intimação individual (trânsito). |

**Resultado esperado no log:**

```text
✅ Tipo doc: "Intimação" → valor 5 (confirmado=5)
✅ Painel de intimação aberto (FLUXO B)
✅ Motivo=3, prazo=4 definidos ANTES do Concluir (FLUXO B)
✅ Intimação individual: 1 parte(s)
      Marcadas: ['UNIMED CNU - COOPERATIVA CENTRAL ...']
✅ Intimação confirmada
```

**Cuidado com duplicidade:** se o Projudi já mostra `Juntada de Intimação`
para aquele despacho, **não execute de novo**. Em 29/11/2026 as duas
tentativas anteriores geraram os eventos 45 e 47 no processo
`0002522-86` (duas juntadas de intimação). Antes de repetir, conferir a
lista de movimentações e os `CumprimentoRecord`/`CumprimentoLog`.

**Teste seco (não conclui):**

```python
MovimentacaoService(user).executar_com_intimacao(
    processo_numero='0002522-86.2026.8.05.0191',
    observacao='Intime-se o executado...',
    descricao_mov='Intimação',
    proc_projudi='41020263934458',
    cod_analise=None,
    prazo_intimacao='4',
    motivo_intimacao='3',
    polo_intimacao='res',
    intimacao_individual=True,
    nao_concluir=True,
)
```

## 7.3 Paginação da fila de movimentações

`ProjudiService.list_movimentacoes()` usa requests + cookies (sem
Selenium) e, por padrão, carrega só a **primeira página** da lista
`AnalisarMovimentacao` — mais rápido e com menos carga no Projudi.

A tela mostra **uma página do Projudi** (28 movimentações por página, no
padrão atual do AnalisarMovimentacao). Começa pela **última página** e
oferece **Primeira / Anterior / Próxima / Última** (`?pagina=...`). O botão
**📥 Carregar todas do Projudi** busca a paginação completa (`?todas=1`)
somente quando o usuário precisa; nesse caso a lista é deduplicada e
ordenada da data mais recente para a mais antiga (sem data vai para o fim).

A sincronização da fila (`MovimentacaoSyncView`) percorre apenas as **3
últimas páginas** do Projudi para não sobrecarregar. A listagem tem o botão
“Carregar todas” quando é necessário ver o histórico completo.

A lista fica em cache por 180 segundos; **🔄 Atualizar** força a busca. A
sugestão de RAG fica em cache por 300 segundos por documento, evitando
baixar o mesmo PDF novamente.

Se a lista não mostrar a paginação, conferir no HTML do Projudi se existem
links `javascript:goToPage(...)`; sem eles o sistema não consegue descobrir
páginas adicionais.

**Ordenação da página:** o seletor **Ordenar** permite:

- data mais recente / mais antiga;
- maior / menor similaridade RAG;
- com RAG primeiro;
- processo A–Z;
- tipo A–Z.

A ordenação por similaridade usa apenas as linhas **já analisadas**. Linhas
ainda não analisadas ficam no fim; a análise continua sob demanda, sem
disparar PDFs em massa. A escolha fica salva no navegador
(`localStorage: ordemMovProjudi`).

Quando a análise encontra uma RAG, a linha mostra **RAG #id — descrição**
e o percentual de similaridade. Se nenhuma passar o corte, mostra a RAG
mais próxima e o percentual, para o usuário decidir se usa o seletor
manual.

Sugestões já analisadas aparecem **na abertura da página** (cache de 5
minutos), sem consultar o Projudi de novo. O texto do PDF fica em cache por
**12 horas**, então reanalisar a mesma movimentação não baixa o documento
outra vez. Linhas ainda sem cache mostram **🔎 Analisar RAG**.

A tabela tem duas colunas de apoio:

- **Similaridade** — percentual da RAG; fica âmbar quando é só a mais
  próxima, abaixo do corte;
- **Executável** — `✅ Sim` para RAG de movimentação simples encontrada,
  `📄 Certidão` para RAG de certidão, `⚠️ Manual` quando há candidata mas
  nenhuma passou o corte, e `—` quando não há RAG.

**Executar RAG sem esperar a análise:** cada linha já mostra o seletor
de **RAG** e o botão **⚙️ Executar RAG**. O usuário pode abrir o link do
processo, conferir a movimentação e escolher a RAG manualmente. O seletor
é preenchido sob demanda com as RAGs de movimentação simples
(`rags-mov-template`) e não depende da análise automática.

**Carregamento mais rápido:** a listagem usa a sessão de cookies
(`requests`) em vez de abrir o Selenium só para ler as movimentações. A
paginação continua com intervalo curto e aleatório para não parecer robô.

- A lista fica em cache por **180 segundos**; **🔄 Atualizar** força a
  busca no Projudi.
- A sugestão de RAG fica em cache por **300 segundos por documento**; isso
  evita baixar o mesmo PDF e recalcular ao recarregar ou reabrir.
- Os dashboards não abrem mais o Selenium só para “checar sessão”; usam o
  status do `ProjudiSession` no banco.

## 7.4 RAG de contadoria (11383)

Exemplo criado para o processo `0002237-30.2025.8.05.0191` (RAG #39):

```json
{
  "tipo": "contadoria",
  "observacao": "Remetam-se os autos à contadoria, para conferência das contas, tendo prazo de 5 dias para resposta. Apresentada a memória discriminada do cálculo, conceda-se vista às partes para manifestação no prazo comum de 05 dias.",
  "codigo_mov": "11383",
  "descricao_mov": "Remessa à Contadoria"
}
```

- `contadoria` é aceito em `processes/rag_movimentacao.py` como
  **movimentação simples** (sem certidão/mandado/ofício/AR).
- `expedir_rapido._executar_sequencia_rapido` cria o record e chama
  `executar_requests(record, enviar_contador=True)`.
- A movimentação é **11383**; não usa painel de cumprimento.
- Na página de movimentações, a sugestão testada foi:
  **RAG #39, 100%, Movimentação simples**.

Para gravar/atualizar em outro PC:

```python
from processes.models import RAGExample

DESPACHO = 'DESPACHO ¹ Ante a inconsistência apontada no evento 237, ...'
OBS = (
    'Remetam-se os autos à contadoria, para conferência das contas, '
    'tendo prazo de 5 dias para resposta. Apresentada a memória '
    'discriminada do cálculo, conceda-se vista às partes para manifestação '
    'no prazo comum de 05 dias.'
)
rag = RAGExample.objects.filter(
    process__number__icontains='0002237-30.2025.8.05.0191').first()
rag.despacho_ato = DESPACHO
rag.despacho_observacao = DESPACHO
rag.sequencia_cumprimento = [{
    'tipo': 'contadoria',
    'observacao': OBS,
    'codigo_mov': '11383',
    'descricao_mov': 'Remessa à Contadoria',
}]
rag.save(update_fields=[
    'despacho_ato', 'despacho_observacao', 'sequencia_cumprimento'])
```

Se a RAG ainda não existir no outro PC, criar antes pelo admin ou importar
a RAG do master e depois aplicar o bloco acima.

## 7.5 Proteção contra bloqueio do Projudi (Access Denied)

O Projudi usa um firewall (F5/BIG-IP) que bloqueia a IP quando recebe
muitas requisições em pouco tempo. O erro aparece como:

```text
Access Denied
Signature ID: ...
Message ID: ...
Client IP: ...
```

Isso costuma ser **temporário**, mas insistir prorroga o bloqueio.

Regras implementadas em 29/11/2026:

- a página **Movimentações Projudi** não analisa mais a RAG de todas as
  linhas ao abrir; cada linha tem **🔎 Analisar RAG** e só baixa o PDF
  quando clicada;
- o botão **🔎 Analisar 5 (devagar)** analisa no máximo **5 linhas por
  vez**, com intervalo **aleatório de 4 a 9 segundos**, e para no primeiro
  erro;
- a sincronização usa intervalo **aleatório** (0,8–2 s entre páginas e
  1,2–3 s entre documentos) para não parecer rajada de robô;
- a paginação continua buscando todas as páginas, mas sem rajada de PDFs.

Se acontecer Access Denied:

1. Parar imediatamente de acessar o Projudi (não atualizar a tela).
2. Aguardar 30–60 minutos.
3. Testar em uma janela normal do Firefox, sem automação.
4. Se continuar, testar em outra rede (celular/hotspot) para confirmar
   bloqueio de IP.
5. Só depois limpar cookies de `projudi.tjba.jus.br` e entrar novamente.

## 7.6 Juizado: data da intimação x data da juntada

No **Juizado Especial Cível**, pela regra do **Enunciado 13 do FONAJE**,
o prazo conta da **data da intimação/ciência**, e não da juntada do
comprovante. Exemplo:

- intimação realizada em **19/11/2026**;
- mandado juntado aos autos em **20/11/2026**.

Para o prazo do Juizado, o termo inicial é **19/11/2026**. A juntada em
20/11 entra apenas na narrativa da certidão.

Na certidão de decurso, a moldura mostra:

- **DESPACHO** — evento do despacho;
- **INTIMAÇÃO** — evento e data da intimação (ex.: evento 299 em
  19/10/2026);
- **DISPONIBILIZAÇÃO** — só aparece para intimação eletrônica/DJEN; em
  mandado e AR a linha é omitida, porque a data já está na INTIMAÇÃO;
- **PUBLICAÇÃO** — só aparece quando existe data de publicação; se não
  houver, a linha é omitida;
- **mandado e AR** — a observação não inclui as linhas
  `DISPONIBILIZAÇÃO` nem `PUBLICAÇÃO`, porque não passam pelo DJEN; ficam
  apenas `INTIMAÇÃO`, `INÍCIO DO PRAZO`, `PRAZO`, `ÚLTIMO DIA` e
  `DECURSO`;
- **INÍCIO DO PRAZO** — primeiro dia útil seguinte à intimação
  (`data_inicio_contagem`);
- **ÚLTIMO DIA DO PRAZO** — calculado em dias úteis.

Na geração da certidão, o campo **“Data da intimação manual (opcional)”**
tem prioridade sobre a data extraída do evento. Se ficar vazio, o sistema
continua usando o evento automaticamente. Placeholders:

- `{{ data_intimacao }}` → data usada no cálculo (19/11/2026);
- `{{ peticao }}` → evento da petição/recurso informado no formulário;
- `{% if peticao %}...{% endif %}` → inclui o trecho somente quando a
  petição for informada. Exemplo para contrarrazões:
  `{% if peticao %} referente ao Recurso interposto no evento nº {{ peticao }}{% endif %}`;
- no texto, registre também “mandado juntado em 20/11/2026”.

Atenção: há entendimento do STJ/TJSP (Tema 379) aplicando a juntada também
aos Juizados. Se a turma local seguir esse entendimento, o termo inicial
seria 20/11/2026. Confira a orientação da turma antes de gerar.

## 7.7 Plano de juntada: Juntar + localizador

Na tela de plano/juntada da certidão, a ação **Juntar + localizador**
aparece sempre que a certidão pode ser juntada (não só em embargos).

Antes de executar, escolha o localizador:

- **Bacenjud / SISBAJUD** → `22614`;
- **Renajud** → `11916`.

O sistema valida antes de enviar: se a ação for Juntar + localizador e
nenhum localizador estiver selecionado, ele não junta e pede a escolha.
O botão **Simular plano** mostra a ação e o localizador sem enviar nada
ao Projudi.

A juntada simples **não aplica localizador**; só a ação explícita
**Juntar + localizador** faz isso. Antes, o localizador existente fazia o
executor pular a juntada inteira — corrigido: agora ele mantém o
localizador e segue com a certidão.

Se a certidão já estiver juntada, a tela bloqueia novas juntadas. Para
corrigir uma juntada anterior, marque **“Juntar novamente mesmo já
constando uma juntada anterior”**, confirme e execute. Use somente quando
a certidão anterior estiver errada.

## 7.8 RAGs de localizador (11383)

Todas as RAGs de localizador usam o fluxo existente de **11383 +
`tipo_localizador`**, via `executar_requests`:

```json
{
  "tipo": "localizar",
  "codigo_mov": "11383",
  "descricao_mov": "Cumprimento de Oficio",
  "tipo_localizador": "22614",
  "tipo_documento": "CUMPRIMENTO",
  "observacao": "Ao loc 1"
}
```

Códigos usados:

- `22614` — SISBAJUD / Bacenjud;
- `11916` — Renajud;
- `22644` — SNIPER;
- `9376` — pesquisa de endereço.

Não usar `movimentacao`/581 “Mero expediente” para localizador: esse
caminho não aplica o localizador e falha. O padrão do executor
`localizar` agora é `11383`.

Se o executor retornar falha no localizador, a tela mostra aviso
(“Localizador não alterado”) em vez de “RAG executada com sucesso”.

## 7.9 Trânsito em julgado com intimação manual (AR/mandado)

Na prévia do **Trânsito em Julgado**, existe o bloco
**“Intimação manual (AR / mandado)”**:

- escolha a parte;
- informe a data da intimação (ex.: 15/10/2026);
- informe o evento (opcional, ex.: 144);
- escolha o meio: AR/Correios, Mandado/Oficial ou Outro.

O sistema grava essa data por parte e usa no cálculo do prazo de 10 dias
úteis. Para AR/mandado, o **início da contagem é o primeiro dia útil
seguinte** à intimação. A parte intimada por DJEN continua sendo
detectada automaticamente.

Se a data mudar, basta salvar novamente; o registro da mesma parte é
atualizado.

A prévia mostra sempre as opções de **observação/previsão, intimação e
conclusão**, além dos botões de **Criar Mov848**. Quando todas as partes
já transitaram, o caminho recomendado é Criar Mov848; as opções de
observação ficam disponíveis para os casos de previsão.

**Execução da Mov848:** usa o mesmo fluxo direto do localizador
SISBAJUD/11383 (`executar_requests`), mudando apenas o código para `848`
e a observação. Não clicar em Intimação nem em Cumprimento, e não marcar
partes de intimação — a 848 conclui só com código + descrição +
observação. Tentar usar o grid/auto-preenchimento de intimação faz o
Projudi exigir prazo de Autor/Testemunha/Réu e dá erro.

## 7.10 Mandados — fila de expedição

O menu **Mandados** abre a tela **Expedição**:

- mandados: `/projudi/mandados/expedicao/`
- cartas de adjudicação: `/projudi/mandados/cartas-adjudicacao/`

As abas usam a mesma tela e leem ao vivo:

- `CumprimentoCartorio?tipo=mandado&acao=expedir`
- `CumprimentoCartorio?tipo=cartaAdju&acao=expedir`

Para cada item a tela mostra:

- processo CNJ e número interno do Projudi;
- destinatário;
- documento relativo;
- tipo do mandado;
- data de entrada;
- modelo selecionado no Projudi.

Ações disponíveis nesta primeira versão:

- **Prévia** — monta o mandado com o **último despacho/decisão/sentença
  do processo** (busca no `DadosProcesso`, baixa o documento se a
  observação for curta) + **até 2 documentos anexos ao mesmo evento**
  (petição, planilha etc.) + endereço do destinatário + assinatura do
  servidor logado, usando o modelo #13;
- **Redigir sem AR** e **Redigir com AR** — abrem o editor do Projudi já
  no `codCumprimento` escolhido;
- **Sincronizar para o banco** — importa/atualiza os `MandadoRecord`;
- **Abrir processo** — link direto para o `DadosProcesso`.

A prévia não cola o HTML automaticamente no editor nesta versão; ela
serve para conferir o texto antes de abrir o Projudi.

### Expedição de ofícios por múltiplos tipos

No dashboard de **Ofícios**, o bloco **“⚡ Expedir ofícios pendentes”**
permite marcar vários tipos (CIAP, RPV, DEPOL, Ofício comum, 20º BPM e
os modelos cadastrados). O limite informado é **total** e é dividido
entre os tipos marcados; sobras vão para os primeiros.

- **Todos** executa uma única vez, sem `--tipo`, usando o limite inteiro.
- **Outro tipo** acrescenta um modelo digitado à seleção.
- Sem nenhum tipo marcado, nada é executado.
- Se o limite for menor que a quantidade de tipos, a tela avisa e não
  executa.
- A sessão expirada interrompe os tipos seguintes; falhas em um tipo não
  impedem os demais.
- O mesmo assinante escolhido é usado em todos os tipos.

### Carta de Adjudicação — geração assistida

Rota: `/projudi/mandados/cartas-adjudicacao/nova/`

O fluxo segue o mesmo padrão dos ofícios:

1. informe processo, evento e página;
2. o sistema abre o `DadosProcesso`, localiza o evento, baixa o PDF
   (`downloadarquivo` → `DownloadArquivo`) e mostra a página;
   - **exequente** e **executado** são preenchidos pelo processo;
   - o **destinatário** e o **endereço** padrão são os do **executado**,
     local onde os bens foram buscados (podem ser alterados);
3. se o PDF tiver texto, tenta reconhecer os bens automaticamente;
4. se for digitalizado/manuscrito, a página aparece como imagem para
   conferência e os bens são transcritos no campo abaixo, um por linha:
   `quantidade; descrição; valor`;
5. o total é calculado automaticamente;
6. **Gerar carta** monta a prévia; **Salvar documento** cria um
   `GeneratedDocument` vinculado ao processo, com o modelo #14
   (`Carta de Adjudicação — bens penhorados`).

O modelo #14 fica no `DocumentTemplate` (editável no admin), como os
modelos de ofício. Script: `criar_modelo_carta_adjudicacao.py`.

### Mandado de entrega dos bens adjudicados

Depois de gerar a carta, use **“Gerar mandado de entrega”** na mesma
tela. Ele reaproveita **os mesmos bens e o mesmo valor total da carta**,
sem redigitar, e monta o **Mandado de Entrega** (modelo #15) com:

- cabeçalho e logo;
- processo, exequente e executado;
- “De ordem do Exmo. Sr. Dr. …”;
- bens adjudicados e valor total;
- endereço do executado;
- assinatura do juiz.

**“Salvar mandado de entrega”** cria outro `GeneratedDocument` vinculado
ao processo. Na fila de **Mandados**, o botão **📦 Expedir entrega**
executa o mesmo procedimento dos ofícios: abre “Redigir sem AR”, cola o
HTML no FCKeditor, clica em **Submeter** e **Registrar**. Na fila de
**Cartas de Adjudicação**, o botão **📤 Expedir** faz o mesmo com a
carta salva.

Script do modelo: `criar_modelo_mandado_entrega.py`.

**Backport fase 2 — carta/mandado:**
- número do processo normalizado (aceita só dígitos);
- cache de bens vinculado ao **processo**, independente do documento;
- botão **Importar bens do processo** (reaproveita a lista mais completa);
- assinatura pelo **servidor escolhido**, não pelo juiz;
- vínculo do mandado com a última carta do processo;
- preservação do brasão do modelo do Projudi ao colar no FCKeditor;
- botão **🧪 Simular** na fila: cola o HTML, mas **não** clica em Submeter/Registrar;
- o edital futuro poderá usar o mesmo `bens_do_processo()`.

**Condição de decurso (RAG de liminar):**
- passo `condicao_decurso`:
  - dentro do prazo → registra “Aguarde-se o decurso…” com prazo, início, último dia e decurso, e **para** a sequência;
  - depois do decurso → segue para o próximo passo (intimação eletrônica do réu).
- Script: `configurar_rag_decurso_liminar_intimacao.py`.

> **Extração automática:** para PDF com camada de texto, o sistema lê os
> bens e o valor total automaticamente ao informar processo/evento/página.
> Em página digitalizada ou manuscrita (como o evento 72, p. 28 do
> `0001870-06.2025.8.05.0191`), a imagem é exibida para conferência e a
> transcrição é confirmada manualmente.
>
> A transcrição confirmada fica salva em `BensEventoAdjudicacao`
> (processo + evento + página). Na próxima abertura o campo **Bens
> penhorados** já vem preenchido, com os valores, e pode ser editado.
> Migração: `0029_benseventoadjudicacao`. Para semear o evento 72, rode
> `seed_bens_evento_72_carta.py`.

A leitura usa `form[name=formCumprimento*]` (o `codCumprimento` está em
campo oculto; a página não traz link pronto de expedição). O botão
**Rastrear & Expedir** do dashboard continua sendo o fluxo automático
por RAG/template.

**Corpo do mandado — modelo #13:** o modelo
`Mandado — cópia da decisão (cabeçalho + endereço + assinatura)` monta:

- cabeçalho do Juizado em cima;
- título `MANDADO` ou `CARTA DE ADJUDICAÇÃO` (conforme a aba) e número
  do processo;
- linha **“De ordem do Exmo. Sr. Dr. {{ despacho_autor }}”**;
- corpo com **cópia da decisão** (`{{ decisao }}` ou
  `{{ despacho_observacao }}`);
- quando o evento tiver anexos, **até 2 documentos** são copiados depois
  da decisão (`{{ documentos }}` — título + texto);
- endereço do destinatário embaixo (`{{ parte.nome }}`,
  `{{ parte.endereco }}`, telefone/e-mail);
- assinatura do servidor (`{{ servidor_nome }}` / `{{ servidor_cargo }}`).

Script: `criar_modelo_mandado_decisao.py`. O modelo já está no banco
(#13). Falta apenas ligar a origem do texto da decisão na tela de
expedição (documento relativo da fila, RAG do processo ou campo para
colar/selecionar).

> **Próxima etapa:** acoplar na mesma tela o preenchimento automático do
> editor/FCKeditor e o Registrar, no mesmo padrão do
> `expedir_oficios_por_tipo.py`. Nesta versão o editor abre no Projudi e
> o registro é concluído lá.

## 7.11 Certidão de Crédito — execução arquivada

Rota: `/projudi/certidoes/credito/nova/`

Usa o modelo **“Certidão de Crédito — Execução Arquivada”** e puxa do
processo/partes: número, vara/comarca, exequente, executado, CPF/CNPJ,
endereço, advogado/OAB, data de distribuição e valor da causa. O texto
não começa com “Diretor(a) de Secretaria”; usa “Certifico e dou fé”.

Opções da tela:

- **valor manual** — total, principal e honorários;
- **buscar valor no evento (xx)** — lê o evento no Projudi e tenta
  extrair total/principal/honorários do texto;
- **contadoria do juízo** — opcional; lê o evento do cálculo e tenta
  extrair total, principal, juros, correção, custas e honorários; registra
  o resultado em `prazo_info["calculo_contadoria"]` para reutilização e
  já pré-seleciona a ação de contadoria;
- **trânsito em julgado** — opcional; inclui o evento 848 (editável);
- **depois de gerar** — abrir o detalhe ou direto o **Juntar/Intimar**.

No fluxo **Juntar/Intimar** dessa certidão:

- o polo sugerido é **Exequente/Promovente**;
- a intimação é para ciência da Certidão de Crédito;
- o prazo sugerido é **5 dias úteis**;
- as ações padrão são **Juntar + intimar**.

Na tela de **Trânsito em Julgado**, a criação da **Mov848 — todas as
partes** tem a opção **“Incluir Certidão de Crédito no ato contínuo”**.
Se marcada, a Mov848 é criada e a certidão de crédito é gerada na
sequência, abrindo o Juntar/Intimar do exequente.

Também é possível gerar apenas o HTML/localmente:

```powershell
python manage.py certidao_credito --processo 0002416-27.2026.8.05.0191
```

Nada é enviado ao Projudi por esse comando; ele apenas grava a prévia em
`var/`.

### Recursos comuns de qualquer certidão

Além dos campos específicos de cada fluxo, os modelos de certidão passam a
receber um contexto comum com processo, vara/comarca, partes, CPF/CNPJ,
endereços, advogado/OAB, data de distribuição e valores. O modelo usa
somente o que precisar:

```django
{% if exequente_nome %}Exequente: {{ exequente_nome }}{% endif %}
{% if valor_total %}Valor: {{ valor_total }}{% endif %}
{% if evento_transito %}Trânsito: evento {{ evento_transito }}{% endif %}
```

Campos disponíveis incluem `processo`, `vara_nome`, `comarca`, `uf`,
`exequente_*`, `executado_*`, `autor_*`, `reu_*`, `valor_causa`,
`valor_total`, `valor_principal`, `honorarios`, `data_distribuicao` e os
eventos/observações do fluxo. Modelos antigos continuam funcionando; os
campos extras são ignorados.

### Resultado único da certidão (fases 1 e 2)

O contrato de resultado fica em `projudi/certidao_resultado.py`. Ele
calcula a situação antes de renderizar e entrega ao modelo:

- `situacao`, `tempestivo`;
- `tempestividade` / `resultado_tempestividade`;
- `seguranca_juizo_texto`;
- `pode_intimar`, `polo_intimacao`, `prazo_intimacao`;
- `observacao_intimacao` e `acoes_fluxo`.

Para os embargos, o mesmo contrato cobre tempestivo e intempestivo. A
segurança do juízo só é exibida/considerada quando tempestivo; o
intempestivo não intima o embargado.

Instale o modelo único:

```powershell
python manage.py instalar_modelo_embargos
```

Ele cria/atualiza **“Certidão de Embargos à Execução”**. O modelo usa:

```django
{% if tempestivo %}CERTIDÃO DE TEMPESTIVIDADE...{% else %}CERTIDÃO DE INTEMPESTIVIDADE...{% endif %}
```

O título e o corpo mudam pelo resultado, sem precisar de um modelo para
cada desfecho. RAGs antigas continuam usando o modelo que já estava
vinculado; as novas usam esse modelo por padrão.

### Recurso inominado no mesmo contrato

O recurso inominado usa o mesmo contrato `classificar_recurso_inominado()`.
O modelo continua sendo um só; o texto público muda conforme:

- **preparo integral** → TEMPESTIVIDADE e PREPARADO;
- **gratuidade** → TEMPESTIVIDADE e gratuidade;
- **preparo incompleto/não pago** → TEMPESTIVIDADE com a ressalva do preparo;
- **intempestivo** → INTEMPESTIVIDADE, sem análise de preparo.

O contrato também informa o alvo e o prazo da intimação:

- tempestivo com preparo regular/gratuidade → recorrido, 10 dias úteis;
- preparo incompleto ou não pago → recorrente, com a observação de
  **REALIZAR/COMPLEMENTAR O PREPARO RECURSAL em até 48 horas**
  (art. 42, § 1º, da Lei 9.099/95);
- intempestivo → **não intima automaticamente**; somente juntar;
- sem situação identificada → somente juntar.

A intimação do preparo irregular é **exclusivamente eletrônica**: o fluxo
força `fallback_ar=False` e `expedir_ar=False`, sem AR e sem mandado. Se a
parte não tiver domicílio eletrônico, a intimação é pulada em vez de trocar
de canal.

O destinatário segue a cadeia de fallback abaixo:

1. **Opção C — preparo por recorrente.** Informe
   `--preparo-por-recorrente "FULANO=incompleto; BELTRANO=completo"` (ou o
   campo equivalente na fila de petições). Só os recorrentes irregulares são
   intimados; o `partes_intimar` leva apenas esses nomes.
2. **Opção B — vários nomes sem preparo individual.** Usa
   “o(s) recorrente(s)” quando há mais de um nome.
3. **Opção A — um único nome.** Usa “o(a) recorrente NOME”.

Em todas as opções, o prazo do preparo irregular é **2 dias** (código `1`
no painel do Projudi), e a observação contém o texto do art. 42, § 1º.

### Teste sem movimentação real

O fluxo de intimação aceita `nao_concluir=True` (`executar_intimacao(...,
nao_concluir=True)`). Ele abre o processo, preenche a movimentação e o painel
de intimação, mas **não clica em Concluir**, não assina e não expede AR. O
registro local fica como `pendente`, com a justificativa de modo teste, e
nada é concluído no Projudi.

### Carregamento e cache das filas

- **Movimentações Projudi** (`projudi/views.py`): a página padrão busca
  apenas uma página do Projudi (a última). O resultado fica em cache por
  **300s**; fila vazia fica **30s**. O botão **Atualizar** usa
  `?refresh=1`. Após uma sincronização, a chave de versão é incrementada e
  todas as páginas antigas são invalidadas de uma vez.
- **Fila de Petições** (`projudi/peticoes_views.py`): o HTML do Projudi
  também fica em cache por **300s**. O botão **Atualizar** usa
  `?refresh=1`; ao gerar uma certidão, o cache da fila é invalidado.
- A tela mostra se o conteúdo veio do cache ou do Projudi e o tempo gasto.
- **Não usar** pré-carregamento de 28 páginas nem `todas=1` como padrão:
  isso aumenta latência e risco de bloqueio. Prefira navegar por página e
  usar o cache.

## 8. Como implementar uma funcionalidade nova

### Passo 1 — Entender o fluxo atual

1. Identificar se é Petição, Movimentação, Certidão ou Trânsito.
2. Localizar a RAG/modelo em `RAGExample`/`DocumentTemplate`.
3. Ver qual serviço já faz algo parecido (evitar duplicar lógica).
4. Verificar se a mudança precisa de migration.

### Passo 2 — Modelo e migration

```powershell
python manage.py makemigrations
python manage.py migrate
```

- Preferir campos novos com `null=True`/`blank=True` para não quebrar dados.
- Dados de template HTML normalmente são atualizados por **migration
  `RunPython`**, porque ficam no banco (`DocumentTemplate`).
- Nunca editar uma migration antiga já aplicada; criar uma nova.

### Passo 3 — Serviço

- Regra de negócio vai no `*_service.py`, não na view.
- A view só lê POST, valida, chama o serviço e monta a mensagem.
- Para Projudi, usar `MovimentacaoService` como ponto único de execução.
- Para cálculo de prazo, usar `PrazoService`.

### Passo 4 — View, URL e template

- View em `projudi/*_views.py`.
- URL em `projudi/urls.py`.
- Template em `templates/projudi/`.
- Sempre mostrar prévia/plano antes de executar algo real.

### Passo 5 — Testes

Criar teste para:

- regra principal;
- caso de exceção;
- não executar sem confirmação;
- migration/dados, quando aplicável.

Rodar:

```powershell
python manage.py check
python manage.py test test_juntar_intimar test_peticoes_fila_views test_certidao_modelos
python test_prazo_djen.py
```

### Passo 6 — Commit e sincronização

```powershell
git status
git add <arquivos>
git commit -m "Descrição curta e objetiva"
git push origin feature/fila-peticoes-acoes
```

Depois sincronizar o portátil/pendrive (seção 10).

---

## 9. Git: branch, remote e commits recentes

- Branch atual: `feature/fila-peticoes-acoes`
- Remote: `https://github.com/guedinho953/send_of_v4.git`
- Branch remota: `origin/feature/fila-peticoes-acoes`

### 9.1 Comandos

```powershell
git status
git branch --show-current
git log --oneline -15

git pull origin feature/fila-peticoes-acoes

git add .
git commit -m "Mensagem"
git push origin feature/fila-peticoes-acoes
```

### 9.2 Commits recentes importantes

| Commit | Assunto |
| --- | --- |
| `741b2e1` | Adiciona RAG de contadoria (11383) e pagina toda a fila de movimentações |
| `63b07cf` | Permite observação e prazo 15 dias na RAG de intimação |
| `0ad3622` | Usa fluxo de intimação do inominado (581 + Intimação + individual) em movimentação simples |
| `74676c8` | Mostra mensagem de sessão e atalho para RAG na fila |
| `93cced7` | Primeira adaptação da movimentação simples para intimação com codAnalise |
| `9d24c28` | Detalha erro ao executar RAG simples e valida RAG ativa |
| `091b51a` | Evita falso positivo de renúncia em procuração no trânsito |
| `af75a44` | Considera decisão dos embargos de declaração no trânsito em julgado |
| `3546bc4` | Usa recorrente e corpo da certidão na observação da juntada do inominado |
| `ffc68a6` | Identifica polo do recorrido no Projudi e exige escolha quando indefinido |
| `c4a6a85` | Localiza URL interna do Projudi automaticamente ao juntar certidão |
| `366bd2a` | Troca rótulo PARA por RECORRENTE na certidão do inominado |
| `d901401` | Habilita juntar e intimar o recorrido para contrarrazões no inominado |
| `fd2fa47` | Detalha motivo dos dias excluídos e permite escolher cargo do assinante |
| `c92b20f` | Respeita assinante escolhido nas certidões de Petições e Movimentações |
| `a7e14a9` | Silencia aviso de cumprimento na 11383 e não abre o painel |
| `4b0dc83` | Exige escolha do fluxo ao executar 11383 de previsão |
| `26d15af` | Não mexe no painel de cumprimento na movimentação 11383 |
| `3e29586` | Clica Buscar Movimentação também ao executar 11383 pela fila |
| `915ba88` | Seleciona individualmente apenas partes eletrônicas na intimação |
| `8f177d0` | Intima e conclui no mesmo 11383 de previsão |

Para ver a lista atualizada:

```powershell
git log --oneline -30
```

---

## 10. Sincronizar com o portátil/pendrive

Exemplo em PowerShell (ajustar os caminhos se o pendrive não estiver em `F:`):

```powershell
$origem = 'D:\send_of_v4_win'
$destinos = @(
    'D:\send_of_v4_portable_win\app',
    'F:\send_of_v4_win',
    'F:\send_of_v4_portable_win\app'
)

$arquivos = @(
    'expedir_rapido.py',
    'projudi\movimentacao_service.py',
    'projudi\movimentacao_views.py',
    'projudi\juntar_service.py',
    'projudi\juntar_views.py',
    'projudi\transito_julgado_service.py',
    'projudi\transito_julgado_views.py',
    'projudi\peticoes_views.py',
    'projudi\certidao_views.py',
    'projudi\prazo_service.py',
    'projudi\models.py',
    'processes\rag_movimentacao.py',
    'processes\management\commands\configurar_rag_intimacao_simples.py',
    'templates\projudi\movimentacoes_list.html',
    'templates\projudi\movimentacao_fila.html',
    'MANUAL_SEND_OF_V4_WIN.md'
)

foreach ($arquivo in $arquivos) {
    $src = Join-Path $origem $arquivo
    foreach ($destino in $destinos) {
        if (Test-Path -LiteralPath $destino) {
            $dst = Join-Path $destino $arquivo
            New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
            Copy-Item -LiteralPath $src -Destination $dst -Force
        }
    }
}
```

**Não copiar automaticamente:**

- `.env`
- `db.sqlite3`
- cookies de sessão
- chaves de API
- `notas.txt` (arquivo pessoal; não é rastreado)

### 10.1 Migrations no portátil

O portátil pode ter uma cadeia antiga de migrations incompleta
(`processes.0033` ausente em versões anteriores). Antes de usar o banco local
dele:

```powershell
python manage.py showmigrations
```

Se houver buraco na cadeia, não sair aplicando migrations soltas. Corrigir a
cadeia ou usar um banco novo/migrado do PC principal.

### 10.2 RAG #37: dado do banco que não vai no Git

A configuração da RAG #37 (sequência de intimação) fica no **banco**, não no
código. No outro PC, depois de sincronizar o código e rodar as migrations:

```powershell
# 1) Conferir a RAG e a sequência atual
python manage.py shell
```

```python
from processes.models import RAGExample
r = RAGExample.objects.filter(
    despacho_ato__icontains='INTIMAÇÃO PARA O EXECUTADO CUMPRIR A SENTENÇA'
).first()
print(r.id if r else None)
print(r.sequencia_cumprimento if r else None)
```

```powershell
# 2) Gravar o fluxo do inominado (o ID pode ser outro)
python manage.py configurar_rag_intimacao_simples --rag-id 37

# ou localizando pelo processo
python manage.py configurar_rag_intimacao_simples `
  --processo 0002522-86.2026.8.05.0191
```

Depois conferir a sugestão na página **Movimentações Projudi** (não na
“Fila de Movimentações”) e rodar a RAG #37. Se já existir
`Juntada de Intimação` no Projudi para aquele despacho, **não repetir**.

---

## 11. Checklist antes de executar algo real no Projudi

- [ ] Sessão do Projudi válida.
- [ ] Processo correto (CNJ e número interno).
- [ ] Certidão/prévia conferida.
- [ ] Parte, polo e prazo conferidos.
- [ ] Só partes eletrônicas marcadas na intimação.
- [ ] Fluxo correto: só observação, + intimação, + conclusão ou ambos.
- [ ] Nada de cumprimento na 11383.
- [ ] Em 581 de intimação: Tipo de Documento = **Intimação** (valor 5).
- [ ] Em movimentação simples: `fluxo: movimentar` (inominado), sem
      `codAnalise` obrigatório.
- [ ] Intimação individual conferida (`partesAutora`/`partesRe`).
- [ ] O Projudi ainda **não** mostra `Juntada de Intimação` para este
      despacho (evitar duplicidade).
- [ ] Confirmação marcada na tela.
- [ ] Após executar, conferir “Processo movimentado com sucesso”, a
      movimentação e os logs.

---

## 12. Problemas comuns e onde olhar

| Sintoma | Onde olhar |
| --- | --- |
| Sessão expirada | cookies/`PROJUDI_COOKIES_FILE`, tela de sessão |
| URL do processo não cadastrada | `processo_lookup.localizar_processo`, `_processo_url` |
| Número interno não encontrado | URL precisa ter `DadosProcesso?numeroProcesso=...` |
| 11383 não preenche Ato Ordinatório | clicar `#btnBuscaMovimentacao` |
| Painel de cumprimento aparecendo na 11383 | não abrir `divPanelCumprimento` |
| Intimação marca todas as partes | conferir `partesAutora`/`partesRe`, `intimacao_individual` e duplicidades |
| 581 registra movimento mas não intima | usar `intimacao_eletronica` e Tipo de Documento = `Intimação` (valor 5) |
| App diz “falhou”, mas Projudi mostra “Processo movimentado com sucesso” | `_intimacao_confirmada` precisa reconhecer essa mensagem (corrigido em 29/11/2026) |
| Duas `Juntada de Intimação` no mesmo despacho | duas execuções; conferir eventos antes de repetir |
| RAG não aparece na fila | confirmar que está em **Movimentações Projudi** (`/projudi/movimentacoes/`), não na Fila de Movimentações; sincronizar sessão e Ctrl+F5 |
| Fila mostra só a 1ª página | `ProjudiService.list_movimentacoes` e `obter_paginas_movimentacoes`; conferir links `goToPage(...)` no HTML |
| Contadoria não marca envio ao contador | conferir `enviar_contador=True` no passo `contadoria` de `expedir_rapido.py` |
| Página de movimentações demora | agora busca todas as páginas; reduzir com um limite de páginas se necessário |
| `Access Denied` / `Signature ID` no Projudi | bloqueio temporário do firewall por excesso de requisições; parar, aguardar 30–60 min e analisar RAG sob demanda |
| Polo sugerido errado | conferir `Party.role` local e partes no `DadosProcesso` |
| Cargo do assinante não muda | conferir `assinantes_certidao.py`, `resolver_assinante` e template |
| Certidão antiga com texto antigo | gerar novamente; template no banco pode ter sido atualizado por migration |
| Renúncia falsa | conferir `_texto_tem_renuncia_recursal` e o documento do evento |
| Trânsito na sentença errada | conferir `_sentenca` e a decisão dos embargos de declaração |
| Acentos/“¿” | usar `_latin1`/`arquivo_texto.py`; Projudi trabalha em Latin-1 |

---

## 13. Consultas úteis no shell

```python
# Ver movimentações de um processo
from projudi.intimacao_service import carregar_movimentacoes, _texto_mov
from accounts.models import User
u = User.objects.get(id=1)
url = 'https://projudi.tjba.jus.br/projudi/listagens/DadosProcesso?numeroProcesso=...'
for m in carregar_movimentacoes(u, url):
    print(m.get('evento'), m.get('categoria'), _texto_mov(m)[:200])

# Ver análise de trânsito
from projudi.transito_julgado_service import TransitoJulgadoService
r = TransitoJulgadoService(u).analisar('0000000-00.0000.8.05.0191')
print(r['sentenca'])
for p in r['partes']:
    print(p['nome'], p['status'], p.get('explicacao'))

# Ver a configuração da RAG #37
from processes.models import RAGExample
import json
r = RAGExample.objects.get(id=37)
print(json.dumps(r.sequencia_cumprimento, ensure_ascii=False, indent=2))

# Procurar Juntada de Intimação antes de repetir
for m in carregar_movimentacoes(u, url):
    if 'intima' in _texto_mov(m).lower():
        print(m.get('evento'), _texto_mov(m)[:250])

# Ver templates de certidão
from processes.models import DocumentTemplate
for t in DocumentTemplate.objects.filter(template_type='certidao'):
    print(t.id, t.name, 'RECORRENTE' if 'RECORRENTE' in (t.html_template or '') else '')
```

---

## 14. Documentos antigos que continuam válidos

- `docs/MANUAL_IMPLEMENTACAO_CERTIDOES_OUTRO_PC.md`
- `docs/PRAZO_DJEN.md`
- `docs/MANUAL_RECORRENTE_PARTES.md`
- `DOCUMENTACAO_JUNTADA.md`
- `DOCUMENTACAO_JUNTADA_REQUESTS.md`
- `DOCUMENTACAO_MOVIMENTACOES_RAG.md`
- `DOCUMENTACAO_SESSAO_PROJUDI.md`
- `FLUXO_COMPLETO.md`

Este manual é o ponto de partida; os documentos acima aprofundam cada área.

---

## 15. Resumo para retomar rápido

```powershell
cd D:\send_of_v4_win
.\.venv\Scripts\Activate.ps1
git pull origin feature/fila-peticoes-acoes
python manage.py migrate
python manage.py check
python manage.py runserver 127.0.0.1:8000
```

Antes de qualquer execução real: conferir prévia, polo, prazo, partes
eletrônicas e marcar a confirmação.

**Fluxo rápido da intimação em movimentação simples:**

```text
581 → Tipo de Documento = Intimação (5) → painel Autoras/Rés
    → motivo 3 / prazo (4 = 15 dias) → intimação individual
    → Concluir → "Processo movimentado com sucesso"
```

Se a RAG não estiver configurada no outro PC:

```powershell
python manage.py configurar_rag_intimacao_simples --rag-id 37
# ou
python manage.py configurar_rag_intimacao_simples `
  --processo 0002522-86.2026.8.05.0191
```
