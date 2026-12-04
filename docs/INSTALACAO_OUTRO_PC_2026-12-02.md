# Instalação no outro PC — pacote de 02/12/2026

> Atualizado em 04/12/2026. Registros das entregas em
> `docs/ENTREGAS_2026-12-03.md`,
> `docs/ENTREGAS_2026-12-04_OFICIO_CIAP.md` e
> `docs/ENTREGAS_2026-12-04_CARTA_PRECATORIA.md` e
> `docs/ENTREGAS_2026-12-04_CERTIDAO_RECURSO_LAYOUT.md` e
> `docs/ENTREGAS_2026-12-04_CUSTAS_RECURSO_INOMINADO.md`.

Branch:

```text
feature/certidoes-win
```

Último commit incluído:

```text
d370e2a feat: inclui item I, ausencia do autor e restringe AR ao correio
```

Base usada para gerar o pacote:

```text
5cd8bbf
```

## 1. Antes de instalar

Faça backup do banco e dos modelos:

```bash
python manage.py dumpdata > backup_antes_instalacao.json
```

Se possível, copie também o banco PostgreSQL ou faça um dump completo.

> Atenção: as migrações `processes 0044` a `0058` criam/atualizam
> modelos de certidão pelo nome. Se o outro PC tiver modelos com os mesmos
> nomes e conteúdo personalizado, faça backup antes.

## 2. Instalar o código

### Opção A — pelo bundle Git

No pendrive, o arquivo está em:

```text
E:\ENTREGA_WIN_2026-12-01\codigo\feature-certidoes-win.bundle
```

No outro PC:

```bat
cd C:\caminho\do\send_of_v4

git bundle verify E:\ENTREGA_WIN_2026-12-01\codigo\feature-certidoes-win.bundle
git fetch E:\ENTREGA_WIN_2026-12-01\codigo\feature-certidoes-win.bundle feature/certidoes-win:feature/certidoes-win
git checkout feature/certidoes-win
git merge --ff-only feature/certidoes-win
```

Se a branch já existir localmente, use:

```bat
git fetch E:\ENTREGA_WIN_2026-12-01\codigo\feature-certidoes-win.bundle feature/certidoes-win
git checkout feature/certidoes-win
git merge --ff-only FETCH_HEAD
```

### Opção B — pelo patch

O patch está em:

```text
E:\ENTREGA_WIN_2026-12-01\codigo\alteracoes-local.patch
```

Use somente se o outro PC estiver exatamente na base `5cd8bbf`:

```bat
git apply --check E:\ENTREGA_WIN_2026-12-01\codigo\alteracoes-local.patch
git apply E:\ENTREGA_WIN_2026-12-01\codigo\alteracoes-local.patch
```

## 3. Dependências

Não há dependência Python nova obrigatória para essas mudanças. Se o
ambiente ainda não estiver preparado:

```bat
.venv\Scripts\activate
pip install -r requirements.txt
```

## 4. Migrações obrigatórias

```bat
python manage.py migrate
```

Migrações novas deste pacote:

```text
processes/0043_ragexample_rag_base.py
processes/0044_certidao_decurso_penhora.py
processes/0045_certidoes_embargos_layout_win.py
processes/0046_certidao_adjudicacao_layout.py
processes/0047_certidao_transito_julgado.py
processes/0048_conclusao_certidoes.py
processes/0049_transito_sem_conclusao.py
processes/0050_transito_partes_cabecalho.py
processes/0051_transito_apenas_partes.py
processes/0052_embargos_parte_embargante.py
processes/0053_oficio_ciap_cumprimento_transacao.py
processes/0054_rag_ciap_cumprimento.py
processes/0055_oficio_carta_precatoria.py
processes/0056_oficio_carta_precatoria_modalidades.py
processes/0057_oficio_carta_precatoria_informacoes.py
processes/0058_certidao_recurso_inominado_layout.py
processes/0059_certidao_recurso_fonte_maior.py
projudi/0030_movimentacaorecord_enviar_contador.py
projudi/0031_oficio_destinatario.py
```

Conferir:

```bat
python manage.py showmigrations processes
python manage.py showmigrations projudi
```

Todas devem estar com `[X]`.

## 5. Testes e verificação

```bat
python manage.py check
python manage.py test projudi.tests
```

Resultado esperado:

```text
98 testes OK
```

Depois reinicie o servidor Django:

```bat
python manage.py runserver
```

Se estiver usando serviço Windows, reinicie o serviço correspondente.

## 6. Dados opcionais — RAGs novas

As RAGs criadas durante os testes locais não vão automaticamente no
código. O arquivo opcional está em:

```text
E:\ENTREGA_WIN_2026-12-01\dados\rag_movimentacoes_2026-12-02.json
```

Conteúdo:

```text
RAG 2647 — intimação da parte autora com evento
RAG 2648 — intimação do executado para cumprimento de sentença
RAG 2650 — remessa à contadoria
RAG 2651 — remessa à contadoria com vários eventos
RAG 2655 — intimação da parte autora sobre petição (evento automático)
```

Primeiro rode em modo de conferência:

```bat
python manage.py importar_dados_rag ^
  --arquivo E:\ENTREGA_WIN_2026-12-01\dados\rag_movimentacoes_2026-12-02.json ^
  --tenant-id 1 --dry-run
```

Se estiver correto:

```bat
python manage.py importar_dados_rag ^
  --arquivo E:\ENTREGA_WIN_2026-12-01\dados\rag_movimentacoes_2026-12-02.json ^
  --tenant-id 1
```

Observação: o campo `rag_base` não é restaurado pelo importador. Se quiser
manter o vínculo, abra a RAG 2651 no admin e selecione a RAG 2650 em
**RAG base**.

## 7. Dados opcionais — bloqueios

O arquivo original dos bloqueios está no pacote anterior. Para importar
sem a RAG genérica “Mero expediente”:

```bat
python manage.py importar_dados_rag ^
  --arquivo dados\rag_export_sem_mov.json ^
  --somente-bloqueios --somente-novos ^
  --excluir-import-key send_of_v4:2 --dry-run
```

Confira o dry-run antes de remover o `--dry-run`.

## 8. RAG CNP 21828

Script incluído:

```text
scripts\criar_rag_cnp_21828.py
```

Conferir:

```bat
python scripts\criar_rag_cnp_21828.py --dry-run
```

Criar/atualizar:

```bat
python scripts\criar_rag_cnp_21828.py
```

## 9. Verificação do Analisar RAG

```bat
python scripts\verificar_analisar_rag.py --top-k 10
```

Também é possível testar um texto específico:

```bat
python scripts\verificar_analisar_rag.py ^
  --texto "Certifique-se a tempestividade dos embargos e a segurança do juízo."
```

## 10. Checklist funcional após instalar

Na fila de movimentações:

- [ ] a página abre sem analisar todas as linhas automaticamente;
- [ ] clicar em **Analisar RAG** funciona;
- [ ] **Analisar 5 (devagar)** analisa no máximo 5;
- [ ] cache da lista funciona e **Atualizar lista** recarrega;
- [ ] paginação entre páginas do Projudi funciona;
- [ ] ordenação por RAG semelhante funciona;
- [ ] filtro **Só bloqueios** funciona;
- [ ] link **📅 Calculadora / Calendário** abre o modal;
- [ ] é possível marcar feriado/suspensão;
- [ ] é possível remover marcação errada com **✕ Remover**;
- [ ] calculadora de prazo retorna último dia e decurso;
- [ ] link **⚖️ Trânsito** abre a análise;
- [ ] criar nova RAG simples a partir de outra funciona;
- [ ] campo **RAG base** aparece no admin de Exemplos RAG.

Na geração de certidões:

- [ ] decurso de penhora usa o modelo específico;
- [ ] adjudicação usa o modelo específico;
- [ ] tempestividade/intempestividade dos embargos usam o layout novo;
- [ ] se o prazo ainda não decorreu, aparece observação de aguardamento.

## 11. Principais arquivos alterados

```text
projudi/views.py
projudi/certidao_sugestao.py
projudi/certidao_peticao_views.py
projudi/rag_certidao_views.py
projudi/calendario_views.py
projudi/movimentacao_service.py
projudi/rag_router.py
projudi/urls.py
projudi_client.py
processes/models.py
processes/admin.py
processes/rag_movimentacao.py
processes/movimentacoes_service.py
processes/management/commands/importar_dados_rag.py
templates/base.html
templates/projudi/movimentacoes_list.html
templates/projudi/rag_certidoes.html
templates/projudi/rag_movimentacao_nova.html
templates/projudi/transito_julgado.html
scripts/criar_rag_cnp_21828.py
scripts/verificar_analisar_rag.py
```

## 12. Rollback de emergência

Se precisar voltar as migrações:

```bat
python manage.py migrate projudi 0029
python manage.py migrate processes 0042
```

Atenção:

- `0044` remove o modelo de penhora ao reverter;
- `0045` e `0046` não restauram o conteúdo anterior dos modelos;
- `0043` remove o campo `rag_base`;
- `projudi 0030` remove o campo `enviar_contador`.

Por isso, o backup do banco é obrigatório antes da instalação.
