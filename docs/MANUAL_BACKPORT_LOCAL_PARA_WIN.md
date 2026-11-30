# Manual de backport — melhorias locais para o `send_of_v4_win`

> Referência local: branch `feature/certidoes-win`
> Objetivo: levar ao win apenas as melhorias/correções que o win ainda não tem,
> sem fazer merge cego e sem sobrescrever modelos ou fluxos próprios do win.

## Antes de começar

No repositório do win:

```bash
git status
git checkout -b backport/melhorias-locais
```

Faça backup do banco e dos modelos de documento antes de aplicar.

Não copie arquivos inteiros sem comparar. Vários arquivos do win evoluíram em
paralelo. A ordem abaixo é por prioridade.

---

## 1. Correção do admin e da sequência JSON — PRIORIDADE ALTA

### Problema

O admin do win quebra quando alguma RAG tem `sequencia_cumprimento` salva como
string JSON:

```text
AttributeError: 'str' object has no attribute 'get'
```

### 1.1 `processes/models.py`

No método `save()` de `RAGExample`, antes de `super().save()`:

```python
if self.sequencia_cumprimento is None:
    self.sequencia_cumprimento = []
if isinstance(self.sequencia_cumprimento, str):
    import json

    try:
        seq = json.loads(self.sequencia_cumprimento or '[]')
    except (TypeError, ValueError):
        seq = []
    self.sequencia_cumprimento = seq if isinstance(seq, list) else []
```

### 1.2 `processes/admin.py`

Substituir `resumo_sequencia` por:

```python
def resumo_sequencia(self, obj):
    seq = obj.sequencia_cumprimento or []
    if isinstance(seq, str):
        try:
            seq = json.loads(seq or '[]')
        except (TypeError, ValueError):
            seq = []
    if not isinstance(seq, list):
        seq = []
    seq = [s for s in seq if isinstance(s, dict)]
    if not seq:
        return '—'
    total = len(seq)
    tipos = ', '.join(str(s.get('tipo', '?')) for s in seq[:5])
    if total > 5:
        tipos += f' … +{total-5}'
    return f'{total} passo(s): {tipos}'
```

### 1.3 Normalizar os registros existentes

No shell do win:

```bash
python manage.py shell
```

```python
from processes.models import RAGExample

for r in RAGExample.objects.all():
    if isinstance(r.sequencia_cumprimento, str):
        r.save(update_fields=['sequencia_cumprimento'])
        print('normalizada', r.id)
```

### Teste

```bash
python manage.py check
```

Abrir:

```text
/admin/processes/ragexample/
```

Deve carregar sem `AttributeError`.

---

## 2. Ofício DEPOL — preservar parágrafos do parecer — PRIORIDADE ALTA

### Problema

No win, `_limpar_parecer_mp` faz:

```python
texto = re.sub(r'\s+', ' ', texto)
```

Isso transforma o parecer inteiro em uma linha só.

### 2.1 `expedir_oficios_por_tipo.py`

Substituir a função por:

```python
def _limpar_parecer_mp(texto):
    """Mantém parágrafos e quebras de linha do parecer original."""
    texto = (
        str(texto or '')
        .replace('\xa0', ' ')
        .replace('\r\n', '\n')
        .replace('\r', '\n')
    )
    texto = re.split(
        r'(?i)\s*Assinado eletronicamente por', texto)[0]
    texto = re.split(
        r'(?i)\s*Documento assinado eletronicamente', texto)[0]
    texto = re.split(
        r'(?i)\s*C[óo]digo de valida[çc][ãa]o', texto)[0]
    texto = re.split(
        r'(?i)\s*Paulo\s+Afonso[^\n]*(?:data\s+da\s+assinatura|assinatura)',
        texto,
    )[0]

    linhas = []
    for linha in texto.split('\n'):
        linha = re.sub(r'[ \t]+', ' ', linha).strip()
        if not linha:
            if linhas and linhas[-1] != '':
                linhas.append('')
            continue
        if re.fullmatch(
                r'(?:P[ÁA]GINA|PAG\.?)?\s*\d+', linha, re.I):
            continue
        if any(k in linha.lower() for k in (
                'assinado eletronicamente',
                'documento assinado',
                'código de validação',
                'codigo de validacao')):
            continue
        linhas.append(linha)

    texto = '\n'.join(linhas).strip()
    return re.sub(r'\n{3,}', '\n\n', texto)
```

