# Entrega — Ofício de Carta Precatória

Data: 04/12/2026

## Objetivo

Criar um novo tipo de ofício para devolução de Carta Precatória cumprida,
seguindo o fluxo de expedição por tipo já existente.

## Modelos

O tipo Carta Precatória possui duas modalidades:

```text
Ofício — Carta Precatória
Ofício — Carta Precatória — Solicitação de Informações
```

A primeira devolve a precatória cumprida. A segunda pede ao Juízo
deprecado informações sobre a movimentação/cumprimento da precatória.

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

Na modalidade **Solicitação de Informações**, também é possível informar:

- parte (nome);
- qualificação da parte (autor do fato, réu, vítima etc.);
- prazo para resposta (padrão 5 dias);
- evento da devolução negativa/certidão.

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
processes/0056_oficio_carta_precatoria_modalidades.py
processes/0057_oficio_carta_precatoria_informacoes.py
projudi/0031_oficio_destinatario.py
```

## Testes

```text
68 testes OK
```

## Instalação

```bat
python manage.py migrate
python manage.py check
python manage.py test projudi.tests
```


## Tipos exibidos no dashboard

Para evitar duplicidade, o campo de marcação dos ofícios exibe apenas:

```text
CIAP - Transação Penal
CIAP - Solicitação de Informações
Carta Precatória - Devolução
Carta Precatória - Consulta/informações
RPV
DEPOL
Ofício comum
20º BPM
```

Os modelos internos (`Ofício CIAP`, `Ofício — Carta Precatória` etc.)
não aparecem duplicados na lista de seleção.
