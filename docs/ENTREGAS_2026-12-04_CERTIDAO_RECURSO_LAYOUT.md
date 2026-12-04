# Entrega — layout da Certidão de Recurso Inominado

Data: 04/12/2026

## Ajuste

O cabeçalho da **Certidão de Recurso Inominado** foi refeito para ficar
mais limpo, sem a tabela com traços entre rótulo e valor.

Antes:

```text
PROCESSO N.º    -    0002286-37.2026.8.05.0191
RECORRENTE      -    BANCO PAN S A
```

Agora os dados ficam em um bloco destacado, com o número do processo em
primeiro plano e o recorrente logo abaixo:

```text
PROCESSO N.º  0002286-37.2026.8.05.0191
RECORRENTE    BANCO PAN S A
```

Depois da primeira melhoria, os tamanhos de fonte foram aumentados:

- corpo: 13pt;
- título: 17pt;
- dados do processo: 12pt;
- rodapé: 9pt.

Também foram ajustados:

- tamanho das fontes;
- espaçamento do título;
- alinhamento do corpo;
- bloco de assinatura e rodapé;
- exibição do recorrente apenas quando houver valor.

## Observação da juntada

Na observação do Mov581 da certidão de recurso inominado, foi removido o
prefixo:

```text
Juntada da Certidão de Recurso Inominado.
```

A observação começa diretamente pelo conteúdo da certidão, liberando
caracteres do campo limitado do Projudi.

## Intimação efetiva

Nem toda movimentação com a palavra “intimação” abre prazo. O sistema
agora ignora:

- “Solicitada a Expedição de Intimação”;
- intimação expedida aguardando disponibilização no DJEN;
- “Juntada de Outros Tipos de Documentos” sem comprovante de leitura;
- intimação de outra parte.

Só considera intimação efetiva:

- “Intimação lido(a)”;
- disponibilização efetiva no DJEN;
- juntada de AR;
- intimação realizada;
- mandado devolvido.

Se não houver intimação efetiva antes do recurso, a fila usa a data de
envio como referência e não marca intempestividade baseada em pedido ou
expedição sem recebimento.

## Polo do recorrido

A prévia agora identifica o polo do recorrente também pelo cabeçalho do
Projudi, quando o processo ainda não tem partes no banco local.

Exemplo: se a recorrente é **LUCIDELMA**, cadastrada como promovente, o
sistema sugere o polo **Réus/Rés** para a intimação do recorrido, em vez
de sugerir autores e intimar a própria recorrente.

A correção vale tanto para a prévia recém-gerada quanto para a tela de
reabertura da certidão.

## Migração

```text
processes/0058_certidao_recurso_inominado_layout.py
processes/0059_certidao_recurso_fonte_maior.py
```

## Testes

```text
110 testes OK
```

A certidão antiga precisa ser gerada novamente para receber o layout novo.
