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

Exemplo para causa de R$ 1.699,48 — faixa de R$ 1.500,01 a
R$ 2.500,00:

```text
Custas do processo (item I) ....... R$   363,98  (código 32077)
Recurso Inominado (item VI "c") ... R$   616,30  (código 40013)
Total do preparo .................. R$   980,28
```

Na prévia por fases, os dois DAJEs aparecem em linhas separadas no
relatório, para permitir desmarcar apenas o que já foi recolhido.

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

A detecção só marca **recurso contra a decisão dos embargos** quando
existe uma decisão de embargos antes do recurso. A mera existência de
embargos no processo não duplica a taxa recursal.

## Execução após o recurso

A calculadora não cria automaticamente uma nova taxa inicial de execução.
Ela mostra que atos específicos de execução — penhora, avaliação, etc. —
são cobrados conforme a Tabela I, se praticados.

## Custas do processo (item I)

A prévia por fases marca **Custas do processo (item I)** por padrão. É
essa linha que cobra o valor da causa, na faixa correspondente da Tabela
I. No Recurso Inominado ela continua aparecendo junto com a taxa do item
VI “c”, sem duplicidade.

## Ausência injustificada do autor à audiência

Conforme a nota I-15, na extinção do processo sem julgamento do mérito
pela ausência injustificada do autor a qualquer audiência, são devidas
todas as taxas do processo, salvo gratuidade da Justiça ou dispensa das
custas.

A tela tem o checkbox **Ausência injustificada do autor à audiência**.
Quando marcado, o sistema cobra o item I sobre o valor da causa e inclui
a observação da nota I-15 no relatório.

## Despesas por ato

Além das custas de fase, a prévia permite informar a quantidade de atos
praticados. Cada unidade é cobrada separadamente:

```text
Mandado/citação/intimação/notificação/entrega de ofício
  — por oficial de justiça ............................. R$ 158,06
AR / citação ou intimação por via postal ............... R$  19,84
Auto de penhora (incluída a avaliação) ................. R$ 357,56
Avaliação judicial por mandado ......................... R$ 238,38
Cálculo judicial ....................................... R$ 468,06
Pesquisa/restrição SISBAJUD/RENAJUD etc. ............... R$  32,86
Publicação de edital no Diário da Justiça .............. R$  48,12
Alvará/carta de sentença ............................... R$  47,72
Desarquivamento ........................................ R$  66,12
Restauração de autos ................................... R$ 273,04
Cópia digital de audiência ............................. R$  46,72
Transcrição de audiência ............................... R$  46,72
Cópia digital de processo .............................. R$  15,56
Carta precatória ....................................... R$ 233,98
Certidão de objeto e pé ................................ R$  23,82
```

A **certidão de objeto e pé** é rara em recurso. Em geral aparece no
início de ações criminais/ação penal, por isso fica no grupo das demais
hipóteses e com essa observação na tela.

### Pesquisa/restrição e penhora online

**SISBAJUD, RENAJUD, INFOJUD, SERASAJUD e assemelhados** são cobrados
pelo item XIII: **R$ 32,86 por consulta em cada sistema**, código
**91100**, já incluídos o cancelamento e as reiterações automáticas.

**Penhora/bloqueio online** não é auto de penhora por mandado. Ele entra
como pesquisa/restrição. A ordem e o resultado da mesma consulta contam
uma única vez.

O auto de penhora por mandado é outro ato: **R$ 357,56**, item IX,
código **43015**.

### Alvará

A cobrança do alvará é pela **expedição**, não pela solicitação:

- **R$ 47,72** por alvará expedido, item XVIII, código **91130**;
- pedido, juntada de petição de solicitação ou determinação para expedir
  ainda não gera a taxa;
- a nota I-28 alcança alvará de qualquer natureza, inclusive precatório
  e requisição de pequeno valor.

### Contadoria/cálculo judicial

O cálculo judicial é o item XXII: **R$ 468,06**, código **91145**, por
cálculo realizado. A quantidade detectada deve ser conferida, pois um
mesmo processo pode ter remessas e retornos de contadoria que não
correspondem a novos cálculos cobráveis.

