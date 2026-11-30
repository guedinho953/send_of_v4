# Plano de importação seletiva — `send_of_v4_win` → `send_of_v4`

> Data: 2026-11-30
> Branch local de trabalho: `feature/certidoes-win`
> Referência: `/mnt/d/send_of_v4_win_snapshot`
> Objetivo: trazer do win apenas o que agrega, preservando as melhorias locais e separando RAGs de movimentação simples das RAGs complexas (certidão, mandado, ofício, intimação etc.).

## Atualização de escopo — 2026-11-30

Decisão atual:

1. **Não excluir** RAGs complexas. Apenas **desativá-las**.
2. Trabalhar, por enquanto, com:
   - RAGs de **movimentação simples**;
   - módulo de **certidões**;
   - módulo de **ofícios**;
   - módulo de **mandados**.
3. Importar do win as **RAGs de certidão**, incluindo **trânsito em julgado** e variações.
4. As RAGs complexas de movimentação ficam `active=False`; as RAGs de certidão permanecem ativas no canal de certidões.

> **Achado importante da inspeção:** as pastas do win encontradas em `E:\send_of_v4_win` e `E:\send_of_v4_portable_win` têm **0 RAGs** no SQLite e nos dados PostgreSQL copiados. O banco local tem 111 RAGs. Portanto, para importar as RAGs reais do win é necessário um dump/export do banco onde elas realmente estão. Se esse banco não existir mais, as RAGs de certidão terão de ser recriadas a partir dos templates/scripts/documentação do win (`prazo_djen`, `RAG_DESPACHO_IMPUGNACAO_EMBARGOS.md`, `processes/0021...`).

### Inspeção do git do win

O repositório `E:\send_of_v4_win` é um repositório Git ativo. Ele contém, ainda não commitados:

```text
processes/rag_movimentacao.py
exportar_rags_movimentacao_dump.py
exportar_rags_movimentacao_json.py
processes/management/commands/configurar_rag_intimacao_simples.py
```

Também há um dump PostgreSQL em:

```text
E:\Ivan Guedes\send_of_v4_backup_2026-08-21\backups\sendof_20260821_194802.sql.gz
```

Esse dump tem **108 RAGs**, das quais **9** são de movimentação simples. O próprio manual do win informa que essas 9 já foram importadas para o local; a conferência local confirma que as 9/equivalentes já existem.

As RAGs de **certidão com `tipo_certidao` e a de trânsito em julgado não estão nesse dump**. Também não estão nos bancos acessíveis do win (0 RAGs). Elas precisam vir de um dump mais novo do outro PC ou ser recriadas a partir de `prazo_djen`/`transito_julgado_service`/templates.

### Estado local após a classificação

```text
RAGs locais: 111
Simples:      6
Certidão:     7
Bloqueio:    16
Complexas:   82
Complexas de movimentação ativas: 40
```

As 40 RAGs complexas de movimentação foram **desativadas**, com backup em:

```text
var/backups/rags_antes_desativacao_20261130_140039.json
```

As RAGs de certidão, bloqueio, ofício e mandado não foram apagadas.

### Execução em 2026-11-30 (pacote `F:\send_of_v4_db_2026-11-30`)

O pacote foi localizado e importado seletivamente:

```text
dados_rag.json: 45 RAGs, 15 modelos, 1 bem de adjudicação
RAGs de certidão importadas: 18 (8 ativas, 10 inativas como no win)
  - trânsito em julgado: 2 (ativas)
  - decurso de manifestação sobre adjudicação: 5
  - pagamento/impugnação/penhora: 4
  - cumprimento de sentença: 3
  - impugnação/embargos à execução: 2
  - decurso de pagamento: 1
  - decurso de cumprimento de liminar: 1
Modelos novos: 13
Modelos locais preservados: 2
  - Certidão de Decurso de Prazo para Pagamento Voluntário
  - Ofício 20º BPM — Apresentação de Policiais
```

