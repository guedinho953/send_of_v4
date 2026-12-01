# Alterações boas do local para aplicar no win

**Data:** 2026-12-01
**Branch local:** `feature/certidoes-win`
**Base usada para comparação:** `5cd8bbf`
**Último commit documentado:** `4078b24` (ou posterior)

Este documento reúne as alterações que ficaram boas no projeto local e que
vale a pena levar para o win. A ideia é aplicar por fases, sem copiar arquivos
inteiros quando o win tiver modelos/serviços próprios.

## Regra principal

Não copiar cegamente estes pontos do win para o local nem do local para o win:

- `PrazoDjenRecord`;
- `juntar_service`;
- `assinantes_certidao`;
- `arquivo_texto`;
- `peticoes_inominado`;
- fluxo de performance `todas=1` / 28 páginas.

No local usamos:

- `GeneratedDocument`;
- `CertidaoRegistro`;
- `CumprimentoService`;
- `MovimentacaoService`;
- `RAGExample`.

No win, adaptar para os modelos equivalentes já existentes.

## Diff para conferência

```bash
git log --oneline 5cd8bbf..4078b24
git diff --stat 5cd8bbf..4078b24
```

Para ver um arquivo específico:

```bash
git diff 5cd8bbf..4078b24 -- projudi/certidao_peticao_views.py
```

---

## Fase 1 — Contexto comum de certidões

### O que faz

Todo modelo de certidão passa a receber um contexto comum:

- processo;
- vara/comarca;
- exequente/executado;
- autor/réu;
- CPF/CNPJ;
- endereço;
- advogado/OAB;
- valores;
- aliases em caixa alta.

### Arquivos

```text
projudi/certidao_contexto.py
projudi/certidao_credito.py
processes/models.py
```

### Como portar

1. Copiar `projudi/certidao_contexto.py` e `projudi/certidao_credito.py`.
2. Em `RAGExample.get_template_context()`, chamar:

```python
from projudi.certidao_contexto import contexto_certidao

recursos = contexto_certidao(self.process)
for chave, valor in recursos.items():
    ctx.setdefault(chave, valor)
```

3. Adicionar os aliases em caixa alta:

```python
from projudi.certidao_contexto import aliases_maiusculos
aliases_maiusculos(ctx)
```

### Observação para o win

O win pode já ter um contexto parecido. Nesse caso, portar apenas os campos
que faltam, sem substituir o contexto existente.

---

## Fase 2 — Certidão de Crédito

### O que faz

Nova tela para gerar certidão de crédito de execução arquivada, com:

- valores manuais;
- leitura de valores por evento;
- contadoria opcional;
- trânsito opcional;
- assinatura;
- prévia;
- juntada;
- intimação do exequente em 5 dias úteis.

### Arquivos

```text
projudi/certidao_credito_views.py
projudi/certidao_credito.py
templates/projudi/certidao_credito_form.html
templates/projudi/certidao_credito_documento.html
projudi/management/commands/instalar_modelo_certidao_credito.py
projudi/urls.py
projudi/certidao_constants.py
```

### Modelo

```text
#34 — Certidão de Crédito — Execução Arquivada
```

Instalar/atualizar:

```bash
python manage.py instalar_modelo_certidao_credito
```

### Adaptação no win

No local, a geração cria:

```text
GeneratedDocument
CertidaoRegistro
```

No win, trocar por:

```text
PrazoDjenRecord
```

ou pelo modelo equivalente de certidão.

### Intimação do exequente

Regras:

- polo `autores`;
- prazo `5` dias úteis;
- código de prazo `2`;
- observação:

```text
Intime-se o(a) exequente/promovente para ciência da Certidão de Crédito,
conforme certidão em anexo.
```

Arquivos:

```text
projudi/certidao_peticao_views.py
templates/projudi/certidao_peticao_preview.html
```

---

## Fase 3 — Importação seletiva de RAGs/modelos

### O que faz

O importador ganhou:

```bash
--somente-novos
```

Assim não sobrescreve RAGs existentes.

### Arquivo

```text
processes/management/commands/importar_dados_rag.py
```

### Uso local

```bash
python manage.py importar_dados_rag \
  --arquivo caminho/rag_export.json \
  --tenant-id 1 \
  --somente-certidoes \
  --somente-novos
```

