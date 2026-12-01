# Plano de implementação — pacote `send_of_v4_implementacao_2026-12-01.zip`

> Origem: `E:\send_of_v4_implementacao_2026-12-01.zip`
> Data da avaliação: 2026-12-01
> Objetivo: trazer melhorias para o projeto local sem aplicar o pacote de forma
> cega. O pacote foi gerado a partir do win e pressupõe módulos que o local
> ainda não possui.

## Veredito

**É viável, mas não como cópia direta do pacote.**

O pacote contém:

- os backports que fizemos do local para o win;
- melhorias novas feitas no win;
- arquivos que dependem de módulos do win inexistentes no local;
- migrations com numeração diferente;
- `PrazoDjenRecord`, que o local substitui por `CertidaoRegistro`/`GeneratedDocument`.

Copiar `codigo\arquivos\` sobre a raiz local quebraria imports e misturaria
modelos. O caminho correto é portar por fases, adaptando para os modelos locais.

## O que já temos e não deve ser sobrescrito

Esses itens já estão no local e foram incorporados ao pacote do win:

- normalização de RAG e correção do admin;
- preservação de parágrafos do parecer DEPOL;
- carta de adjudicação, bens e mandado de entrega;
- seleção de servidor/assinatura;
- preservação do brasão no FCKeditor;
- RAG base de certidão;
- campos condicionais de embargos/decurso;
- ofícios com múltiplos tipos;
- observação/intimação 11383/581;
- importação de RAGs/modelos/bens.

Não copiar esses arquivos inteiros do pacote para o local. Usar apenas como
referência para pequenos ajustes.

## Dependências que faltam no local

O pacote referencia módulos/arquivos que não existem aqui:

```text
projudi/arquivo_texto.py
projudi/assinantes_certidao.py
projudi/peticoes_inominado.py
projudi/intimacao_service.py
projudi/acoes_agendadas.py
projudi/decurso_views.py
projudi/impugnacao_embargos_views.py
projudi/playwright_firefox.py
projudi/management/commands/prazo_djen.py
```

Além disso:

- `projudi.models.PrazoDjenRecord` não existe localmente;
- o local usa `CertidaoRegistro`, `GeneratedDocument` e `CumprimentoRecord`;
- migrations locais estão em `processes/0039` e `projudi/0026`, não em
  `0045/0029` como no win.

## Fases recomendadas

### Fase 0 — Isolamento e backup

1. Fazer backup do banco local.
2. Criar branch:

```bash
git checkout -b feature/pacote-2026-12-01
```

3. Extrair o pacote fora do projeto:

```text
/tmp/opencode/implementacao_20261201
```

4. Não copiar arquivos ainda.

**Aceite:** pacote extraído, branch criada, banco com backup.

### Fase 1 — Contexto comum de certidões e performance da fila

**Valor:** alto e baixo risco.

Portar/adaptar:

- `projudi/certidao_contexto.py`;
- `projudi/certidao_credito.py` (parte pura, sem banco);
- inclusão em `RAGExample.get_template_context()`:

```python
try:
    from projudi.certidao_contexto import contexto_certidao
    recursos = contexto_certidao(self.process)
    for chave, valor in recursos.items():
        ctx.setdefault(chave, valor)
except Exception:
    pass