Foram portados:

- `processes/rag_movimentacao.py` e o comando de classificação;
- `RagCertidaoCreateView` + `certidao_rag_form.html`;
- `CriarRagMovimentacaoView` com modo certidão/movimentação e RAG base;
- `ExecutarRagMovimentacaoView`;
- `configurar_rag_intimacao_simples`;
- campos novos de `RAGExample` e `BensEventoAdjudicacao`;
- ofício DEPOL com escolha `auto`, `com` cópia do parecer do MP ou `sem` cópia.

Commit local: `7c22521 feat: importa rags de certidao e ferramentas do win`.

---

## 1. Princípios

1. **Não fazer merge cego** do win. As duas linhas de migrations e vários fluxos divergiram.
2. **Não copiar migrations do win**. Portar o conteúdo e criar migrations novas depois da última migration local.
3. **Preservar o que o local já tem de melhor**: registro unificado de certidões, calendário, decurso 581 + intimação, embargos com segurança, fila de movimentações em cards, busca por evento, nota de 75% da RAG, pesquisa/rastreio de ofícios e férias CNJ.
4. **Separar por escopo, não por exclusão cega**. RAG complexa pode continuar ativa para certidão/mandado/ofício, mas não deve disputar match com movimentação simples.
5. **Toda alteração de RAG é reversível**: backup JSON, importação idempotente, `--dry-run`, rollback documentado.

---

## 2. Estado atual local — preservar

Já implementado e não deve ser substituído pelo win:

- `CertidaoRegistro` unificado e migration `projudi/0020_certidaoregistro.py`.
- Calendário forense visual (`/projudi/calendario/`) e feriados CNJ/30-10.
- Decurso de pagamento com prévia, 581 (Intimação) + intimação eletrônica da parte autora, sem AR/mandado/precatória.
- Certidão de Impugnação/Embargos com:
  - tempestividade;
  - segurança integral/parcial/nenhuma;
  - FONAJE 117;
  - juntar + intimar embargado quando tempestivo.
- Fila de movimentações em cards, escolha de modelo, campos de evento/data/parte e nota de semelhança da RAG (75%).
- Busca de data pelo evento (`evento_processo_service.py`), com prioridade para publicação efetiva no DJEN.
- Pesquisa e rastreio de ofícios por número/processo/destinatário/assunto e detalhe de retorno.
- Melhorias recentes de publicação DJEN e feriados.
- Ações e filtros do `RAGExampleAdmin` que já foram portados do win.
- Scripts locais `_auditar_rags.py`, `_dump_rags_json.py` e `aplicar_correcoes_rags.py`.

---

## 3. Inventário do win

### 3.1 Trazer com prioridade

| Item | Valor | Ação |
|---|---|---|
| Ofício DEPOL com/sem cópia do parecer do MP | Falta no local; alto valor operacional | Portar template, gerador e preview; incluir no dashboard de ofícios |
| RAGs simples de movimentação | Base pedida pelo usuário | Exportar do banco do win, classificar e importar |
| `app_paths.py` | Caminhos temporários portáveis (Windows/WSL/Linux) | Portar e substituir `/tmp` hardcoded |
| `juntar_service.py` / `juntar_views.py` e `acoes_agendadas.py` | Juntar/intimar + localizador/contadoria/conclusão agendados | Comparar com o fluxo local e portar apenas o que falta |
| `prazo_djen.py` e textos públicos de prazo | Tempestividade/publicação/início/termo final | Portar partes ainda ausentes, sem substituir o gerador local |
| Aprendizados de RAG (`docs/MELHORES_RAGS_JSON.md`, `docs/APRENDIZADOS_2026-08-20.md`) | Regras de shadowing, polos, fallback, trava de penhora | Usar como referência de curadoria |
| Ferramentas de auditoria/dump de RAG | Já existem no local | Consolidar em comandos e ações de admin |