O campo **Porte de remessa e retorno / outras despesas do recurso** é
típico de recurso em processo físico, conforme as tarifas dos Correios.

**Intimação eletrônica / DJEN:** é considerada publicação e não tem
cobrança adicional. A taxa de “publicação de edital” é somente para
edital no Diário da Justiça, não para DJEN.

Ao analisar o processo, o sistema tenta sugerir quantidades de AR,
mandado, penhora, avaliação e cálculo a partir das movimentações locais;
o usuário deve conferir antes de calcular.

### Como o sistema conta AR e mandado

- **AR:** conta uma vez por AR expedido, somente quando a
  citação/intimação foi enviada pelo correio. A juntada do aviso de
  recebimento é apenas a comprovação da mesma expedição; expedição e
  recebimento não são dois atos. Movimentações internas como “remetidos
  os autos para verificar retorno de AR” não contam.
- **Citação/intimação por cartório ou eletrônica/DJEN:** não gera custa
  de AR.
- **Mandado:** conta a partir da assinatura, uma vez por **mandado
  assinado**. Solicitação, expedição pendente de assinatura, entrega à
  central de mandados e devolução são etapas do mesmo mandado e não
  geram nova cobrança.

### Expedições sem AR juntado

Se houver citação/intimação **expedida** sem juntada de AR
correspondente, o sistema **não cobra automaticamente**. Ele apenas
mostra um alerta de conferência manual, com os números dos eventos:

```text
Conferência manual: 2 citação(ões)/intimação(ões) expedida(s) sem AR
(eventos 35, 36). Não foram incluídas automaticamente. Se foram
enviadas pelos Correios, ajuste a quantidade de AR na prévia.
```

Assim, uma intimação eletrônica ou sem comprovante não gera cobrança
indevida, mas o operador é avisado para conferir os autos.

## Onde usar

No menu:

```text
💰 Custas
```

Ou dentro de **Certidões → Custas do Recurso Inominado**.

A página tem duas modalidades:

- **Calculadora simples** — apenas valor da causa e gratuidade;
- **Prévia por fases** — custas do processo, recurso, embargos, recurso
  dos embargos, execução e ausência injustificada do autor.

Na prévia por fases é possível informar o número do processo. O sistema
tenta sugerir as fases pelas movimentações locais já sincronizadas, mas
os campos podem ser ajustados manualmente.

Se o processo ainda não estiver no banco local, a calculadora tenta
localizá-lo automaticamente no Projudi, cadastra o processo, importa o
valor da causa e as movimentações e faz a detecção. Isso exige que a
sessão do Projudi esteja sincronizada.

## Relatório de cobrança

As duas telas têm o botão **📄 Gerar relatório**:

- na **calculadora simples**, gera o relatório do preparo do Recurso
  Inominado com os dois DAJEs;
- na **prévia por fases**, gera o relatório com processo, fases, atos,
  despesas e total.

O relatório abre em uma página própria e tem o botão **🖨 Imprimir /
Salvar PDF**. O navegador pode salvar como PDF, sem depender de serviço
externo. O documento contém:

- identificação do processo e do valor da causa;
- fases consideradas;
- itens, bases legais, códigos e valores;
- total a recolher;
- observações e base legal;
- aviso de que é uma prévia interna, que não substitui a guia oficial.

### Identificação automática e conferência

No formulário, o sistema identifica o que é cobrável pelas movimentações
locais e já preenche as fases e as quantidades dos atos. Não é necessário
marcar cada ato:

- a fase detectada entra automaticamente;
- a quantidade do ato define a cobrança;
- quantidade vazia ou zero não cobra o ato;
- o usuário só ajusta a quantidade se necessário.

Na tela do relatório, todos os itens calculados aparecem **pré-marcados**.
Aí sim é possível:

- desmarcar o que já foi recolhido ou não deve entrar;
- marcar novamente o que precisa voltar;
- ver o total recalculado na hora;
- imprimir somente os itens marcados.

Esse uso é indicado para **cobrança complementar por preparo
insuficiente**: desmarque o que já foi pago e deixe marcado apenas o que
está faltando.

## Testes

```text
104 testes OK
```

## Migrações

Nenhuma migração de banco nesta entrega.
