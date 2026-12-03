# Plano de uso e implementação sem acesso ao Projudi

**Data:** 03/12/2026
**Objetivo:** preparar o sistema, as RAGs, os modelos e os fluxos de certidão
usando apenas o banco local, sem sessão, cookies ou acesso ao Projudi.

## 1. O que dá para fazer offline

| Área | Offline? | Observação |
|---|---|---|
| Banco local, RAGs, modelos | Sim | CRUD, importação e exportação |
| Analisar RAG (motor de match) | Sim | com texto de teste; não baixa PDF real |
| Prévia de certidão | Sim | usando processo/partes de exemplo |
| Cálculo de prazo e calendário | Sim | `PrazoService` + feriados locais |
| Fila de petições/movimentações | Parcial | precisa de dados simulados |
| Juntar/Intimar real | Não | depende do Projudi |
| Baixar PDF, partes e movimentações | Não | depende da sessão do Projudi |
| Assinatura, AR, mandado, intimação | Não | depende do Projudi |

## 2. Isolamento — não usar o banco de produção

1. Faça backup do `db.sqlite3` atual.
2. Crie uma cópia só para o modo offline:

```powershell
Copy-Item db.sqlite3 var\db_offline.sqlite3
```

3. Aponte o ambiente para a cópia. Duas opções:
   - copiar a pasta do projeto para `D:\send_of_v4_offline`;
   - ou usar uma variável de ambiente/settings que troque o caminho do banco.

Enquanto estiver testando, **não execute** comandos que escrevem no banco real.

## 3. Fase 1 — Preparar os dados

### 3.1 Exportar RAGs e modelos

```powershell
.\.venv\Scripts\python.exe manage.py exportar_dados_rag `
  --saida var\rag_offline.json --tenant-id 1
```

### 3.2 Importar no banco offline

```powershell
.\.venv\Scripts\python.exe manage.py importar_dados_rag `
  --arquivo var\rag_offline.json --tenant-id 1 --dry-run
```

Depois, sem `--dry-run`.

### 3.3 Criar processos de exemplo

Para prévias e testes, cadastre processos/partes fictícios no admin ou via
shell. Nunca use dados pessoais reais no ambiente de treinamento.

## 4. Fase 2 — Preparar as RAGs

### 4.1 RAGs de certidão

Para cada modelo, confira:

- `tipo_certidao` correto;
- `template` vinculado;
- eventos (`evento_despacho`, `evento_intimacao`, `evento_peticao`);
- prazo, segurança do juízo, ações de fluxo;
- `similaridade_minima`;
- `frases_bloqueio` quando for bloqueio rígido.

### 4.2 Movimentações simples

Confira a sequência:

```text
tipo: movimentacao / localizar / contadoria
codigo_mov: 581 ou 11383
tipo_localizador / localizador
observacao
```

### 4.3 RAGs vazias de bloqueio

Regra: ativa + sem `tipo_certidao` + sem `sequencia_cumprimento` = **não executar**.

Use nomes claros:

```text
SEM MOVIMENTAÇÃO - ...
NÃO CUMPRIR - ...
BLOQUEIO - ...
```

Evite RAG vazia genérica como “Mero expediente”.

### 4.4 Verificar sem Projudi

```powershell
.\.venv\Scripts\python.exe scripts\verificar_analisar_rag.py
.\.venv\Scripts\python.exe scripts\verificar_analisar_rag.py `
  --texto "Pesquise-se no Cadastro Nacional de Pessoas"
.\.venv\Scripts\python.exe scripts\verificar_rags_sem_mov.py
```

## 5. Fase 3 — Preparar as certidões

### 5.1 Renderizar todos os modelos

Use os testes locais:

```powershell
.\.venv\Scripts\python.exe manage.py test `
  test_certidao_modelos test_certidao_layouts_win test_certidao_resultado
```

### 5.2 Gerar prévias com dados fictícios

```powershell
.\.venv\Scripts\python.exe manage.py prazo_djen `
  --tipo decurso_manifestacao_adjudicacao `
  --disponibilizacao 14/11/2025 `
  --processo 0000001-11.2026.8.05.0191 `
  --parte "PARTE TESTE" --nao-registrar `
  --saida var\previa_adjudicacao.html
