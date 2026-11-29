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

# Testes principais
python manage.py test test_juntar_intimar test_peticoes_fila_views test_certidao_modelos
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
| `581` | TD / Tipo Documental. Usado para juntar certidão, intimação e certas observações. |
| `11383` | Cumprimento de Ofício / observação direta. Usado na previsão de trânsito e conclusão/contadoria. |
| `848` | Trânsito em Julgado (Mov848), por parte ou por polo. |
| `493` | Vistas ao Ministério Público. |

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
(581/11383), `localizar` (altera o localizador do processo) e, quando
necessário, `intimacao_eletronica` sem AR/mandado/ofício/certidão.

Para a intimação eletrônica funcionar pela fila, a RAG precisa do passo
`intimacao_eletronica` e a execução precisa receber o link
`MovimentarAnalise?codAnalise=...` da movimentação. O código usa esse
link para abrir o fluxo de análise e concluir a intimação.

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

### Criar uma RAG nova a partir de uma RAG base

Na lista de movimentações:

1. Escolha uma RAG no campo **“Nova RAG simples (sem base)”**.
2. Clique em **⚙️ Nova RAG de movimentação**.

Se escolher uma RAG base, o sistema copia o `sequencia_cumprimento` dela
para a nova RAG. O texto de matching (`despacho_observacao`) vem da
movimentação atual. Se não escolher base, ele cria uma RAG simples com um
único passo de movimentação.

Na própria fila de movimentações, quando o despacho casa com uma RAG de
movimentação simples, aparece:

- o rótulo **⚙️ RAG de movimentação**;
- o botão **⚙️ Executar RAG de movimentação** para rodar aquela RAG
  específica no processo.

A sugestão inclui RAGs sem certidão, desde que a sequência seja só de
movimentação/localizador.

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
    'projudi\movimentacao_service.py',
    'projudi\movimentacao_views.py',
    'projudi\juntar_service.py',
    'projudi\juntar_views.py',
    'projudi\transito_julgado_service.py',
    'projudi\transito_julgado_views.py',
    'projudi\peticoes_views.py',
    'projudi\certidao_views.py',
    'projudi\prazo_service.py',
    'projudi\models.py'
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

---

## 11. Checklist antes de executar algo real no Projudi

- [ ] Sessão do Projudi válida.
- [ ] Processo correto (CNJ e número interno).
- [ ] Certidão/prévia conferida.
- [ ] Parte, polo e prazo conferidos.
- [ ] Só partes eletrônicas marcadas na intimação.
- [ ] Fluxo correto: só observação, + intimação, + conclusão ou ambos.
- [ ] Nada de cumprimento na 11383.
- [ ] Confirmação marcada na tela.
- [ ] Após executar, conferir a movimentação e os logs.

---

## 12. Problemas comuns e onde olhar

| Sintoma | Onde olhar |
| --- | --- |
| Sessão expirada | cookies/`PROJUDI_COOKIES_FILE`, tela de sessão |
| URL do processo não cadastrada | `processo_lookup.localizar_processo`, `_processo_url` |
| Número interno não encontrado | URL precisa ter `DadosProcesso?numeroProcesso=...` |
| 11383 não preenche Ato Ordinatório | clicar `#btnBuscaMovimentacao` |
| Painel de cumprimento aparecendo na 11383 | não abrir `divPanelCumprimento` |
| Intimação marca todas as partes | conferir `partesAutora`/`partesRe` e duplicidades |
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