### 2.2 Template do ofício DEPOL

O template já usa:

```django
{{ parecer_mp_texto|linebreaksbr }}
```

Com os parágrafos preservados, o resultado mantém os blocos.

### Teste

Gere um ofício DEPOL com cópia e confira:

- parágrafos separados;
- numeração das diligências;
- assinatura/código de validação removidos.

---

## 3. Carta de Adjudicação e Mandado de Entrega — PRIORIDADE ALTA

Arquivos envolvidos no local:

```text
projudi/carta_adjudicacao_service.py
projudi/mandado_views.py
templates/projudi/carta_adjudicacao_documento.html
templates/projudi/mandado_entrega_documento.html
processes/management/commands/instalar_modelo_carta_adjudicacao.py
```

### 3.1 Normalizar o número do processo

Em `projudi/mandado_views.py`:

```python
from base.utils import format_process_number, normalize_process_number


def _numero_processo_exibicao(numero):
    """Formata CNJ quando vier só com os dígitos."""
    digitos = normalize_process_number(numero)
    if len(digitos) in (17, 20):
        return format_process_number(digitos.zfill(20))
    return numero
```

Usar em `CartaAdjudicacaoNovaView` no GET e no POST:

```python
numero = _numero_processo_exibicao(numero)
```

### 3.2 Buscar bens pelo processo, não pelo evento

Ao importar bens/cache, comparar o processo normalizado:

```python
digitos = normalize_process_number(numero).lstrip('0')
```

E escolher o cache com mais bens:

```python
candidatos.sort(
    key=lambda item: (item[0], item[1], item[2]),
    reverse=True,
)
```

Não use apenas `order_by('-updated_at')`: um cache vazio ou com um item pode
esconder a lista completa.

### 3.3 Vínculo mandado → carta

No `contexto_doc` do mandado, procurar a última carta do processo:

```python
carta_doc = (
    GeneratedDocument.objects
    .filter(template__name__icontains='Carta de Adjudicação')
    .filter(process__number_normalized__in=[
        digitos_proc, digitos_proc.lstrip('0'),
    ])
    .order_by('-id')
    .first()
)
carta_numero = (
    f'{carta_doc.sequential_number:03d}/{carta_doc.year}'
    if carta_doc else ''
)
```

No template do mandado, referenciar o processo:

```django
adjudicados por meio da carta de adjudicação extraída dos autos do
processo nº <strong>{{ processo }}</strong>
```

O número da carta é controle interno do Projudi e **não precisa aparecer** no
texto do mandado.

### 3.4 Assinatura

A carta e o mandado usam o servidor escolhido:

```django
<strong>{{ servidor_nome }}</strong><br>
{{ servidor_cargo }}
```

No mandado, não usar a assinatura do juiz.

### 3.5 Logo

Ao colar no FCKeditor, preservar o brasão original do modelo do Projudi:

```javascript
const brasao = original.match(
    /<img[^>]+src=["'][^"']*brasao[^"']*["'][^>]*>/i);
if (brasao && brasao[0]) {
    novo = novo.replace(
        /<img[^>]+src=["']data:image[^"']*["'][^>]*>/i,
        brasao[0]
    );
} else {
    novo = novo.replace(
        /(<img[^>]+src=["'])data:image[^"']*(["'][^>]*>)/i,
        '$1https://projudi.tjba.jus.br/projudi/imagens/brasaoPetroBranco.jpg$2'
    );
}
```

Limpar o editor antes:

```javascript
ed.SetHTML('');
```

### 3.6 Modelos

No win, aplicar os modelos:

```bash
python manage.py instalar_modelo_carta_adjudicacao
```

Ou copiar o conteúdo de:

```text
templates/projudi/carta_adjudicacao_documento.html
templates/projudi/mandado_entrega_documento.html
```

para os modelos correspondentes no banco do win.

---

## 4. RAG de certidão a partir de outra RAG de certidão — PRIORIDADE MÉDIA