```

Abrir o HTML no navegador e conferir:

- título correto;
- partes;
- evento;
- datas;
- ausência de `{{ ... }}` ou `00/00/00`;
- assinatura.

### 5.3 Regras que precisam ser testadas

```text
decurso ainda não decorrido -> NÃO gera certidão
decurso decorrido            -> gera certidão
protocolo <= último dia      -> TEMPESTIVO
protocolo > último dia       -> INTEMPESTIVO
RAG vazia                    -> NÃO EXECUTAR
```

## 6. Fase 4 — Simular a fila do Projudi

Sem sessão real, use dados simulados:

- criar `PrazoDjenRecord` de exemplo no banco offline;
- usar `montar_plano()` com `certidao_path` de um HTML local;
- usar `test_sem_projudi.py` e `_validacao_prazo_offline.py`;
- para a tela de movimentações, criar uma lista fake e testar com `unittest.mock`.

Exemplo de teste de fila:

```python
from unittest.mock import patch
fake = [{
    'processo': '0000001-11.2026.8.05.0191',
    'tipo': 'Mero expediente',
    'data': '02/12/2026',
    'link_processo': 'https://projudi/exemplo',
    'link_documento': 'https://projudi/exemplo.pdf',
}]
with patch('projudi.views.ProjudiService.list_movimentacoes',
           return_value=fake):
    ...
```

## 7. Fase 5 — Rodar a interface local

```powershell
.\.venv\Scripts\python.exe manage.py runserver
```

Conferir:

- fila de movimentações com dados fake;
- botão **Analisar RAG** usando documento/texto de teste;
- alternativas e modelo parecido;
- bloqueios “🚫 Não executar”;
- calendário e calculadora;
- prévias de certidão;
- páginas de RAG/modelo.

## 8. Fase 6 — Testes offline

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test `
  test_certidao_modelos `
  test_certidao_layouts_win `
  test_certidao_resultado `
  test_calendario_interativo `
  test_peticoes_fila_views `
  test_juntar_intimar
```

Scripts:

```powershell
.\.venv\Scripts\python.exe test_sem_projudi.py
.\.venv\Scripts\python.exe _validacao_prazo_offline.py
```

## 9. Fase 7 — Transição para o Projudi

Quando o acesso voltar:

1. trocar para o banco real;
2. sincronizar a sessão;
3. rodar `manage.py check`;
4. abrir a fila e testar **uma** movimentação;
5. usar `nao_concluir=True` para testar preenchimento sem concluir;
6. só depois liberar juntada/intimação real.

## 10. O que evitar

- não copiar o banco offline para produção;
- não rodar `juntar_service`/`movimentacao_service` real sem sessão;
- não usar dados pessoais reais em exemplos;
- não importar a RAG genérica “Mero expediente” sem revisar;
- não considerar prévia como certidão assinada.

## 11. Implementado em 03/12/2026

- Tela **📥 Importar processo** em `/projudi/processos/importar/`.
- Upload do PDF completo + HTML do `DadosProcesso`.
- Extração de eventos, documentos, páginas do PDF e vínculos evento ↔ documento.
- Geração local de:
  - `snapshot.json`
  - `eventos.csv`
  - `documentos.csv`
  - `processo.txt`
  - `reconstruido.html`
- Página de conferência em `/projudi/processos/importado/<CNJ>/`.
- Comando de linha de comando:

```powershell
python manage.py importar_espelho_processo `
  --pdf caminho\processo.pdf `
  --html caminho\DadosProcesso.htm `
  --saida var\processos\0000522-65.2016.8.05.0191
```

Teste real com o processo `0000522-65.2016.8.05.0191`:

```text
31 páginas no PDF
51 eventos no HTML
19 documentos no índice do PDF
19 documentos únicos nos links do HTML
100% de correspondência entre os IDs
```

Observação: abrir as abas de documentos no navegador **não** faz o `Ctrl+S`
salvar o conteúdo de cada documento. O PDF completo é que contém os
documentos; o HTML serve para a linha do tempo/eventos.

## 12. Próximo passo recomendado

1. criar o banco offline;
2. importar RAGs/modelos;
3. rodar `verificar_analisar_rag.py` e `verificar_rags_sem_mov.py`;
4. gerar 3 prévias: inominado, embargos e adjudicação;
5. rodar a suíte offline;
6. revisar o checklist acima.
