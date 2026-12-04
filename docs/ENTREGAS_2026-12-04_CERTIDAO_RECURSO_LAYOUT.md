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

Também foram ajustados:

- tamanho das fontes;
- espaçamento do título;
- alinhamento do corpo;
- bloco de assinatura e rodapé;
- exibição do recorrente apenas quando houver valor.

## Migração

```text
processes/0058_certidao_recurso_inominado_layout.py
```

## Testes

```text
68 testes OK
```

A certidão antiga precisa ser gerada novamente para receber o layout novo.