### 3.2 Trazer apenas seletivamente

- `peticoes_inominado.py`, `partes_inominado.py`, `verificacao_inominado.py`: comparar com o fluxo local de petições; portar só identificação de recorrente/partes que ainda faltar.
- `cumprimento_service.py`: o win tem tracker de penhora, trava de decurso e papéis de parte; o local tem melhorias próprias de certidão. Fazer merge por função, com testes.
- `intimacao_service.py`: o local já tem `evento_processo_service.py`; não duplicar.
- Manuais Windows, `.bat`, PostgreSQL portátil: opcional, separar em fase de portabilidade.

### 3.3 Não trazer

- Migrations do win com numeração conflitante (`processes/0020`–`0031`, `projudi/0016`–`0024`).
- `db.sqlite3` do snapshot: ele tem 0 RAGs; não é a base real de RAGs do win.
- Templates/fluxos que substituiriam as melhorias locais de certidão e decurso.
- Dados de cookies, `var/`, `media/`, senhas.

> **Importante:** as RAGs reais do win estão no PostgreSQL da máquina Windows, não no `db.sqlite3` do snapshot. A exportação deve ser feita lá ou a partir de um dump/JSON confiável.

---

## 4. Arquitetura de RAGs: simples × complexas

### 4.1 Classificação operacional

Criar `processes/rag_classificacao.py` com uma função pura:

```python
classificar_rag(rag) -> str
```

Categorias:

| Categoria | Regra |
|---|---|
| `bloqueio` | `frases_bloqueio` preenchido ou RAG marcada como não cumprir |
| `oficio` | sequência com `oficio` ou template de ofício |
| `mandado` | sequência com `mandado`/`solicitar_expedicao` ou template de mandado |
| `certidao` | `tipo_certidao` preenchido, template de certidão ou passo de certidão/prazo |
| `complexa` | passo de `intimacao`, `intimacao_eletronica`, `certidao`, `prazo`, `contadoria`, `conclusao`, ou sequência mista |
| `simples` | somente `movimentacao`, `localizar`, `vistas_mp` e sem documento/certidão |
| `indefinida` | não se encaixa ou precisa revisão manual |

Prioridade de classificação: `bloqueio` > `oficio` > `mandado` > `certidao` > `complexa` > `simples`.

### 4.2 Persistência recomendada

Para o filtro de runtime ser rápido e o admin ficar simples, recomendo persistir:

```python
categoria_operacional = CharField(choices=..., default='indefinida')
participa_movimentacao_simples = BooleanField(default=False)
origem_importacao = CharField(blank=True)  # local | win | manual
```

- A classificação é recalculada por comando/ação, não no `save()`.
- RAGs complexas **não precisam ser desativadas globalmente**; basta `participa_movimentacao_simples=False`.
- Se o usuário quiser realmente desligar uma RAG complexa, usar `active=False` com backup.

### 4.3 Roteamento por canal

- **Movimentação simples**: consulta apenas `categoria_operacional in ('simples', 'bloqueio')`.
- **Certidões**: consulta `certidao`/`complexa` com `tipo_certidao`.
- **Mandados/ofícios**: consulta suas categorias específicas.
- `buscar_cumprimentos_similares(texto, ..., categorias=None)` ganha o filtro.
- `certidao_sugestao.py` passa categorias de certidão.
- `rag_router.py` recebe o canal e nunca executa RAG de outro canal.
- A nota de 75% e o relatório de shadowing continuam valendo.

### 4.4 Shadowing

Adicionar ao relatório de auditoria:

- RAGs com texto muito parecido;
- qual delas vence pelo critério atual (`jaccard`, `excesso`, `id`);
- RAGs complexas que estão sombreando simples;
- sugestão de desativar no canal simples ou ajustar o texto.

---

## 5. Importação das RAGs de certidão e das simples