### Dados importados

```text
send_of_v4:57 — contrarrazões
send_of_v4:58 — trânsito em julgado
#35 — RECORRENTE ESPECÍFICO - DECURSO DO PRAZO PARA CONTRARRAZÕES
```

---

## Fase 4 — Trânsito em Julgado

### O que faz

- registro manual de renúncia ao prazo recursal;
- consideração da renúncia no cálculo;
- previsão do trânsito com data;
- correção de `prazo_info` com datas não serializáveis;
- certidão de renúncia.

### Arquivos

```text
projudi/models.py
projudi/migrations/0027_transito_renuncia.py
projudi/transito_julgado_service.py
projudi/transito_julgado_views.py
templates/projudi/transito_julgado_preview.html
```

### Modelo novo

```text
TransitoRenuncia
```

### Cuidado

A migração é aditiva. No win, ajustar o número da migração e o
`related_name` se já existir algo parecido.

### Correção importante

`prazo_info` não pode receber `date` diretamente. Usar:

```python
_json_serializavel(alvo)
```

ou converter para string ISO.

---

## Fase 5 — Decurso condicional no Expedir Rápido

### O que faz

Suporta os passos:

```text
condicao_decurso
condicional_decurso
```

Comportamento:

- prazo em curso → registra observação e interrompe a sequência;
- prazo decorrido → segue para o próximo passo.

### Arquivo

```text
expedir_rapido.py
```

### Funções principais

```text
_render_obs_decurso
_executar_condicao_decurso
```

### Observação

Não portar as alterações de performance do pacote. Este passo é isolado.

---

## Fase 6 — Contrarrazões do Recurso Inominado

### Tipos novos

```text
Tempestividade das Contrarrazões
Decurso do Prazo para as Contrarrazões
```

### Comportamento

- prazo em curso → observação 11383;
- prazo decorrido → certidão de decurso;
- contrarrazões com data de protocolo → certidão de tempestividade;
- certidão vinculada à parte recorrente;
- sem o nome do promovido no corpo.

### Arquivos

```text
projudi/peticao_service.py
projudi/certidao_peticao_views.py
projudi/certidao_sugestao.py
projudi/evento_processo_service.py
projudi/certidao_views.py
projudi/rag_certidao_views.py
templates/projudi/certidao_peticoes.html
templates/projudi/certidao_peticao_preview.html
templates/projudi/certidao_prazo...
```

### Extração da parte pelo evento

Funções boas para portar:

```python
extrair_parte_intimada(texto)
extrair_recorrente_movs(movs)
extrair_recorrido_movs(movs, recorrente)
localizar_recorrente_processo(user, processo_url)
```

Regra:

- a parte intimada é a mesma que consta no **evento de intimação**;
- o recorrente vem das movimentações;
- o recorrido não deve aparecer na certidão vinculada ao recorrente;
- na observação de decurso, aparecem recorrido e recorrente.

### Observação 11383

Usar:

```text
código: 11383
ação: certifique-se
descrição: Cumprimento de Ofício
```

Texto:

```text
Aguarde-se o prazo para as contrarrazões (10 dias) do RECORRIDO,
tendo como recorrente RECORRENTE, referente ao recurso/petição nº X,
conforme intimação - evento Y, em DD/MM/AAAA
(ÚLTIMO DIA - DD/MM/AAAA) e DECURSO DO PRAZO em DD/MM/AAAA.
```

Não incluir:

```text
Documento: ...
```

### Execução da observação

A execução individual do 11383 deve usar:

```python
service.executar_requests(record)
```

e não o fluxo Playwright do 581.

Arquivo:

```text
projudi/movimentacao_views.py
```

---

## Fase 7 — Embargos à Execução

### O que faz

Separa automaticamente:

```text
protocolo <= último dia
→ Certidão de Tempestividade dos Embargos à Execução

protocolo > último dia
→ Certidão de Intempestividade dos Embargos à Execução
```

### Modelos

```text
#39 — Certidão de Tempestividade dos Embargos à Execução
#40 — Certidão de Intempestividade dos Embargos à Execução
```

Instalar/atualizar:

```bash
python manage.py instalar_modelos_embargos
```

O comando:

- cria/atualiza os dois modelos;
- não deixa título fixo dentro do template;
- coloca o processo antes do título.

### Tipos novos

