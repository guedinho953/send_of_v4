# Plano — melhorias do pacote “Analisar RAG” (2026-12-02)

**Pacote analisado:** `E:\ENTREGA_ANALISAR_RAG_2026-12-02.zip`
**Origem indicada no pacote:** `D:\send_of_v4_win`
**Data da análise:** 02/12/2026
**Branch local de referência:** `feature/certidoes-win`

## 1. Resumo da verificação

O pacote contém 30 arquivos:

- `docs/FOCO_ANALISAR_RAG.md` (414 linhas) com contrato do endpoint e passo a passo;
- arquivos de referência de `projudi/`, `processes/` e `templates/`;
- `dados/rag_export.json` (18 modelos + 55 RAGs + 1 bem);
- `dados/rag_export_sem_mov.json` (6 RAGs de bloqueio);
- scripts de importação/verificação e criação da RAG CNP 21828;
- três arquivos de testes.

O foco do pacote é o botão **“🔎 Analisar RAG”** da fila de movimentações.
Ele baixa o PDF do despacho, compara com as RAGs, devolve a RAG mais parecida,
o modelo de certidão vinculado, a similaridade e até três alternativas.

O pacote não contém cookies, senha ou sessão do Projudi. A análise é somente
sugestão; nada é executado no Projudi.

## 2. O que já existe no local

Já temos:

- endpoint `projudi:certidao_sugestao_movimentacao`;
- `CertidaoSugestaoMovimentacaoView`;
- motor `certidao_sugestao.sugerir_certidao`;
- alternativas e `template_nome` no retorno;
- cache de sugestão por processo/documento/RAG;
- botão por linha em `movimentacoes_list.html`;
- `import_key` em `RAGExample`;
- `situacao_recurso` e `data_protocolo` na RAG;
- tipos novos de contrarrazões/embargos.

## 3. O que o pacote tem de melhor

### 3.1 Análise sob demanda

No local, ao abrir a fila de movimentações, o JavaScript dispara análise para
**todas** as linhas, em quatro workers. O pacote mudou para:

- mostrar primeiro o que já está em cache;
- analisar somente quando o usuário clicar;
- oferecer o botão **“🔎 Analisar 5 (devagar)”**;
- esperar de 4 a 9 segundos entre análises desse lote.

Isso reduz consultas ao Projudi e evita bloqueio.

### 3.2 Cache em duas camadas

- texto do PDF: 12 horas;
- sugestão RAG: 300 segundos;
- cache por usuário + processo + documento + RAG;
- lista de movimentações: cache curto de 300 segundos;
- fila vazia: cache de 30 segundos.

### 3.3 Contrato único do resultado

O pacote padroniza o retorno com:

```text
tipo_certidao
tipo_label
rag_encontrada
origem_sugestao
rag_id
rag_ato
template_id
template_nome
similaridade
similaridade_pct
alternativas
evento_despacho
evento_peticao
evento_intimacao
prazo_dias
intimacoes
acoes_fluxo
tipo_localizador
localizador
modo_saida
movimentacao_simples
sequencia_cumprimento
url_form
bloqueado
mensagem
```

### 3.4 RAG de bloqueio

Uma RAG ativa, sem `tipo_certidao` e sem `sequencia_cumprimento` passa a ser
tratada como **RAG de bloqueio**:

- botão mostra “🚫 Não executar”;
- formulário de execução fica oculto;
- servidor recusa executar.

Função:

```python
rag_e_bloqueio(rag)
```

### 3.5 Similaridade mínima por RAG

O pacote usa `RAGExample.similaridade_minima` (mínimo global de 40%) e
desempata por:

1. maior similaridade;
2. menor excesso de palavras;
3. ter evento de despacho;
4. ter evento de intimação;
5. ter modelo vinculado;
6. ser do mesmo processo;
7. id estável.

### 3.6 UI mais informativa

Na tabela, o pacote mostra:

```text
Processo | Tipo | Data | Link | Certidão sugerida (RAG) |
Similaridade | Executável | Certidão
```

A coluna de sugestão exibe:

```text
RAG #123 — Modelo de Certidão
```

e o status:

```text
📄 Certidão
✅ Sim
🚫 Não executar
⚠️ Manual
```

### 3.7 RAG CNP 21828

O pacote inclui script para criar uma RAG de movimentação simples de
localizador:

```text
PESQUISA - CONSULTA NACIONAL DE PESSOAS
código 21828
ação 11383 / Cumprimento de Ofício
```

### 3.8 RAGs de bloqueio exportadas

```text
#61  SEM MOVIMENTAÇÃO - VERIFICAR RESULTADO DA PESQUISA CNP
#62  SEM MOV - CNP + SOLICITAÇÃO DE OFÍCIO
#63  SOLICITAR INFORMAÇÕES DE PRECATÓRIA
#65  CERTIDÃO DE HONORÁRIOS
#66  OFÍCIO CIAP - SOLICITANDO INFORMAÇÕES
#2   Mero expediente ← genérica; revisar antes de importar
```

## 4. O que não portar cegamente

Não substituir os arquivos locais inteiros.

Não portar agora:

- `?todas=1` e pré-carregamento de 28 páginas como padrão;
- alteração de `processes/models.py` do pacote (ele está atrás do local e
  removeria `situacao_recurso`, `data_protocolo`, `import_key` etc.);
- remoção dos campos `flag_certidao`, `expede_certidao_prazo`,
  `decurso_prazo`, `exigir_intimacao_penhora` de `rag_movimentacao.py`;
- `peticoes_inominado.py` inteiro;
- `AcaoCertidaoAgendada` / `permite_fluxo_observacao` sem o modelo e as
  migrações correspondentes do win;
- cópia integral de `movimentacoes_list.html` e `certidao_views.py`.

## 5. Fases de implementação

### Fase 0 — Preparação

- [ ] backup do banco e do código;
- [ ] rodar `python manage.py check`;
- [ ] rodar testes atuais;
- [ ] criar branch `feature/analisar-rag-melhorias`.

Arquivos:

```text
nenhum ainda
```

### Fase 1 — Cache e análise sob demanda

**Prioridade:** altíssima
**Risco:** baixo
**Ganho:** reduz consultas e bloqueios no Projudi

Implementar em:

```text
projudi/certidao_sugestao.py
projudi/views.py
templates/projudi/movimentacoes_list.html
```

Tarefas:

- [ ] adicionar `_chave_cache_sugestao(user, processo, documento, rag_id)`;
- [ ] adicionar `sugestao_em_cache(...)`;
- [ ] cachear texto do PDF por 12h;
- [ ] normalizar `downloadarquivo` para `DownloadArquivo`;
- [ ] limitar leitura do PDF ao necessário;
- [ ] injetar `movimentacoes[i].sugestao_cache` na view;
- [ ] remover a análise automática de todas as linhas;
- [ ] clicar na linha/botão para analisar;
- [ ] criar botão **“🔎 Analisar 5 (devagar)”**;
- [ ] intervalo aleatório de 4 a 9 segundos entre as 5 análises.

Critério de aceite:

```text
Abrir a fila não dispara requisições para todas as linhas.
Recarregar a página mostra sugestões em cache.
O botão Analisar 5 não sobrecarrega o Projudi.
```

### Fase 2 — Contrato e alternativas

**Prioridade:** alta
**Risco:** médio

Implementar em:

```text
projudi/certidao_sugestao.py
templates/projudi/movimentacoes_list.html
projudi/certidao_views.py
```

Tarefas:

- [ ] retornar sempre `template_id` e `template_nome`;
- [ ] retornar `similaridade` e `similaridade_pct`;
- [ ] retornar `alternativas` com `template_nome`;
- [ ] ordenar candidatas pelo critério do pacote;
- [ ] aplicar `RAGExample.similaridade_minima` (mínimo 40%);
- [ ] devolver as 3 melhores alternativas mesmo abaixo do corte;
- [ ] preencher formulário com `rag_id`, `template_id`, eventos, prazo,
      localizadores, intimações e segurança;
- [ ] proteger o endpoint com `try/except` e mensagem JSON.

Critério de aceite:

```text
A resposta mostra RAG + modelo + similaridade.
Trocar a alternativa atualiza o formulário.
```

### Fase 3 — RAG de bloqueio

**Prioridade:** alta
**Risco:** médio
**Dependência:** Fase 2

Implementar em:

```text
processes/rag_movimentacao.py
projudi/certidao_sugestao.py
templates/projudi/movimentacoes_list.html
```

Tarefas:

- [ ] adicionar `rag_e_bloqueio(rag)`;
- [ ] não classificar RAG de bloqueio como movimentação simples;
- [ ] retornar `bloqueado=True` e `modo_saida='bloqueio'`;
- [ ] esconder formulário de execução;
- [ ] mostrar “🚫 Não executar”;
- [ ] impedir execução no servidor;
- [ ] importar somente os bloqueios específicos, sem a RAG genérica
      “Mero expediente” sem revisão.

Critério de aceite:

```text
RAG vazia bloqueia a linha.
RAG de certidão continua funcionando.
```

### Fase 4 — UI da fila

**Prioridade:** média
**Risco:** médio

Implementar em:

```text
templates/projudi/movimentacoes_list.html
projudi/views.py
```

Tarefas:

- [ ] mostrar coluna/área “RAG + modelo”;
- [ ] mostrar similaridade;
- [ ] mostrar status “Certidão”, “Sim”, “Manual” ou “Não executar”;
- [ ] mostrar o modelo encontrado;
- [ ] manter o bloco de parâmetros de geração;
- [ ] manter filtros por RAG/certidão;
- [ ] não trocar a tabela local por cards, se a tabela já for usada;
- [ ] não ativar `todas=1` como padrão.

Critério de aceite:

```text
O usuário vê rapidamente se a linha tem RAG, modelo, similaridade e
se pode executar.
```

### Fase 5 — Otimização de consultas

**Prioridade:** média
**Risco:** baixo

Implementar em:

```text
processes/movimentacoes_service.py
projudi/views.py
```

Tarefas:

- [ ] usar `select_related('process')` e `prefetch_related('suggested_templates')`;
- [ ] montar `template_ids` a partir do prefetch;
- [ ] agregar contadores com `Count(..., filter=Q(...))`;
- [ ] cachear a lista de movimentações por 300s;
- [ ] cachear fila vazia por 30s;
- [ ] manter `?refresh=1` para forçar.

