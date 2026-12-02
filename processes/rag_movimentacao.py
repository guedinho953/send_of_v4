"""Filtros de RAG de movimentação simples.

Uma RAG de movimentação simples não gera certidão, mandado nem ofício.
Ela executa somente passos de movimentação no Projudi (581/11383),
opcionalmente com intimação eletrônica, mas sem AR, solicitação ou
expedição de documento.
"""

# `localizar` também é uma movimentação simples: só altera o
# localizador do processo, sem gerar certidão/mandado/ofício.
TIPOS_PERMITIDOS = {'movimentacao', 'localizar', 'contadoria'}
TIPOS_BLOQUEADOS = {
    'mandado', 'oficio', 'certidao',
    'solicitar_expedicao', 'solicitar_mandado', 'solicitar_oficio',
    'expedir_ar', 'expedir_mandado', 'expedir_oficio',
}
CHAVES_BLOQUEADAS = (
    'mandado_polo', 'mandado_subtipo',
    'solicitar_mandado', 'solicitar_oficio',
    'expedir_ar', 'fallback_ar', 'assinar_ar',
    'template_id', 'fallback_template_id',
    # RAG com prazo/certidão não é movimentação simples, mesmo que o
    # passo use apenas o tipo "movimentacao".
    'flag_certidao', 'expede_certidao_prazo',
    'decurso_prazo', 'exigir_intimacao_penhora',
)
FALLBACKS_BLOQUEADOS = {
    'mandado', 'oficio', 'certidao',
    'solicitar_mandado', 'solicitar_oficio', 'solicitar_expedicao',
}


def passo_movimentacao_simples(passo, incluir_intimacao=False):
    if not isinstance(passo, dict):
        return False
    tipo = str(passo.get('tipo') or '').strip().lower()
    permitidos = set(TIPOS_PERMITIDOS)
    if incluir_intimacao:
        permitidos.add('intimacao_eletronica')
    if tipo not in permitidos:
        return False
    if tipo in TIPOS_BLOQUEADOS:
        return False
    fallback = str(passo.get('fallback') or '').strip().lower()
    if fallback in FALLBACKS_BLOQUEADOS:
        return False
    for chave in CHAVES_BLOQUEADAS:
        valor = passo.get(chave)
        if valor not in (None, False, '', 0, '0', [], {}):
            return False
    return True


def sequencia_movimentacao_simples(sequencia, incluir_intimacao=False):
    if not isinstance(sequencia, list) or not sequencia:
        return False
    return all(
        passo_movimentacao_simples(
            passo, incluir_intimacao=incluir_intimacao)
        for passo in sequencia
    )


def rag_e_bloqueio(rag):
    """RAG ativa sem tipo de certidão e sem sequência = NÃO executar.

    É usada para interromper o match em despachos que não devem gerar
    movimento algum. Atos que pedem expressamente certidão ficam fora
    dessa regra: são RAGs incompletas, não bloqueios. Sem essa exceção,
    ``CERTIFIQUE-SE A TEMPESTIVIDADE...`` e ``CERTIDÃO DE HONORÁRIOS``
    apareceriam como "Não executar" por engano.
    """
    if not rag:
        return False
    modo = str(getattr(rag, 'modo_saida', '') or '').strip().lower()
    if modo == 'bloqueio':
        return True
    if (getattr(rag, 'tipo_certidao', '') or '').strip():
        return False
    ato = str(getattr(rag, 'despacho_ato', '') or '').strip().upper()
    if ato.startswith('CERTIFIQUE-SE'):
        return False
    if 'CERTIDÃO DE' in ato or 'CERTIDAO DE' in ato:
        return False
    return not bool(getattr(rag, 'sequencia_cumprimento', None) or [])


def rag_movimentacao_simples(rag, incluir_intimacao=False):
    if not rag or (getattr(rag, 'tipo_certidao', '') or '').strip():
        return False
    return sequencia_movimentacao_simples(
        getattr(rag, 'sequencia_cumprimento', None) or [],
        incluir_intimacao=incluir_intimacao,
    )


def rags_movimentacao_simples(queryset=None, incluir_intimacao=False):
    """Lista RAGs ativas que só executam movimentação simples."""
    from processes.models import RAGExample

    if queryset is None:
        queryset = RAGExample.objects.filter(active=True)
    return [
        rag for rag in queryset
        if rag_movimentacao_simples(
            rag, incluir_intimacao=incluir_intimacao)
    ]