```text
tempestividade_embargos_execucao
intempestividade_embargos_execucao
```

### Arquivos

```text
projudi/peticao_service.py
projudi/certidao_peticao_views.py
projudi/certidao_views.py
projudi/cumprimento_service.py
projudi/rag_certidao_views.py
templates/projudi/certidao_peticoes.html
templates/projudi/certidao_rag_form.html
```

### Regras

- evento da impugnação/embargos é obrigatório no fluxo de embargos;
- data do protocolo é opcional;
- data é buscada pelo evento;
- segurança do juízo só é analisada se tempestivo;
- segurança:
  - integral;
  - parcial;
  - nenhuma.

Textos:

```text
NÃO HOUVE A SEGURANÇA DO JUÍZO
```

ou:

```text
HOUVE DEPÓSITO PARCIAL, MAS NÃO HOUVE SEGURANÇA INTEGRAL DO JUÍZO
```

### Cálculo na RAG

O `CumprimentoService` passou a usar:

- `RAGExample.prazo_dias`;
- `RAGExample.evento_intimacao`;
- data do protocolo salva na RAG.

Arquivo:

```text
projudi/cumprimento_service.py
```

### Migrações de campos da RAG

```text
processes/0040_tipos_contrarrazoes.py
processes/0041_ragexample_situacao_recurso.py
processes/0042_ragexample_data_protocolo.py
```

---

## Fase 8 — Nova RAG de certidão

### O que faz

- formulário único para todos os tipos;
- campos guiados pelo modelo;
- similaridade mínima;
- grupos por finalidade;
- herança completa de uma RAG de certidão base;
- placeholders em caixa baixa e alta;
- despacho opcional nas certidões de contrarrazões.

### Grupos da tela

```text
Recurso
Execução
Pagamento / Decurso
Liminar
Adjudicação
Trânsito
```

### Placeholders importantes

```text
{{ processo }} / {{ PROCESSO }}
{{ parte }} / {{ PARTE }}
{{ evento_impugnacao }}
{{ evento_despacho }}
{{ evento_intimacao }}
{{ data_protocolo }}
{{ data_intimacao }}
{{ data_inicio }}
{{ data_inicio_contagem }}
{{ ultimo_dia }}
{{ data_decurso }}
{{ prazo_dias }}
{{ seguranca_juizo }}
{{ seguranca_juizo_texto }}
{{ tempestividade }}
{{ resultado_tempestividade }}
{{ situacao_embargos }}
{{ recorrido }}
{{ recorrente }}
{{ recurso }}
{{ peticao }}
{{ observacao_prazo }}
```

Valores de tempestividade saem em caixa alta:

```text
TEMPESTIVIDADE / INTEMPESTIVIDADE
TEMPESTIVO / INTEMPESTIVO
```

### Herança da RAG base

Ao criar uma RAG de certidão com outra RAG base, copiar:

- tipo;
- modelo;
- eventos;
- intimações;
- prazos;
- segurança;
- situação do recurso;
- ações de fluxo;
- frases de bloqueio;
- sequência de cumprimento.

Arquivo:

```text
projudi/rag_certidao_views.py
```

### Cuidado

Não fazer o formulário esconder campos que o modelo possa usar. A decisão do
conteúdo deve ser do **texto/modelo**, não de checkboxes.

---

## Fase 9 — Atalhos na Fila de Petições

### O que faz

- botão **Nova RAG de certidão** no topo;
- botão **Nova RAG desta petição** em cada card;
- pré-preenchimento de processo, URL, eventos e tipo.

Arquivo:

```text
templates/projudi/certidao_peticoes.html
```

---

## Fase 10 — Testes que vale portar

```text
projudi/tests/test_certidao_credito.py
projudi/tests/test_certidao_contrarrazoes.py
projudi/tests/test_extratores_partes.py
projudi/tests/test_rag_certidao_base.py
projudi/tests/test_transito_previsao.py
projudi/tests/test_transito_renuncia.py
```

No local:

```bash
python manage.py test projudi.tests
```

Resultado atual:

```text
17 testes OK
```

---

## Fase 11 — Apps Script (fora do repositório)

O ajuste da planilha de ofícios não está no Git. Para aplicar no win:

- localizar a última linha com número de ofício;
- usar a linha seguinte se estiver vazia;
- se a linha seguinte estiver preenchida, inserir nova linha;
- só usar `appendTableRow()` quando a última preenchida for a última da tabela.

Não usar `appendTableRow()` diretamente, pois ele coloca no fim da tabela.

---

## O que NÃO portar

Não levar agora:

- `todas=1`;
- pré-carregamento de 28 páginas;
- fila de movimentações com performance agressiva;
- alterações que dependem de `PrazoDjenRecord` sem adaptação;
- cópia de `juntar_service` do win sem mapear `GeneratedDocument`/`CertidaoRegistro`.

---

## Ordem recomendada para aplicar no win

1. Contexto comum de certidões.
2. Certidão de Crédito.
3. Importação seletiva `--somente-novos`.
4. Trânsito: renúncia e previsão.
5. Decurso condicional.
6. Contrarrazões: tipos, eventos, observação 11383.
7. Embargos: tempestividade/intempestividade.
8. Nova RAG: modelo, grupos, placeholders e herança.
9. Atalhos da fila.
10. Testes.

## Checklist antes de subir no win

```text
[ ] Migrações aditivas revisadas
[ ] Nomes de modelos do win mapeados
[ ] Rotas antigas preservadas
[ ] Templates existentes não sobrescritos
[ ] Comandos idempotentes executados
[ ] Teste de certidão de crédito
[ ] Teste de contrarrazões por evento
[ ] Teste de embargos tempestivo
[ ] Teste de embargos intempestivo
[ ] Teste de observação 11383
[ ] Teste de edição em homologação
[ ] Performance não alterada
```

## Commits de referência

```text
8fd0f10 feat: implementa certidao de credito e contexto comum
bc18544 feat: importa somente rags novas do pacote
2122ae9 feat: atalho de certidao de credito no transito
fff1bab feat: intima exequente na certidao de credito
a23a992 feat: passo condicional de decurso no expedir rapido
d816699 feat: previsao de transito e testes do fluxo de credito
fe54f9a feat: registra renuncia e gera certidao de renuncia
037baa5 fix: identifica recorrido nas contrarrazoes do recurso inominado
a188277 fix: melhora texto e tempestividade das contrarrazoes
7d47a20 feat: herda todos os recursos da rag de certidao base
80146cf feat: completa formulario de nova rag de certidao
8f3e09c feat: separa tempestividade e decurso das contrarrazoes
4d21711 fix: observacao de decurso com parte recorrida
4f38904 feat: inclui recorrente na observacao de decurso
a144770 feat: suporta placeholder recurso nas rags de certidao
a5ff760 fix: usa a parte do evento de intimacao no decurso
26d5618 fix: usa movimentacao 11383 na observacao de decurso
6344e11 fix: remove documento da observacao de decurso
b68235a feat: despacho opcional nas certidoes de contrarrazoes
dae98af fix: executa 11383 pelo fluxo de requests sem localizador
2790952 feat: atalho de nova rag de certidao na fila de peticoes
68fa194 feat: separa campos de recurso e embargos na nova rag
8ada1f7 feat: orienta secoes dinamicas na nova rag
48a9c2e feat: aceita evento da impugnacao na nova rag
d9b1aaf feat: adiciona dados de embargos ao contexto da rag
0079625 feat: separa certidoes de embargos por tempestividade
8ced121 feat: calcula prazo da rag pelo evento e prazo informados
aec1520 feat: campos da nova rag guiados pelo modelo
b877403 feat: placeholders de tempestividade em caixa alta
5dc5b32 fix: situacao dos embargos em caixa alta no contexto
7fcc409 feat: aliases de placeholders em caixa alta
5c16a33 feat: completa placeholders de embargos nos contextos
71fad82 feat: opcoes de embargos na fila de peticoes
e05ca96 feat: exige evento e deixa data do protocolo opcional
bb97647 fix: evita titulo duplicado nos modelos de embargos
5f15508 fix: remove referencia ao despacho no texto dos embargos
f0fdb86 fix: usa processo no lugar da referencia ao despacho
2d4c7ba fix: aproxima numero do processo do evento
0eeec4e fix: deixa apenas inicio do prazo na certidao de embargos
1dc0569 fix: remove processo e prazo do corpo da certidao de embargos
4078b24 fix: inclui decurso do prazo apos o inicio
```