Não incluir:

```text
todas=1 como padrão
pré-carregamento de 28 páginas
```

### Fase 6 — Dados e RAG CNP

**Prioridade:** média
**Risco:** médio (dados)

Tarefas:

- [ ] importar `rag_export.json` em `--dry-run`;
- [ ] importar só RAGs/modelos novos;
- [ ] revisar RAGs de bloqueio;
- [ ] importar `rag_export_sem_mov.json` após revisão;
- [ ] portar/rodar script da RAG CNP 21828;
- [ ] rodar `verificar_analisar_rag.py`;
- [ ] conferir localizadores:
  - SISBAJUD 22614;
  - RENAJUD 11916;
  - SNIPER 22644;
  - CNP 21828.

Critério de aceite:

```text
A verificação encontra a RAG esperada para o texto de teste.
```

### Fase 7 — Testes

Adaptar os testes do pacote para os modelos locais:

```text
projudi/tests/test_certidao_sugestao.py
projudi/tests/test_rag_bloqueio.py
projudi/tests/test_movimentacoes_sugestao_view.py
```

Casos:

- [ ] endpoint retorna contrato completo;
- [ ] RAG de bloqueio é reconhecida;
- [ ] RAG vazia não executa;
- [ ] alternativa escolhida preenche modelo/eventos;
- [ ] cache de sugestão evita segunda consulta;
- [ ] análise sob demanda não dispara ao abrir página;
- [ ] mesma similaridade prefere RAG do mesmo processo;
- [ ] `template_nome` aparece no JSON e na tela.

## 6. Ordem sugerida

```text
1. Fase 0 — preparação
2. Fase 1 — cache/análise sob demanda
3. Fase 2 — contrato/alternativas
4. Fase 3 — bloqueio
5. Fase 4 — UI
6. Fase 5 — otimização de consultas
7. Fase 6 — dados/CNP
8. Fase 7 — testes
```

## 7. Riscos e cuidados

- **Não copiar `processes/models.py` do pacote.** Ele está atrás do local.
- **Não copiar `movimentacoes_list.html` inteiro.** O layout local tem campos
  e fluxos próprios.
- **Não remover os flags de prazo do `rag_movimentacao.py`.** Eles são
  necessários para o comportamento local.
- **RAG de bloqueio genérica pode bloquear casos legítimos.** Revisar
  “Mero expediente” antes de importar.
- **Análise automática de todas as linhas é perigosa** para o Projudi.
- **Cache de sugestão deve incluir o usuário** para não vazar resultado entre
  usuários.
- **PDF cacheado não pode ser reaproveitado após troca de sessão** se o
  conteúdo for restrito; validar antes de produção.

## 8. Comparação de arquivos

| Arquivo do pacote | Situação local | Ação |
|---|---|---|
| `projudi/certidao_sugestao.py` | local tem base, mas sem cache/bloqueio/contrato final | adaptar |
| `projudi/certidao_views.py` | endpoint já existe | ajustar só endpoint |
| `projudi/views.py` | sem cache de fila/sugestão | adaptar |
| `projudi/movimentacao_views.py` | sem fluxo de observação novo | não portar agora |
| `projudi/peticoes_inominado.py` | local usa `peticao_service`/`certidao_sugestao` | não portar |
| `processes/movimentacoes_service.py` | match já existe | só prefetch |
| `processes/rag_movimentacao.py` | local tem flags de prazo | só adicionar `rag_e_bloqueio` |
| `processes/models.py` | local está à frente | não substituir |
| `templates/.../movimentacoes_list.html` | local tem cards/JS próprios | adaptar blocos |
| `dados/rag_export.json` | local tem base parcial | importar só novos |
| `dados/rag_export_sem_mov.json` | local não tem bloqueios | importar seletivamente |
| `scripts/...` | não existem localmente | portar após ajuste |

## 9. Comandos de validação

```bash
python manage.py check
python manage.py test projudi.tests
python scripts/verificar_analisar_rag.py
```

No pacote:

```bash
python scripts/importar_analisar_rag.py \
  --arquivo dados/rag_export.json --tenant-id 1 --dry-run
```

## 10. Decisão recomendada

Implementar primeiro **Fase 1 + Fase 2 + Fase 3**, porque:

- resolvem o problema de sobrecarga do Projudi;
- melhoram a informação exibida;
- permitem bloquear casos perigosos;
- têm baixo risco em relação ao restante do sistema.

As fases 4, 5 e 6 podem vir depois, com mais calma.

## 11. Status da implementação local (2026-12-02)

Implementado no branch `feature/certidoes-win`:

- [x] Fase 1 — cache de PDF, cache de sugestão por usuário e análise sob demanda;
- [x] botão **Analisar 5 (devagar)**;
- [x] Fase 2 — contrato com `template_nome`, similaridade e alternativas;
- [x] similaridade mínima por RAG, com piso de 40%;
- [x] Fase 3 — `rag_e_bloqueio` e status “🚫 Não executar”;
- [x] exceção para atos que pedem certidão (`CERTIFIQUE-SE`, `CERTIDÃO DE`);
- [x] Fase 4 — tabela-resumo opcional, ordenação por RAG semelhante e cartões clicáveis;
- [x] navegação entre as páginas do Projudi (`pagina=1`, `pagina=2`, `pagina=3`...);
- [x] filtro **🚫 Só bloqueios** e destaque visual de bloqueio;
- [x] Fase 5 — prefetch do match e cache da lista de movimentações
      (300 s; 30 s para lista vazia; `?refresh=1` força atualização);
