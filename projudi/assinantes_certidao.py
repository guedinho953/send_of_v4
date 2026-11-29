"""Assinantes padrão das certidões."""

ASSINANTES = {
    'ivan': (
        'IVAN GUEDES DA SILVA',
        'Secretário em Substituição',
    ),
    'ivan_servidor': (
        'IVAN GUEDES DA SILVA',
        'Servidor Secretaria 2',
    ),
    'mauro': (
        'MAURO EMÍLIO VIANA DA SILVA MOREIRA',
        'Secretário',
    ),
}

ASSINANTE_PADRAO = 'ivan_servidor'

# Cargos oferecidos no seletor independente. O usuário também pode
# digitar um cargo livre escolhendo "Outro".
CARGOS = [
    'Secretário em Substituição',
    'Servidor Secretaria 2',
    'Secretário',
]


def resolver_assinante(chave=None, nome='', cargo=''):
    """Resolve a assinatura escolhida na tela.

    O nome vem do seletor de assinante; o cargo pode ser o padrão daquele
    assinante ou um cargo escolhido separadamente. A opção ``outro``
    permite digitar nome e cargo livres.
    """
    chave = (chave or ASSINANTE_PADRAO).strip()
    if chave == 'outro':
        padrao = ASSINANTES[ASSINANTE_PADRAO]
        return (nome.strip() or padrao[0], cargo.strip() or padrao[1])

    nome_padrao, cargo_padrao = ASSINANTES.get(
        chave, ASSINANTES[ASSINANTE_PADRAO])
    return (nome_padrao, cargo.strip() or cargo_padrao)
