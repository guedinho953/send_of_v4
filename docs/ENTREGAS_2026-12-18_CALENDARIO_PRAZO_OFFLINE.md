# Entrega — Calendário e contador de prazo offline

Data: 18/12/2026

## Objetivo

Permitir usar o calendário forense e o contador de prazo em outro PC,
inclusive em PC corporativo sem instalação do `send_of_v4`.

## Arquivo autônomo

O comando gera um HTML único, sem dependências externas:

```bash
python manage.py exportar_calendario_prazo_offline --tenant-id 1 \
  --saida calendario_prazo_offline.html
```

O arquivo pode ser aberto direto no navegador, offline, por duplo clique.
Inclui:

- calendário mensal com feriados, suspensões e recesso;
- navegação entre meses;
- legenda e lista de eventos do mês;
- contador de prazo em dias úteis, corridos ou decadenciais;
- regra DJEN (CPC art. 5º, §3º);
- opção de incluir o dia do início;
- exibição do último dia e do decurso;
- configuração de feriados/suspensões direto no HTML, sem alterar o arquivo.

## Configurar 2027 sem alterar o HTML

Na seção **⚙️ Configurar feriados e suspensões** é possível adicionar:

- feriado em data específica (ex.: feriado municipal de 2027);
- feriado fixo (repete todo ano, usando mês/dia);
- suspensão de prazo com data inicial e final.

As configurações ficam salvas no `localStorage` do navegador. Também há
botões para **Baixar configuração** e **Importar configuração** em JSON,
permitindo levar os feriados de 2027 para outro PC sem regenerar o HTML.

Os feriados nacionais fixos e móveis (Carnaval, Sexta-Feira Santa e
Corpus Christi) já são calculados automaticamente para qualquer ano,
inclusive 2027.

## Exportar/importar os dados

Para levar os cadastros para outro `send_of_v4`:

```bash
python manage.py exportar_calendario_prazo --tenant-id 1 \
  --saida calendario_prazo.json
```

No outro PC:

```bash
python manage.py importar_calendario_prazo \
  --arquivo calendario_prazo.json --tenant-id 1
```

Os comandos preservam feriados fixos, móveis, data única e suspensões.
`--substituir` pode ser usado para limpar os registros do tenant antes de
importar.

## Alternativa por SSH

Se o PC corporativo tiver acesso SSH ao computador que roda o sistema:

```bash
ssh -L 8000:127.0.0.1:8000 usuario@servidor
```

Depois abrir:

```text
http://localhost:8000/projudi/calendario/
```

O HTML offline é mais seguro quando a rede corporativa bloqueia SSH ou
quando o PC não pode manter o servidor ligado.

## Testes

```text
118 testes OK
```