- [x] Fase 6 — importação segura dos bloqueios e criação da RAG CNP 21828;
- [x] Fase 7 — testes de cache, bloqueio, importação, tabela e fila.

## 12. Importações e scripts executados

Importação dos bloqueios do pacote, **sem a RAG genérica “Mero expediente”**:

```bash
python manage.py importar_dados_rag \
  --arquivo dados/rag_export_sem_mov.json \
  --somente-bloqueios --somente-novos \
  --excluir-import-key send_of_v4:2
```

Resultado local: 5 RAGs de bloqueio importadas.

RAG CNP 21828 criada/atualizada localmente:

```text
RAG #2646 — localizador 21828 — ação 11383
import_key: send_of_v4:cnp_21828
```

Scripts locais adicionados:

```text
scripts/criar_rag_cnp_21828.py
scripts/verificar_analisar_rag.py
```

Verificação sem abrir o Projudi:

```bash
python scripts/verificar_analisar_rag.py
python scripts/verificar_analisar_rag.py \
  --texto "Pesquise-se no Cadastro Nacional de Pessoas"
```

## 13. Auditoria e pendências

A auditoria das RAGs de bloqueio está em:

```text
docs/AUDITORIA_RAGS_BLOQUEIO_2026-12-02.md
```

Bloqueios confirmados: 11 RAGs.

Falsos positivos retirados da regra:

- RAG #2450 — CERTIFIQUE-SE TEMPESTIVIDADE E SEGURANÇA DO JUÍZO
  (configurar como `impugnacao_embargos_execucao`);
- RAG #2644 — CERTIDÃO DE HONORÁRIOS
  (não há tipo/modelo local específico ainda).

Pendências de dados:

- [ ] configurar `tipo_certidao` da RAG #2450;
- [ ] definir modelo/tipo para a RAG #2644;
- [ ] revisar a RAG genérica #2624 — “Mero expediente”.

Testes locais:

```text
35 testes OK
```

## 14. RAG de intimação com evento do despacho

Processo:

```text
0002377-30.2026.8.05.0191
```

RAG atualizada:

```text
RAG #2647
tipo: intimacao_eletronica
codigo_mov: 581
polo: autores
prazo_intimacao: 2 (5 dias)
motivo_intimacao: 3
fluxo: analisar (com fluxo_fallback)
```

Observação gravada:

```text
Intime-se a parte autora, através de sua defesa, para ciência e
manifestação acerca o alegado pela promovida {{evento}}, no prazo de 05 dias
```

O `{{evento}}` é preenchido com o primeiro evento citado no texto do
despacho. No caso deste processo:

```text
evento 46
```

A execução pela fila agora usa o texto completo de
`RAGExample.despacho_observacao` quando o campo enviado pelo formulário
contém apenas tipo + data. Assim o placeholder não fica vazio.

Testes locais:

```text
35 testes OK
```

## 15. Intimação individual

As RAGs antigas/desativadas já traziam o campo:

```json
"intimacao_individual": true
```

Mas o executor local não lia esse campo; ele apenas intimava o polo
inteiro. Agora a seleção individual está implementada no painel do
Projudi:

```text
input[name="partesAutora"]  → autores
input[name="partesRe"]      → réus
```

Campos aceitos no passo:

```json
{
  "intimacao_individual": true,
  "parte_nome": "BANCO BRADESCO"
}
```

Regras:

- com `parte_nome`, marca somente a parte cujo nome contém o texto;
- sem `parte_nome`, tenta localizar o nome da parte no texto do despacho;
  se o despacho citar uma parte, marca somente ela;
- se o despacho não citar nenhuma parte, marca cada parte do polo
  individualmente;
- se o `parte_nome` explícito não for encontrado, a execução é cancelada
  para não intimar a parte errada;
- `--sem-individual` no comando configura o polo inteiro.

Exemplo automático: o despacho diz “intime-se o executado BANCO
BRADESCO...”. Com `intimacao_individual: true` e sem `parte_nome`, o
sistema encontra “BANCO BRADESCO” no painel e marca somente esse réu.

Exemplo para uma parte ré específica:

```bash
python manage.py configurar_rag_intimacao_simples \
  --rag-id 2648 --polo res \
  --parte-nome "BANCO BRADESCO" \
  --prazo 4 --motivo 3 --descricao "Intimação" \
  --fluxo analisar --fluxo-fallback \
  --observacao "..."
```

A RAG #2648 está configurada para o polo réu inteiro; o comando acima
pode ser usado quando for necessário intimar apenas um réu.

Testes locais:

```text
35 testes OK
```

## 16. Nova RAG simples a partir de outra

Nova tela:

```text
/projudi/certidoes/rags/simples/nova/
```

Ela permite escolher uma RAG de movimentação simples já existente e criar
outra, copiando:

- sequência de execução;
- localizadores;
- prazos;
- conclusão;
- similaridade mínima;
- frases de bloqueio;
- modo de saída;
- modelos sugeridos;
- demais parâmetros da RAG base.

Na tela podem ser informados o novo processo, o evento, o ato e o texto do
novo despacho. A RAG original não é alterada.

Links adicionados:

- página **RAGs de Certidão**;
- topo da página **Movimentações Projudi**.

Testes locais:

```text
35 testes OK
```

## 17. Origem da RAG no banco

Foi adicionado o campo autorreferente:

```text
RAGExample.rag_base
coluna: processes_ragexample.rag_base_id
```

Ele guarda a RAG de origem quando uma RAG é criada por cópia.

No admin:

```text
Admin → Exemplos RAG → abrir a RAG → Processo → RAG base
```

A lista do admin também mostra a coluna **RAG base**.

A migração é:

```text
processes/migrations/0043_ragexample_rag_base.py
```

Depois de atualizar o código é necessário rodar:

```bash
python manage.py migrate
```

e reiniciar o servidor Django.

## 18. RAG de remessa à contadoria

Criada localmente:

```text
RAG #2650
Processo: 0000414-84.2026.8.05.0191
Tipo: contadoria
Código: 11383
Descrição: Remessa à Contadoria
```

Observação:

```text
Ante a divergência de valores apontada {{evento_divergencia_citacao}}, remetam-se os autos à contadoria, para
conferência das contas, tendo prazo de {{prazo}} dias para resposta.
Apresentada a memória discriminada do cálculo, conceda-se vista às partes
para manifestação no prazo comum de {{prazo_comum}} dias.
```

Placeholders:

- `{{prazo}}` → primeiro prazo citado no despacho; sem prazo, usa 5;
- `{{prazo_comum}}` → prazo comum citado no despacho; sem ele, usa o primeiro prazo;
- `{{evento_divergencia_ou_retro}}` → evento ligado à divergência de
  valores; sem número, usa `retro`;
- `{{evento_condicional}}` → “Evento do despacho: N.”; continua
  disponível para outros tipos de despacho, mas não é usado nesta RAG.

O executor aceita passos do tipo `contadoria`, usando 11383 como código
padrão (fluxo confirmado no win). Os códigos 11343 ou 493 continuam disponíveis quando a RAG informar
explicitamente `codigo_mov`.

A sequência também aceita:

```json
"enviar_contador": true
```

Nesse caso, antes de concluir, o executor:

1. clica em `#imgBotao_panelEnvioOrgaoExterno`;
2. marca o checkbox `#contador` — **Autos ao Contador**.

O registro da movimentação ganhou o campo `enviar_contador`, com migração:

```text
projudi/migrations/0030_movimentacaorecord_enviar_contador.py
```

Também já existe o fluxo equivalente na juntada de certidão
(`juntar_contadoria`), que usa `executar_requests(..., enviar_contador=True)`.

Testes locais:

```text
37 testes OK
```

### Evento da divergência de valores

O extrator procura o evento ligado a termos como “divergência de valores”,
“inconsistência”, “diferença” e “valores”. Não usa o primeiro evento do
despacho nem grava um número fixo.

Exemplo:

```text
evento 46 ... divergência de valores apontada no evento 237
```

Resultado:

```text
Ante a divergência de valores apontada no evento 237, remetam-se os autos
à contadoria, ... no prazo comum de 05 dias.
```

Se o número mudar para 250, a observação acompanha. Se não houver número,
usa `evento retro`.

### Prazo comum

A RAG #2650 usa dois prazos separados:

```text
{{prazo}}       → prazo da contadoria (primeiro citado)
{{prazo_comum}} → prazo comum das partes
```

Exemplo de despacho:

```text
... contadoria, tendo prazo de 10 dias para resposta.
... vista às partes no prazo comum de 05 dias.
```

Resultado:

```text
... contadoria, tendo prazo de 10 dias para resposta.
... manifestação no prazo comum de 5 dias.
```

## 19. Evento da divergência no documento atual

A execução da RAG pela fila agora usa o documento da movimentação atual
para preencher os placeholders, em vez de reaproveitar o texto antigo
gravado em `RAGExample.despacho_observacao`.

O formulário de execução envia `link_documento`; o backend baixa o
documento, extrai o texto e usa esse conteúdo para:

- `{{evento_divergencia_ou_retro}}`;
- `{{prazo}}`;
- `{{prazo_comum}}`.

Se o documento não puder ser lido, usa a observação da RAG como fallback.

Exemplo do processo `0000414-84.2026.8.05.0191`:

```text
evento da divergência: 286723
prazo da contadoria: 10 dias
prazo comum: 5 dias
```

Isso evita repetir o evento 103 de um despacho anterior.

Testes locais:

```text
39 testes OK
```

### Vários eventos na divergência

O extrator aceita grupos de eventos:

```text
nos eventos 111/112 e 130
nos eventos 111, 112 e 130
no evento nº 103
```

O placeholder `{{evento_divergencia_citacao}}` monta a citação conforme a
quantidade:

```text
no evento 103
nos eventos 111/112 e 130
```

