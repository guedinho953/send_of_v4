# Auditoria das RAGs de bloqueio — 2026-12-02

Regra usada pelo botão **Analisar RAG**:

```text
RAG ativa
+ sem tipo_certidao
+ sem sequencia_cumprimento
= NÃO EXECUTAR
```

Exceção adicionada após a revisão:

```text
Atos que começam com CERTIFIQUE-SE
ou contêm CERTIDÃO DE / CERTIDAO DE
não são bloqueios; são RAGs incompletas.
```

## Bloqueios confirmados

| RAG | Ato | Motivo |
|---|---|---|
| 2527 | NÃO FAZER 2 - ATUALIZAR ENDEREÇO - AUDIÊNCIA | “Não fazer” explícito |
| 2532 | NÃO CUMPRIR 4 - DILIGÊNCIAS PENDENTES DO CARTÓRIO | “Não cumprir” explícito |
| 2553 | BLOQUEIO - DECURSO DO PRAZO... | Bloqueio explícito |
| 2554 | BLOQUEIO - DESPACHO DE ALVARÁ/CRÉDITO... | Bloqueio explícito |
| 2557 | BLOQUEIO - CANCELAMENTO DE AUDIÊNCIA... | Bloqueio explícito |
| 2558 | BLOQUEIO - BUSCA NO RENAJUD POR CHASSI... | Bloqueio explícito |
| 2593 | NÃO CUMPRIR - CONSULTA DE CARTA PRECATÓRIA... | “Não cumprir” explícito |
| 2641 | SEM MOVIMENTAÇÃO - VERIFICAR RESULTADO DA PESQUISA CNP | Importada do pacote |
| 2642 | SEM MOV - CNP + SOLICITAÇÃO DE OFÍCIO | Importada do pacote |
| 2643 | SOLICITAR INFORMAÇÕES DE PRECATÓRIA | Importada do pacote |
| 2645 | OFÍCIO CIAP - SOLICITANDO INFORMAÇÕES | Importada do pacote |

## Falsos positivos retirados da regra

| RAG | Ato | Ação recomendada |
|---|---|---|
| 2450 | CERTIFIQUE-SE TEMPESTIVIDADE E SEGURANÇA DO JUÍZO | Configurar `tipo_certidao` como `impugnacao_embargos_execucao`; não é bloqueio |
| 2644 | CERTIDÃO DE HONORÁRIOS | Não há tipo/modelo local específico; permanece fora do bloqueio até ser configurada |

## Observação adicional

A RAG **#2624 — Mero expediente** não é de bloqueio, mas aparece com
similaridade alta em textos genéricos de embargos. Ela deve ser revisada
separadamente para não pré-selecionar um decurso de penhora indevido.

## Testes

```text
6 testes do analisar RAG OK
```