No win, a fila de movimentações já cria RAG, mas o clone de certidão foi uma
melhoria local.

### 4.1 Contexto

Em `projudi/views.py`, dentro de `MovimentacoesListView.get_context_data`:

```python
context['rags_certidao'] = list(
    RAGExample.objects.filter(active=True)
    .exclude(tipo_certidao='')
    .select_related('process')
    .order_by('-created_at')[:100]
)
```

### 4.2 View

Em `CriarRagMovimentacaoView.post`:

```python
rag_base_certidao_id = (
    request.POST.get('rag_base_certidao_id') or '').strip()
rag_base_certidao = None
if modo == 'certidao' and rag_base_certidao_id.isdigit():
    base_cert = RAGExample.objects.filter(
        id=int(rag_base_certidao_id), active=True).first()
    if base_cert and (
        base_cert.tipo_certidao
        or base_cert.suggested_templates.filter(
            template_type='certidao', active=True).exists()
    ):
        rag_base_certidao = base_cert
```

Ao criar:

```python
tipo_certidao = (
    (rag_base_certidao.tipo_certidao if rag_base_certidao else '')
    or _tipo_por_texto(texto)
)
```

Copiar da base:

```python
tipo_localizador=base_cert.tipo_localizador if base_cert else '',
localizador=base_cert.localizador if base_cert else '',
tipo_conclusao=base_cert.tipo_conclusao if base_cert else '',
juiz_conclusao=base_cert.juiz_conclusao if base_cert else '',
seguranca_juizo=base_cert.seguranca_juizo if base_cert else '',
similaridade_minima=base_cert.similaridade_minima if base_cert else None,
prazo_dias=base_cert.prazo_dias if base_cert else None,
modo_saida=base_cert.modo_saida if base_cert else 'certidao',
observacao_tempestiva=base_cert.observacao_tempestiva if base_cert else '',
observacao_intempestiva=base_cert.observacao_intempestiva if base_cert else '',
acoes_fluxo=list(base_cert.acoes_fluxo or []) if base_cert else [],
```

Copiar o modelo:

```python
templates_base = list(
    base_cert.suggested_templates.filter(
        template_type='certidao', active=True)
) if base_cert else []
if templates_base:
    rag.suggested_templates.set(templates_base)
```

### 4.3 Template da fila

Adicionar o select antes do botão:

```django
<select name="rag_base_certidao_id">
    <option value="">RAG de certidão base (opcional)</option>
    {% for r in rags_certidao %}
    <option value="{{ r.id }}">
        #{{ r.id }} — {{ r.tipo_certidao|default:"certidão" }} —
        {{ r.despacho_ato|truncatechars:45 }}
    </option>
    {% endfor %}
</select>
```

---

## 5. Campos condicionais na movimentação — PRIORIDADE MÉDIA

No formulário da fila, mostrar campos conforme o tipo:

- `impugnacao_embargos_execucao`:
  - data do protocolo;
  - evento da impugnação;
  - segurança do juízo.
- `decurso_pagamento`, `decurso_debito_remanescente`,
  `decurso_manifestacao_adjudicacao`, `decurso_cumprimento_liminar`:
  - executado;
  - evento do requerimento.
- `recurso_inominado`, `contrarrazoes`:
  - evento do recurso/petição;
  - recorrente;
  - situação do recurso.

### JS

Incluir os novos tipos no mapa:

```javascript
const mapaTipos = {
    inominado: 'recurso_inominado',
    contrarrazoes_inominado: 'contrarrazoes',
    cumprimento_sentenca: 'impugnacao_cumprimento',
    pagamento_impugnacao_penhora: 'impugnacao_penhora',
    impugnacao_embargos_execucao: 'impugnacao_embargos_execucao',
    decurso_pagamento: 'decurso_pagamento',
    decurso_manifestacao_adjudicacao: 'decurso_manifestacao_adjudicacao',
    decurso_cumprimento_liminar: 'decurso_cumprimento_liminar'
};
```

E funções:

```javascript
function alternarModoDecurso(form) {
    const radio = form.querySelector('input[name="tipo"]:checked');
    const aviso = form.querySelector('.aviso-decurso');
    const campos = form.querySelector('.campos-decurso');
    const decurso = radio && (
        radio.value === 'decurso_pagamento'
        || radio.value === 'decurso_debito_remanescente'
        || radio.value === 'decurso_manifestacao_adjudicacao'
        || radio.value === 'decurso_cumprimento_liminar'
    );
    if (aviso) aviso.style.display = decurso ? 'block' : 'none';
    if (campos) campos.style.display = decurso ? 'flex' : 'none';
}
```

---

## 6. Ofícios — seleção múltipla e layout — PRIORIDADE BAIXA/MÉDIA

Arquivos:

```text
templates/projudi/oficio_dashboard.html
projudi/oficio_views.py
```

### 6.1 View

Receber vários tipos:

```python
tipos = [
    t.strip() for t in request.POST.getlist('tipos')
    if t.strip()
]
tipo_outro = (request.POST.get('tipo_outro') or '').strip()
if tipo_outro:
    tipos.append(tipo_outro)
if request.POST.get('oficio_20bpm') == '1':
    tipos.append('20BPM')
```

Rodar o script uma vez por tipo:

```python
for tipo in tipos:
    cmd = list(cmd_base)
    if tipo:
        cmd += ['--tipo', tipo]
    # subprocess.run(...)
```

Se `__todos__` estiver marcado:

```python
if '__todos__' in tipos:
    tipos = ['']
```

### 6.2 Template

Usar checkboxes:

```django
<label><input type="checkbox" name="tipos" value="CIAP"> CIAP</label>
<label><input type="checkbox" name="tipos" value="RPV"> RPV</label>
<label><input type="checkbox" name="tipos" value="DEPOL"> DEPOL</label>
<label><input type="checkbox" name="tipos" value="OFICIO COMUM"> Ofício comum</label>
<label><input type="checkbox" name="tipos" value="20BPM"> 20º BPM</label>
<label><input type="checkbox" name="tipos" value="__todos__"> Todos</label>
```

O CSS responsivo está no arquivo local. Os pontos principais:

```css
.bulk-bar { flex-wrap: wrap; }
.oficio-actions { flex-wrap: wrap; }
.oficio-header { flex-wrap: wrap; }
.oficio-card { overflow-wrap: anywhere; }
.search-bar input { min-width: 0; flex: 1 1 320px; }
```

---

## 7. Polo padrão da RAG simples — PRIORIDADE BAIXA

No win, o comando está com:

```python
parser.add_argument('--polo', default='res')
```

Se o padrão desejado for todos os polos:

```python
parser.add_argument(
    '--polo', default='todos',
    help='Polo da intimação; padrão todos.'
)
```

---

## 8. O que não é necessário levar

Já existiam no win e foram apenas portados:

- campos novos do `RAGExample`;
- `BensEventoAdjudicacao`;
- construtor de RAG de certidão;
- `CriarRagMovimentacaoView`;
- DEPOL com/sem cópia;
- fila/prévia de mandados;
- prévia e ações do trânsito;
- exportação/importação de RAGs.

---

## 9. Checklist de aceite no win

```text
[ ] Admin de RAGExample abre sem AttributeError
[ ] RAGs com sequencia_cumprimento em string foram normalizadas
[ ] Ofício DEPOL com cópia mantém parágrafos
[ ] Carta usa processo normalizado
[ ] Mandado busca bens e carta pelo processo
[ ] Mandado assina pelo servidor
[ ] Logo do modelo do Projudi é preservada
[ ] RAG de certidão base copia configuração e modelo
[ ] Campos condicionais aparecem por tipo
[ ] Ofícios permite marcar vários tipos
[ ] Polo padrão da RAG simples está correto
```

## 10. Testes mínimos

```bash
python manage.py check
python manage.py test
```

Testar manualmente:

```text
/admin/processes/ragexample/
/projudi/movimentacoes/
/projudi/mandados/cartas-adjudicacao/nova/
/projudi/oficios/dashboard/
```

Para o backport, prefira aplicar item por item e commitar separadamente. Isso
facilita reverter caso alguma alteração de layout ou texto não seja desejada no
win.