### 5.0 RAG de certidão × RAG complexa de movimentação

São coisas diferentes:

- **RAG de certidão**: sugere um modelo de certidão, normalmente com `tipo_certidao` e `suggested_templates`. Deve continuar ativa no canal de certidões.
- **RAG complexa de movimentação**: executa vários atos (mandado, ofício, intimação, contadoria, conclusão). Deve ser **desativada** neste momento, sem apagar.

Exemplos de RAGs de certidão a trazer/recriar do win:

- trânsito em julgado;
- tempestividade;
- decurso de pagamento;
- impugnação/embargos à execução;
- custas da execução;
- contrarrazões/recurso inominado;
- outras certidões de prazo.

O win tem a base para isso em:

- `projudi/management/commands/prazo_djen.py`;
- template `processes/0021_certidao_tempestividade_djen.py`;
- `docs/PRAZO_DJEN.md`;
- `docs/RAG_DESPACHO_IMPUGNACAO_EMBARGOS.md`;
- registros históricos `var/prazo_djen.jsonl`.

Antes de importar, mapear cada RAG para um `tipo_certidao` local válido. Se o win usar `inominado` com `transito=True` para trânsito, decidir se o local cria um tipo novo `transito_julgado` ou reutiliza o tipo existente.

### 5.1 Exportação no win

Criar no win um exportador neutro, sem IDs locais:

```bash
python manage.py exportar_rags_json --output rags_win_2026-11-30.json
```

Formato por RAG:

```json
{
  "processo": "0000000-00.0000.8.05.0191",
  "evento_despacho": "123",
  "despacho_ato": "...",
  "despacho_observacao": "...",
  "despacho_data": "...",
  "despacho_autor": "...",
  "tipo_certidao": "",
  "sequencia_cumprimento": [],
  "frases_bloqueio": [],
  "exigir_todas_frases": false,
  "suggested_templates": ["Nome do template"],
  "active": true
}
```

### 5.2 Importação local

Criar `manage.py importar_rags_win` com:

```bash
python manage.py importar_rags_win \
  --arquivo rags_win_2026-11-30.json \
  --somente-simples \
  --dry-run
```

Depois de revisar:

```bash
python manage.py importar_rags_win \
  --arquivo rags_win_2026-11-30.json \
  --somente-simples \
  --aplicar
```

Regras:

- `--dry-run` mostra: total, por categoria, duplicatas, processos ausentes, templates ausentes e shadowing.
- Deduplicação por chave estável:
  `sha256(processo + despacho_ato normalizado + despacho_observacao normalizada + sequência)`.
- **Precedência local**: se já existe RAG simples equivalente no local, manter a local e pular a do win.
- Mapear processo por número; se não existir, criar stub `Process` com tenant local e `status='analyzing'`.
- Mapear templates por nome; RAGs simples normalmente não têm templates.
- Importar `active=True` somente para simples/bloqueio aprovados.
- Nunca importar complexas nesta etapa.

### 5.3 Segregação das complexas locais

1. Exportar todas as RAGs locais antes.
2. Rodar classificação.
3. Marcar `participa_movimentacao_simples=False` nas complexas.
4. Opcionalmente, para as complexas que não são usadas por nenhum módulo, `active=False`.
5. Não apagar nenhuma RAG.

Relatório esperado:

```text
RAGs locais: total / simples / complexas / bloqueios / indefinidas
Importadas do win: X
Duplicadas ignoradas: Y
Complexas segregadas do canal simples: Z
```

### 5.4 Rollback

- Restaurar backup JSON local.
- Reativar `active=True` / `participa_movimentacao_simples=True`.
- Reverter a migration de campos (se houver) ou apenas limpar os campos.
- Reimportar a versão anterior das RAGs.

---

## 6. Gestão facilitada de RAGs

### 6.1 Admin

Aproveitar o `RAGExampleAdmin` local (que já tem várias melhorias do win) e acrescentar:

- coluna `categoria_operacional`;
- coluna `participa_movimentacao_simples`;
- filtros: categoria, canal, bloqueio, fluxo, ativo;
- ações:
  - `Classificar/reclassificar`;
  - `Marcar como simples`;
  - `Marcar como complexa`;
  - `Desativar no canal simples`;
  - `Ativar no canal simples`;
  - `Clonar como simples`;
  - `Exportar JSON`;
  - `Testar match`.

### 6.2 Comandos

```text
classificar_rags
exportar_rags
importar_rags_win
auditar_rags
testar_match_rag "texto do despacho"
```

`testar_match_rag` deve mostrar top 5 com:

```text
id | categoria | jaccard | excesso | ativa | shadowing?
```

### 6.3 Página de diagnóstico (opcional, fase posterior)

Uma tela simples em `/projudi/rags/diagnostico/` para colar um despacho e ver:

- RAGs candidatas;
- percentual de semelhança;
- qual venceria;
- se é simples/complexa;
- se está sombreando outra.

### 6.4 Ferramentas do win já identificadas

O repositório do win tem ferramentas próprias para criação/gestão de RAGs que devem ser portadas:

| Ferramenta | O que faz |
|---|---|
| `processes/rag_movimentacao.py` | Define e filtra RAG de movimentação simples (já portado para o local) |
| `CriarRagMovimentacaoView` (`projudi/certidao_views.py`) | Cria RAG a partir do documento/texto de uma movimentação; modo `certidao` ou `movimentacao`; permite clonar a sequência de uma RAG base |
| `RagCertidaoCreateView` + `certidao_rag_form.html` | Cria RAG de certidão + modelo em uma única tela, com cálculo de tempestividade, eventos, segurança, modo de saída e placeholders |
| `executar_rag_movimentacao` (`projudi/urls.py`) | Executa uma RAG simples diretamente pela fila de movimentações |
| `configurar_rag_intimacao_simples` | Grava a configuração de intimação de uma RAG simples (polo, prazo, observação, fluxo) |
| `exportar_rags_movimentacao_json.py` | Exporta RAGs simples de um SQLite |
| `exportar_rags_movimentacao_dump.py` | Exporta RAGs simples de um dump PostgreSQL |
| `importar_rags_movimentacao` | Importa RAGs simples do JSON/SQLite |

O formulário `RagCertidaoCreateView` é especialmente importante para o caso do **trânsito em julgado**: ele permite criar a RAG de certidão sem depender de um dump antigo, usando o texto do despacho, os eventos e o modelo de certidão.

### 6.5 Campos de RAG necessários para portar o formulário de certidão

O win evoluiu o `RAGExample` com campos que o local ainda não tem. Antes de portar o formulário de certidão, criar uma migration aditiva em `processes` com:

```text
evento_peticao
evento_intimacao
intimacoes (JSON)
seguranca_juizo
similaridade_minima
acoes_fluxo (JSON)
prazo_dias
modo_saida
observacao_tempestiva
observacao_intempestiva
```

Também ampliar `CERTIDAO_CHOICES` para incluir, no mínimo:

```text
transito_julgado
decurso_manifestacao_adjudicacao
decurso_cumprimento_liminar
```

Esses campos são pré-requisito para importar as RAGs de certidão do win sem perder informação e para o formulário de criação de RAG funcionar.

---

## 7. Fases de implementação

### Fase 0 — Preparação (0,5–1 dia)

- Congelar alterações de RAG.
- Backup do PostgreSQL e exportar RAGs locais em JSON.
- Criar branch `feature/rag-separacao-win`.
- Levantar contagem local por categoria com script.
- Confirmar acesso ao PostgreSQL do win para exportar as RAGs reais.

**Aceite:** backup validado e inventário local/win gerado.

### Fase 1 — Classificação e diagnóstico (2–3 dias)

