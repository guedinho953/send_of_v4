# Entrega — Ofício de Carta Precatória

Data: 04/12/2026

## Objetivo

Criar um novo tipo de ofício para devolução de Carta Precatória cumprida,
seguindo o fluxo de expedição por tipo já existente.

## Modelo

```text
Ofício — Carta Precatória
```

O modelo contém:

- número do ofício;
- processo;
- cargo/tratamento, nome, e-mail e endereço do destinatário;
- número/tombo da precatória;
- processo de origem (“vosso”);
- evento da certidão de cumprimento;
- assinatura do servidor selecionado;
- bloco de destinatário com endereço.

## Destinatários salvos

Novo cadastro:

```text
projudi.OficioDestinatario
```

Campos:

- nome/órgão (Fórum, Vara, Comarca ou parte, quando aplicável);
- cargo/tratamento;
- e-mail;
- endereço;
- ativo.

Na tela **Expedir ofícios pendentes**, o destinatário pode ser:

- selecionado de um cadastro já salvo;
- digitado manualmente;
- salvo automaticamente para reutilização (checkbox marcado por padrão).

O e-mail e o endereço são passados ao modelo. Se faltarem, o sistema emite
aviso no log da expedição.

Ao informar/selecionar o destinatário, a expedição filtra a lista de
ofícios pelo nome dele. Exemplo: se for informado
`Vara Criminal de Serra Talhada`, somente as linhas desse juízo são
processadas; ofícios de outro fórum/varas são ignorados.

O campo Nome/Órgão também aceita o nome de uma parte (autora, réu,
vítima, exequente, executado, autor do fato etc.), quando o ofício for
dirigido a ela.

## Tipo de ofício

O dashboard agora tem a opção:

```text
Carta Precatória
```

O fluxo é o mesmo dos demais tipos:

1. localiza o ofício pendente no Projudi;
2. seleciona o modelo/tipo;
3. preenche o HTML;
4. abre “Redigir sem AR”;
5. cola o conteúdo;
6. Submete e Registra.

## Campos opcionais

- Nº/tombo da precatória;
- processo de origem (“vosso”);
- evento da certidão.

Se o número/tombo não for informado, usa o número do processo atual.

## Migrações

```text
processes/0055_oficio_carta_precatoria.py
projudi/0031_oficio_destinatario.py
```

## Testes

```text
64 testes OK
```

## Instalação

```bat
python manage.py migrate
python manage.py check
python manage.py test projudi.tests
```
