# Entrega — calculadora de custas do Recurso Inominado (Juizados/TJBA)

Data: 04/12/2026

## Fontes oficiais usadas

- Tabela de Custas TJBA 2026 — Decreto Judiciário nº 1075/2025, vigência
  01/01/2026:
  https://www.tjba.jus.br/portal/wp-content/uploads/2025/12/TABELA-DE-CUSTAS-TJBA-2026-C-DECRETO.pdf
- Orientações gerais sobre recolhimento de custas e DAJE:
  https://www.tjba.jus.br/portal/orientacoes-gerais-sobre-recolhimento-de-custas-processuais-e-preenchimento-de-daje/
- COFIS — Preparo de Recurso Inominado (Juizados Especiais):
  https://www.tjba.jus.br/portal/cofis-preparo-de-recurso-inominado-juizados-especiais/
- Lei Estadual nº 12.373/2011, alterada pela Lei Estadual nº 14.806/2024:
  https://www.legislabahia.ba.gov.br/documentos/lei-no-14806-de-26-de-dezembro-de-2024

## Regra do Recurso Inominado

Para cada recorrente, o preparo é composto por **dois DAJEs**:

1. **DAJE 5 — Recurso Inominado**: item VI “c” da Tabela I/2026;
   valor fixo de **R$ 616,30**, código **40013**.
2. **DAJE 1.2 — Custas do processo**: item I da Tabela I/2026,
   calculado sobre o **valor da causa**.

Exemplo para causa de R$ 10.000,00:

```text
Custas do processo (item I) ....... R$ 1.310,32
Recurso Inominado (item VI "c") ... R$   616,30
Total ............................. R$ 1.926,62
```

## Gratuidade

Se o recorrente for beneficiário da Justiça Gratuita, o preparo é zerado,
ressalvada a revogação do benefício.

## Embargos à execução

Conforme a nota I-13:

- em regra, não são devidas taxas dos embargos do executado;
- se os embargos forem julgados **improcedentes**, cabem as taxas do
  item V (incidentes processuais) — atualmente **R$ 421,22**, código
  **49050**;
- se forem embargos à execução de **título extrajudicial**, a base passa
  a ser o item I, calculado sobre o valor da causa.

A calculadora também permite indicar embargos parcialmente procedentes,
com aviso para conferência no caso concreto.

## Recurso contra a decisão dos embargos

Conforme a nota I-14, além das taxas dos embargos, são devidas as taxas
relativas ao Recurso Inominado (item I + item VI “c”).

## Execução após o recurso

A calculadora não cria automaticamente uma nova taxa inicial de execução.
Ela mostra que atos específicos de execução — penhora, avaliação, etc. —
são cobrados conforme a Tabela I, se praticados.

## Onde usar

No menu:

```text
💰 Custas
```

Ou dentro de **Certidões → Custas do Recurso Inominado**.

A página tem duas modalidades:

- **Calculadora simples** — apenas valor da causa e gratuidade;
- **Prévia por fases** — recurso, embargos, recurso dos embargos e
  execução.

Na prévia por fases é possível informar o número do processo. O sistema
tenta sugerir as fases pelas movimentações locais já sincronizadas, mas
os campos podem ser ajustados manualmente.

## Testes

```text
82 testes OK
```

## Migrações

Nenhuma migração de banco nesta entrega.