- Criar `processes/rag_classificacao.py`.
- Criar migration para `categoria_operacional`, `participa_movimentacao_simples`, `origem_importacao` (se aprovado).
- Criar comando `classificar_rags`.
- Adicionar filtros/colunas no admin.
- Criar relatório de shadowing e duplicatas.

**Aceite:** toda RAG local classificada; nenhuma alteração de comportamento ainda.

### Fase 2 — Backup, desativação e RAGs de certidão (2–4 dias)

- Exportar todas as RAGs locais em JSON.
- Classificar localmente simples × certidão × complexa.
- **Desativar** (`active=False`) as RAGs complexas de movimentação, sem excluir.
- Manter ativas as RAGs de certidão existentes e as dos módulos de ofício/mandado.
- Importar do win as RAGs de certidão disponíveis (trânsito em julgado, tempestividade etc.).
- Se o banco do win não tiver as RAGs, recriá-las a partir de `prazo_djen`/templates/documentação, começando por trânsito em julgado.
- Revisar duplicatas, templates e processos ausentes com `--dry-run`.

**Aceite:** complexas de movimentação desativadas; certidões continuam funcionando; RAGs de certidão importadas ou recriadas; backup disponível.

### Fase 3 — Separação no runtime (2–4 dias)

- Adicionar `categorias` ao `buscar_cumprimentos_similares`.
- Ajustar `certidao_sugestao.py`, `rag_router.py` e fila de movimentações.
- Fila simples mostra apenas ações simples.
- Fila de certidões continua mostrando certidão/embargos/decurso.
- Manter o limiar de 75% e a nota de semelhança.

**Aceite:** um despacho de movimentação simples não retorna RAG de certidão/mandado/ofício; um despacho de certidão continua retornando a RAG correta.

### Fase 4 — Gestão de RAGs (2–3 dias)

- Ações em lote no admin.
- Portar `CriarRagMovimentacaoView` (criar RAG de movimentação, inclusive a partir de uma RAG base).
- Portar `RagCertidaoCreateView` + `certidao_rag_form.html` (RAG de certidão + modelo em uma tela).
- Portar `executar_rag_movimentacao` e `configurar_rag_intimacao_simples`.
- Comandos `testar_match_rag` e `auditar_rags` consolidados.
- Exportação/importação pelo admin ou comando.
- Documentação operacional.

**Aceite:** é possível criar, duplicar, classificar, testar, exportar e desativar RAGs sem editar JSON manualmente. O formulário de certidão permite criar a RAG de trânsito em julgado.

### Fase 5 — Ports seletivos do win (3–5 dias)

Ordem sugerida:

1. `app_paths.py` e remoção de `/tmp`.
2. Ofício DEPOL:
   - template;
   - gerador com cópia do parecer e sem cópia (somente diligências);
   - preview;
   - opção no dashboard de ofícios.
3. `juntar_service`/`acoes_agendadas` que ainda faltarem no local.
4. Partes/recorrente e textos de prazo que ainda faltarem.
5. Certidão de trânsito em julgado e RAG correspondente, usando o template e o `prazo_djen` do win como referência.
6. Tracker de penhora/decurso do `cumprimento_service`, com testes.

**Aceite:** DEPOL gera preview com/sem cópia; nenhuma regressão nos fluxos locais.

### Fase 6 — Homologação e rollout (2–3 dias)

- Rodar suite de regressão local.
- Testar com processos reais em staging.
- Ativar feature flag de separação.
- Monitorar logs de match e execução.
- Documentar rollback.

---

## 8. Migrations e compatibilidade

- Não copiar migrations do win.
- Criar novas migrations locais depois das atuais:
  - `processes`: próxima disponível depois de `0038`.
  - `projudi`: próxima disponível depois de `0025`.
- Migrations de dados devem ser idempotentes (`update_or_create`) e reversíveis.
- Campos novos entram com default seguro; nenhuma RAG é apagada.
- Templates do win devem ser recriados por nome e conteúdo local, não por ID.

