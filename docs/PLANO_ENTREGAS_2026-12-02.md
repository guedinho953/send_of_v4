# Plano de implantação — entrega de 02/12/2026

**Data da análise:** 03/12/2026
**Entrega analisada:** `F:\ENTREGA_WIN_2026-12-01\` (arquivos de 02/12/2026 19:36)
**Pacote focado:** `F:\ENTREGA_ANALISAR_RAG_2026-12-02\`
**Origem:** branch `feature/certidoes-win`

## 1. Veredito

A entrega é **interessante e vale implementar por fases**, mas **não deve ser
copiada inteira**. O bundle e o patch são válidos; o pacote mistura melhorias
boas com arquivos de uma base anterior à do projeto local.

### Verificação feita

- `git bundle verify`: **OK**;
- bundle completo, branch `feature/certidoes-win`, HEAD `eb9f92f`;
- o documento de instalação cita `60d655d` como último commit — está
  **desatualizado** em relação ao bundle;
- `git apply --numstat`: patch válido, **71 arquivos**, ~9.800 linhas;
- `rag_movimentacoes_2026-12-02.json`: 4 RAGs (2647, 2648, 2650, 2651);
- `rag_export_sem_mov.json` **não está dentro do pacote ENTREGA_WIN**; está no
  pacote `ENTREGA_ANALISAR_RAG_2026-12-02`;
- script do CNP no win aceita `--dry-run`; o script local foi ajustado para
  também aceitar;
- RAGs novas locais de 02/12: #61, #62, #63, #64, #65, #66 e #60 (CNP 21828).

## 2. O que já está pronto no local

- botão **Analisar RAG** com cache e análise sob demanda;
- contrato com `template_nome`, similaridade e alternativas;
- RAG de bloqueio (`rag_e_bloqueio`) e “🚫 Não executar”;
- RAG CNP 21828;
- paginação 28/página, última página com o restante;
- ordem “RAGs similares primeiro”;
- link no número do processo e correção da ordem processo/formulário;
- RAGs de bloqueio exportadas (6 ativas).

## 3. Lacunas em relação à entrega

| Item | Local | Ação |
|---|---|---|
| Calendário interativo (views, template, rotas) | não tem | portar |
| Modal de calendário na fila | não tem | portar |
| `RAGExample.rag_base` | não tem | migração + admin |
| `MovimentacaoRecord.enviar_contador` | não tem | migração |
| Certidão de decurso da penhora | não tem | modelo + migração |
| Layout win dos embargos | parcial | adaptar modelos |
| Layout da adjudicação | parcial | adaptar modelos |
| RAG simples nova a partir de outra | não tem | view/template |
| Intimação individual por nome | parcial | executor + testes |
| Placeholders dinâmicos de contadoria | parcial | extrator + testes |

> O `processes/models.py` do bundle está **atrás** do local. Não copiar.

## 4. Fases recomendadas

### Fase 0 — Preparação (0,5 dia)

- backup do banco e do código;
- branch `feature/entrega-2026-12-02`;
- `python manage.py check`;
- rodar os testes atuais.

### Fase 1 — Calendário interativo (0,5–1 dia) — **prioridade**

**Status local (03/12):** página standalone implementada; modal na fila fica
para a etapa seguinte.

Por que primeiro: os modelos `Feriado`, `SuspensaoPrazo` e o `PrazoService`
**já existem** no local. O risco é baixo.

Portar do bundle:

```text
projudi/calendario_views.py
templates/projudi/calendario_forense.html
rotas calendario/, calendario/dados/, calendario/calcular/,
      calendario/marcar/, calendario/remover/
projudi/tests/test_calendario_interativo.py
```

Ordem:

1. views + rotas + template standalone;
2. testar abrir calendário, marcar feriado, marcar suspensão, remover;
3. testar calculadora (úteis/corridos/decadencial + DJEN);
4. depois adicionar o botão/modal **📅 Calculadora / Calendário** na fila.

Aceite:

```text
abre o calendário; marca/remove; calcula prazo; usa feriados do banco.
```

### Fase 2 — RAGs criadas em 02/12 (0,5 dia)

- importar `rag_export.json` em dry-run;
- importar só novos;
- importar `rag_export_sem_mov.json` **sem** a RAG genérica #2;
- conferir #61, #62, #63, #64, #65, #66 e #60 (CNP);
- rodar `verificar_rags_sem_mov.py`.

Aceite:

```text
6 bloqueios ativos; CNP responde 21828; #2 revisada/desativada.
```

### Fase 3 — Analisar RAG e UI (0,5 dia)

O grosso já está feito. Falta conferir no outro PC:

- bloqueio não aparece como executável;
- ordem “RAGs similares primeiro”;
- formulário junto do processo;
- número do processo clicável;
- 28 por página.

### Fase 4 — Certidões e migrações (1–2 dias)

Portar, adaptando a numeração local:

```text
processes/0044_certidao_decurso_penhora.py
processes/0045_certidoes_embargos_layout_win.py
processes/0046_certidao_adjudicacao_layout.py
projudi/0030_movimentacaorecord_enviar_contador.py
```

Cuidados:

- conferir se os modelos já existem com outro nome;
- não sobrescrever conteúdo personalizado;
- testar decurso de penhora, adjudicação e embargos tempestivo/intempestivo.

### Fase 5 — Recursos avançados de RAG (2–3 dias)

- `RAGExample.rag_base` + admin;
- tela “nova RAG simples a partir de outra”;
- intimação individual por `parte_nome`;
- placeholders dinâmicos de contadoria e documento atual;
- observação quando o localizador já existe.

### Fase 6 — Testes e fechamento (0,5 dia)

```bash
python manage.py check
python manage.py test projudi.tests
python scripts/verificar_analisar_rag.py
python scripts/verificar_rags_sem_mov.py
```

Checklist manual da entrega (calendário, bloqueios, certidões, RAG).

## 5. Riscos

- **Alto:** aplicar patch/bundle inteiro em base diferente.
- **Alto:** importar a RAG #2 “Mero expediente” sem revisar.
- **Médio:** migrações de modelos de certidão sobrescrevendo layout local.
- **Médio:** modal de calendário no template divergente da fila.
- **Baixo:** calendário standalone e views, pois os modelos já existem.

## 6. Decisão recomendada

Começar por **Fase 1 (calendário)** + **Fase 2 (RAGs de 02/12)**, que são as
de melhor relação valor/risco. Depois avaliar as certidões e os recursos
avançados de RAG.

Não aplicar o bundle inteiro. Usar o bundle como referência e portar por
funcionalidade.