Assim a observação acompanha o texto do despacho sem número fixo.

Testes locais:

```text
39 testes OK
```

## 20. RAG #2651 — contadoria com vários eventos

Processo:

```text
0001186-47.2026.8.05.0191
```

RAG corrigida:

```text
RAG #2651
tipo: contadoria
codigo_mov: 11383
enviar_contador: true
```

A sequência usa:

```text
Ante a divergência de valores apontada {{evento_divergencia_citacao}},
... prazo de {{prazo}} dias ... prazo comum de {{prazo_comum}} dias.
```

Com o despacho atual:

```text
divergência apontada nos eventos 111/112 e 130
prazo de 30 dias
prazo comum de 05 dias
```

a observação monta:

```text
Ante a divergência de valores apontada nos eventos 111/112 e 130,
... prazo de 30 dias ... prazo comum de 5 dias.
```

O evento 83 citado no início do despacho permanece fixo porque faz parte
do histórico da decisão; apenas a divergência e os prazos são dinâmicos.

Testes locais:

```text
39 testes OK
```

## 21. Localizador já existente ainda registra observação

Antes, quando a RAG de localizador detectava que o localizador desejado já
estava no processo, ela encerrava a execução como cumprida e não registrava
a movimentação. Por isso a observação da RAG #2542 não aparecia.

Agora o fluxo:

- não reaplica o localizador já existente;
- continua a movimentação;
- registra a observação no Projudi.

Isso vale tanto para `executar()` quanto para `executar_requests()`.

Testes locais:

```text
39 testes OK
```

## 22. Calendário interativo e calculadora de prazo

Na fila de movimentações:

- o ícone/data **📅** abre um modal;
- o botão **📅 Calculadora / Calendário** também abre;
- a data clicada é usada como início do cálculo.

Recursos do modal:

### Calendário

- navegação por mês;
- marcação visual de feriados/sem expediente e suspensões;
- seleção de um dia;
- cadastro de feriado/sem expediente;
- cadastro de suspensão por intervalo (`data` até `data_fim`);
- atualização imediata do calendário.

### Calculadora

- data de início;
- prazo em dias;
- dias úteis, dias corridos ou decadencial;
- regra do DJEN (art. 5º, §3º do CPC);
- mostra último dia, decurso e relatório da contagem.

Endpoints:

```text
/projudi/calendario/dados/
/projudi/calendario/calcular/
/projudi/calendario/marcar/
```

Os feriados/suspensões cadastrados passam a ser usados pela
`PrazoService`, inclusive na calculadora.

Testes locais:

```text
43 testes OK
```

## 23. Certidão de decurso do prazo da penhora

Foi criado um modelo específico:

```text
Certidão de Decurso de Prazo — Penhora
```

Migração:

```text
processes/migrations/0044_certidao_decurso_penhora.py
```

O modelo mostra:

```text
PROMOVENTE/EXEQUENTE
PROMOVIDO/EXECUTADO
PENHORA — evento
INTIMAÇÃO
PUBLICAÇÃO
INÍCIO DO PRAZO
PRAZO
ÚLTIMO DIA
DECURSO
```

O texto do corpo segue o padrão:

```text
Certifico para os devidos fins o DECURSO DO PRAZO (15 dias) para
Impugnação/Embargos à penhora realizada no evento 103, cuja intimação
ocorreu em 01/06/2026, com termo final em 01/07/2026 e decurso em
02/07/2026.
```

### Se o prazo ainda não decorreu

Não gera certidão. Em vez disso, cria uma observação na fila:

```text
Aguarde-se o decurso do prazo para impugnação da penhora realizada
(evento 103). Prazo de 15 dias úteis, intimação em ..., termo final em
... e decurso em ....
```

A certidão de decurso só é emitida depois da data de decurso.

Testes locais:

```text
44 testes OK
```

## 24. Modelos de tempestividade/intempestividade dos embargos

Os modelos locais:

- `Certidão de Tempestividade dos Embargos à Execução`;
- `Certidão de Intempestividade dos Embargos à Execução`;

receberam o layout mais completo do win, com:

- processo;
- parte;
- evento da impugnação/embargos;
- evento da intimação;
- data do protocolo;
- publicação;
- início do prazo;
- termo final;
- decurso.

Migração:

```text
processes/migrations/0045_certidoes_embargos_layout_win.py
```

O contexto agora inclui `data_publicacao` para esses modelos.

Testes locais:

```text
45 testes OK
```

## 25. Remover marcação do calendário

Ao clicar em um dia do calendário, o modal mostra as marcações daquele
dia e um botão **✕ Remover**.

A remoção desativa o feriado/suspensão (`is_active=False`), sem apagar o
histórico do cadastro.

Endpoint:

```text
/projudi/calendario/remover/
```

Depois de remover, o calendário e a calculadora já usam o cadastro
corrigido.

Testes locais:

```text
46 testes OK
```

## 26. Certidão de decurso da adjudicação

O tipo `decurso_manifestacao_adjudicacao` deixou de usar a moldura
genérica `CERTIDÃO DE PRAZO`.

Modelo atualizado:

```text
Certidão de Decurso do Prazo sobre Pedido de Adjudicação
```

Migração:

```text
processes/migrations/0046_certidao_adjudicacao_layout.py
```

Agora mostra:

- processo;
- promovente/exequente;
- promovido/executado;
- evento da adjudicação;
- intimação;
- publicação;
- início do prazo;
- prazo;
- último dia;
- decurso.

O corpo segue o padrão:

```text
Certifico para os devidos fins o DECURSO DO PRAZO (5 dias) para
manifestação sobre o pedido de adjudicação (evento 80), cuja intimação
ocorreu em 14/11/2025, com termo final em 24/11/2025 e decurso em
25/11/2025.
```

Se o prazo ainda não tiver decorrido, não gera certidão: cria a
observação de aguardamento na fila.

Testes locais:

```text
47 testes OK
```

## 27. RAG de intimação sobre petição

Processo:

```text
0003769-05.2026.8.05.0191
```

RAG criada:

```text
RAG #2655
tipo: intimacao_eletronica
codigo_mov: 581
polo: autores
prazo: 2 (5 dias)
motivo: 3
fluxo: analisar (com fallback)
```

Observação:

```text
Intime-se a parte autora, através de sua defesa, para se manifestar sobre
a petição do evento {{evento_peticao_ou_retro}}, no prazo de 05 dias.
```

O placeholder `{{evento_peticao_citacao}}` procura o evento ligado a
“petição” ou “protocolo” no documento atual e monta “no evento 29” ou
“nos eventos 110 e 134”, “110/345”, “120 a 149” ou “230 - 150”.
Se não houver, usa `no evento retro`. Não usa o primeiro evento do
despacho.

Testes locais:

```text
49 testes OK
```

## 28. Calendário e trânsito na fila de petições

A fila de petições agora tem os mesmos atalhos da fila de movimentações:

- 📅 data clicável — abre o calendário/calculadora;
- 🔗 Processo;
- 📎 Documento;
- ⚖️ Trânsito em Julgado;
- botão **📅 Calculadora / Calendário** no topo.

O modal foi extraído para:

```text
templates/projudi/_calendario_modal.html
```

Ele usa os mesmos endpoints:

```text
/projudi/calendario/dados/
/projudi/calendario/calcular/
/projudi/calendario/marcar/
/projudi/calendario/remover/
```

Assim, marcar/remover feriado ou suspensão na fila de petições também
afeta a calculadora de prazo.

Testes locais:

```text
49 testes OK
```

## 29. Correção do trânsito: sentença x intimação

No processo `0003202-71.2026.8.05.0191`, o serviço estava tratando o
evento 67 como se fosse a sentença, porque o texto da intimação cita
“Referente ao evento Julgada procedente a ação”.

Agora:

- sentença considerada: **evento 46** — “Julgada procedente a ação”;
- KELRY: **evento 67** — juntada que referencia a sentença;
- FACEBOOK: **evento 49** — disponibilização no DJEN que referencia a
  sentença.

Também foram isoladas as linhas aninhadas da tabela do Projudi, para uma
linha não herdar os nomes/eventos das linhas filhas.

A preferência é:

1. intimação/publicação que referencia expressamente a sentença;
2. DJEN quando houver;
3. menor data válida.

Testes locais:

```text
49 testes OK
```

## 30. Conclusão em destaque nas certidões

As certidões agora deixam a conclusão principal em destaque, antes das
informações complementares:

- tempestividade: **TEMPESTIVO** ou **INTEMPESTIVO**;
- decurso: **HOUVE O DECURSO DO PRAZO**;
- trânsito: a conclusão fica no próprio texto da certidão, não em um
  bloco separado.

O restante fica como fundamentação: partes, eventos, intimação, prazo,
termo final e decurso.

Template compartilhado:

```text
templates/projudi/_conclusao_certidao.html
```

Migrações:

```text
processes/0047_certidao_transito_julgado.py
processes/0048_conclusao_certidoes.py
```

A certidão de trânsito também deixou de usar o modelo genérico de
adjudicação; agora usa:

```text
Certidão de Trânsito em Julgado
```

Testes locais:

```text
50 testes OK
```

## 31. Trânsito por escopo de parte

A certidão de trânsito não usa mais bloco de conclusão separado. O
próprio texto informa o objeto:

```text
TRÂNSITO EM JULGADO do Processo n° ...,
À PARTE(S) RÉ(S): FACEBOOK SERVICOS ONLINE DO BRASIL LTDA,
tendo em vista o decurso do prazo de 10 (dez) dias úteis...
```

Para a parte autora:

```text
TRÂNSITO EM JULGADO do Processo n° ...,
À PARTE(S) AUTORA(S): NOME DA PARTE...
```

Para todas as partes:

```text
TRÂNSITO EM JULGADO do Processo n° ...,
A TODAS AS PARTES: NOME 1 / NOME 2...
```

Quando ainda não ocorreu:

```text
NÃO HOUVE O TRÂNSITO EM JULGADO do Processo n° ...,
À PARTE(S) RÉ(S): NOME DA PARTE...
```

Migração:

```text
processes/0049_transito_sem_conclusao.py
```

Testes locais:

```text
50 testes OK
```

## 32. Escolha das partes na certidão de trânsito

A certidão de trânsito agora lista apenas as partes que contam para o
trânsito:

- promovente;
- promovido;
- exequente;
- executado;
- autor do fato;
- vítima.

**Testemunhas e terceiros não entram** no cálculo nem na seleção.

Na prévia, cada parte elegível aparece com checkbox marcado por padrão.
É possível:

- desmarcar uma parte;
- escolher apenas determinadas partes;
- usar “marcar/desmarcar todos”.

A certidão gerada usa somente as partes marcadas. Quando a seleção não é
o polo inteiro, o texto usa:

```text
EM RELAÇÃO À PARTE(S) SELECIONADA(S)
```

A tabela complementar mostra somente as partes selecionadas.

Testes locais:

```text
51 testes OK
```

## 33. Partes no cabeçalho da certidão de trânsito

A certidão de trânsito agora coloca as partes logo abaixo do processo,
separadas por papel:

```text
PROCESSO N.º - 0003202-71.2026.8.05.0191
PROMOVENTE(S)/EXEQUENTE(S) - KELRY...
PROMOVIDO(S)/EXECUTADO(S) - FACEBOOK...
```

Se houver vítima/autor do fato:

```text
OUTRA(S) PARTE(S) - ...
```

O meio do texto deixa de repetir os nomes e passa a dizer:

```text
TRÂNSITO EM JULGADO do Processo n° ..., EM RELAÇÃO ÀS PARTES
INDICADAS NESTA CERTIDÃO, tendo em vista o decurso do prazo...
```

No final, a tabela é precedida de:

```text
Partes consideradas para o trânsito em julgado:
```

A seleção por checkbox continua valendo; somente as partes marcadas
aparecem no cabeçalho e na tabela.

Migração:

```text
processes/0050_transito_partes_cabecalho.py
```

Testes locais:

```text
51 testes OK
```

## 34. Destaque de que o trânsito é apenas das partes indicadas

Na certidão de trânsito, o trecho agora sai em negrito:

```text
<strong>APENAS EM RELAÇÃO ÀS PARTES INDICADAS NESTA CERTIDÃO</strong>
```

Isso deixa claro que a certidão não abrange automaticamente todas as
partes do processo.

Migração:

```text
processes/0051_transito_apenas_partes.py
```

Testes locais:

```text
51 testes OK
```

## 35. Intimação para ciência da certidão

Na prévia de certidões genéricas — inclusive trânsito em julgado — agora
existe a opção de **juntar a certidão e já intimar eletronicamente** a
parte para ciência.

A prévia permite escolher:

- polo: autoras/autores ou rés/réus;
- prazo: 5, 10 ou 15 dias úteis;
- observação da intimação.

Observação padrão:

```text
Intime-se a parte para ciência da certidão, conforme certidão em anexo.
```

A intimação usa o fluxo eletrônico (`executar_com_intimacao`). Se a
certidão já estiver juntada, aparece apenas a opção de intimar.

Testes locais:

```text
51 testes OK
```

## 36. Assinatura da certidão de trânsito

A certidão de trânsito e a certidão de renúncia passam a exibir o nome do
subscritor em caixa normal, com a titulação logo abaixo:

```text
Ivan Guedes da Silva
Secretário em Substituição
Documento Assinado Eletronicamente
```

O cargo vem do assinante padrão (`ASSINANTES['ivan']`), em vez do texto
genérico “Servidor(a) de Secretaria”.

Testes locais:

```text
51 testes OK
```

## 37. Observação da juntada e aviso da intimação de ciência

Na juntada de certidões genéricas, quando a prévia não traz uma observação,
o Mov581 passa a usar o texto principal da própria certidão (até 500
caracteres), em vez do genérico:

```text
Cumprimento de certifique-se
```

O texto é extraído do HTML já gerado e prioriza o trecho iniciado por
“Certifico…”, sem incluir a assinatura.

Também foi corrigido o aviso exibido após juntar e intimar para ciência:
em certidões genéricas, como a de trânsito, o sistema não fala mais em
“INTEMPESTIVIDADE do recurso”. Agora mostra:

```text
Certidão juntada e parte intimada eletronicamente para ciência da certidão em 5 dias úteis.
```

Testes locais:

```text
52 testes OK
```

## 38. Embargos de declaração como decisão considerada

Na análise de trânsito, a decisão dos embargos de declaração passa a
substituir a sentença original como marco do prazo recursal.

Exemplo:

```text
evento 59 — Julgada procedente a ação
evento 67 — Embargos de Declaração Não Acolhidos
```

A tela mostra o evento 67 como **Sentença/decisão considerada**, e a
intimação é procurada a partir dele. Se não houver embargos, continua
valendo a sentença/acórdão normal.

Testes locais:

```text
54 testes OK
```

## 39. Embargante na certidão de embargos à execução

Na certidão de tempestividade/intempestividade dos embargos à execução, a
parte passa a ser obtida do evento da intimação informado (ex.: evento
292), quando o campo não for preenchido manualmente.

O cabeçalho passa a usar:

```text
EMBARGANTE - NOME DA PARTE
```

Em vez do genérico:

```text
PARTE - parte
```

Migração:

```text
processes/0052_embargos_parte_embargante.py
```

Testes locais:

```text
55 testes OK
```