```

Na fila de movimentações, avaliar o pacote:

- cache de 180 segundos;
- suporte a `?todas=1`, `?pagina=...`, `?refresh=1`;
- `sugestao_em_cache`;
- contadores de página.

Isso melhora a navegação sem alterar a regra de negócio.

**Aceite:** página de movimentações mais rápida, sem consultar o Projudi em
toda atualização.

### Fase 2 — Certidão de Crédito — prioridade máxima de funcionalidade

Portar:

```text
projudi/certidao_credito.py
projudi/certidao_credito_service.py
projudi/certidao_credito_views.py
templates/projudi/certidao_credito_form.html
dados/modelo_17_certidao_credito.html
```

Adaptações obrigatórias:

- trocar `PrazoDjenRecord` por `CertidaoRegistro` + `GeneratedDocument`;
- trocar `arquivo_texto` por escrita local simples ou helper compatível;
- trocar `assinantes_certidao` por `projudi/assinantes.py`;
- trocar `certidao_juntar_intimar` pela tela local de prévia/juntada;
- criar o modelo `Certidão de Crédito — Execução Arquivada` no banco;
- adicionar rota `/projudi/certidoes/credito/nova/`;
- adicionar botão no dashboard de certidões.

Funcionalidades:

- valor manual;
- valor extraído de evento;
- contadoria do juízo;
- trânsito em julgado opcional;
- prévia antes de juntar/intimar.

**Aceite:** gerar certidão de crédito, visualizar prévia, salvar registro e
abrir a tela de juntada sem erro.

### Fase 3 — Fluxo unificado de Juntar/Intimar

Portar seletivamente:

```text
projudi/juntar_service.py
projudi/juntar_views.py
templates/projudi/certidao_juntar_intimar.html
```

Adaptar:

- `PrazoDjenRecord` para `CertidaoRegistro`;
- `acoes_agendadas` para o mecanismo local ou criar o módulo;
- rotas de `certidao_juntar_intimar` que já existem localmente com outro nome.

Não substituir a tela local atual de imediato. Primeiro comparar ações:

- juntar;
- intimar;
- juntar + intimar;
- localizador;
- contadoria;
- conclusão.

**Aceite:** mesma certidão consegue ser juntada e/ou intimada com as ações
equivalentes, mantendo o histórico local.

### Fase 4 — Trânsito em Julgado avançado

O pacote tem fluxos que o local ainda não tem:

- certidão de renúncia;
- previsão geral de trânsito;
- certidão de crédito junto com Mov848;
- ações de juntar/intimar após a prévia.

Portar em etapas:

1. renúncia;
2. previsão geral;
3. atalho “Só Certidão de Crédito (sem Mov848)”;
4. integração com juntar/intimar.

Dependências:

- `arquivo_texto`;
- `certidao_layout`;
- `CertidaoRegistro` ou `PrazoDjenRecord` adaptado;
- `certidao_credito_service`.

**Aceite:** prévia do trânsito permite gerar certidão de trânsito, renúncia,
previsão e certidão de crédito sem quebrar a Mov848 existente.

### Fase 5 — Decurso e condição de decurso

Portar do pacote:

- `projudi/decurso_certidao.py`;
- passo `condicao_decurso` em `expedir_rapido.py`;
- texto com `{{ peticao }}` opcional;
- evento/data da petição-protocolo opcionais no decurso.

Adaptar `PrazoDjenRecord` para o registro local.

**Aceite:** RAG de liminar dentro do prazo registra “Aguarde-se o decurso” e
para; depois do decurso segue para a intimação.

### Fase 6 — Dados do pacote

Importar primeiro em modo dry-run:

```bash
python manage.py importar_dados_rag \
  --arquivo dados/rag_export.json \
  --tenant-id 1 \
  --dry-run
```

Depois importar seletivamente:

- 17 modelos, incluindo `Certidão de Crédito — Execução Arquivada`;
- RAGs novas, especialmente:
  - `send_of_v4:57` — contrarrazões;
  - `send_of_v4:58` — trânsito em julgado;
  - `RECORRENTE ESPECÍFICO — DECURSO DO PRAZO PARA CONTRARRAZÕES`.

Preservar os modelos locais já ajustados:

- Carta de Adjudicação;
- Mandado de Entrega;
- Certidão de Decurso de Pagamento Voluntário;
- Ofício 20º BPM;
- Ofício DEPOL.

**Aceite:** novas RAGs/modelos importados sem duplicar as existentes.

### Fase 7 — Testes e validação

Aproveitar os testes do pacote, adaptando imports:

```text
test_certidao_credito.py
test_rag_certidao_base.py
test_oficio_multi_tipo.py
test_carta_adjudicacao.py
test_decurso_condicional.py
test_backport_fase1.py
```

Rodar:

```bash
python manage.py check
python manage.py test
```

Checklist manual:

```text
[ ] Certidão de Crédito gera prévia
[ ] Certidão de Crédito salva registro
[ ] Juntar/Intimar continua funcionando
[ ] Trânsito: renúncia e previsão
[ ] Decurso dentro/depois do prazo
[ ] RAGs novas importadas
[ ] Ofícios múltiplos continuam funcionando
[ ] Carta/mandado continuam funcionando
```

## O que não vale a pena copiar

Não copiar integralmente:

```text
projudi/peticoes_views.py
projudi/certidao_views.py
templates/projudi/certidao_dashboard.html
templates/projudi/movimentacoes_list.html
projudi/urls.py
```

Esses arquivos no pacote são a versão do win, com rotas e módulos que o local
não tem. Portar por diff e por funcionalidade.

## Ordem final sugerida

```text
1. Backup + branch
2. Contexto comum + cache da fila
3. Certidão de Crédito
4. Juntar/Intimar adaptado
5. Trânsito avançado
6. Decurso condicional
7. Importação dos dados
8. Testes e validação
```

## Estimativa

- Fase 0–1: 1 dia
- Fase 2: 2–3 dias
- Fase 3: 2–3 dias
- Fase 4: 2–3 dias
- Fase 5: 1–2 dias
- Fase 6–7: 1–2 dias

Total aproximado: **9 a 14 dias** de implementação e testes, dependendo da
adaptação de `PrazoDjenRecord` e do fluxo de juntada.