---

## 9. Testes e critérios de aceite

### Testes automatizados

- `test_rag_classificacao.py`: cada categoria e prioridade.
- `test_importacao_rags.py`: dry-run, idempotência, precedência local, processo/template ausente.
- `test_rag_separacao.py`: simples não retorna complexa; certidão não retorna simples.
- `test_rag_shadowing.py`: relatório identifica vencedor e redundâncias.
- `test_depol_oficio.py`: com cópia e sem cópia, extração de diligências.

### Regressão local obrigatória

- Decurso 694/2019: evento 77/84, publicação 03/11, início 04/11.
- Embargos: tempestivo/intempestivo, segurança integral/parcial/nenhuma, juntar + intimar.
- Calendário: 30/10 sem expediente; 12/11 e 13/11 CNJ.
- Ofícios: busca por número/processo/destinatário e detalhe de retorno.
- Certidões: recurso inominado, contrarrazões, impugnação/cumprimento, penhora.

### Critérios de aceite finais

- Nenhuma RAG simples local foi perdida.
- Nenhuma RAG complexa foi apagada.
- RAGs simples do win importadas sem duplicatas.
- Fila simples não usa RAG complexa.
- Fila de certidões continua funcionando.
- Nota de 75% e shadowing visíveis.
- DEPOL com/sem cópia disponível.
- Rollback testado.

---

## 10. Riscos e mitigação

| Risco | Mitigação |
|---|---|
| Desativar complexas em excesso e quebrar certidões | Usar `participa_movimentacao_simples=False`, não `active=False`, até validar |
| Classificação errada | Dry-run, relatório, revisão manual das `indefinidas` |
| RAGs duplicadas/sombreamento | Chave de deduplicação + relatório de shadowing |
| Processo do win não existe no local | Stub por número ou processo sintético, com log |
| Template do win com ID diferente | Mapear por nome; RAGs simples não usam template |
| Perda de dados | Backup JSON + `pg_dump` antes de qualquer alteração |
| Conflito de migrations | Novas migrations locais; nunca copiar numeração do win |
| Regressão em fluxos locais | Feature flag + testes de regressão + rollout gradual |

---

## 11. Decisões pendentes

1. **Desativar complexas globalmente ou só no canal simples?**
   - Decisão atual: desativar (`active=False`) as RAGs complexas de movimentação, sem apagar. As RAGs de certidão permanecem ativas no canal de certidões.
2. **Persistir categoria no banco ou calcular em runtime?**
   - Recomendação: persistir para filtro rápido e gestão; recalcular por comando.
3. **Fonte das RAGs do win**: PostgreSQL do win ou dump JSON?
   - As pastas `E:\send_of_v4_win` e `E:\send_of_v4_portable_win` foram inspecionadas e estavam com 0 RAGs. É necessário um dump do banco onde as RAGs reais estão, ou recriar as RAGs de certidão a partir de `prazo_djen`/templates/documentação.
4. **Quais RAGs simples são a fonte de verdade em caso de duplicata?**
   - Recomendação: local primeiro; importar do win só o que não existir.
5. **Portar DEPOL antes ou depois da separação de RAGs?**
   - Recomendação: depois da Fase 2, pois é um fluxo independente e de baixo risco.
6. **Trânsito em julgado**: reutilizar `inominado` com `transito=True` ou criar `tipo_certidao='transito_julgado'`?
   - Decidir antes da importação/recriação da RAG.

---

## 12. Próximos passos imediatos

1. Confirmar acesso ao banco do win para exportar as RAGs reais.
2. Rodar o inventário local e exportar backup JSON.
3. Aprovar a regra de classificação e a decisão “canal simples × global”.
4. Implementar Fase 1 (classificação + diagnóstico) sem alterar comportamento.
5. Só depois importar e separar as RAGs.
