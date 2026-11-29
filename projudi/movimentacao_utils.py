"""Utilidades para as movimentações do Projudi."""
from datetime import date, datetime


def parse_data_mov(valor):
    """Converte dd/mm/aaaa em date; retorna None se inválido."""
    try:
        return datetime.strptime((valor or '').strip(), '%d/%m/%Y').date()
    except (ValueError, TypeError):
        return None


def ordenar_por_data_recente(movs):
    """Ordena as movimentações da mais recente para a mais antiga.

    Itens sem data ficam no final, para não sumirem da fila.
    """
    return sorted(
        movs,
        key=lambda mov: parse_data_mov(mov.get('data')) or date.min,
        reverse=True,
    )


def filtrar_hoje(movs):
    """Mantém apenas as movimentações cuja data é hoje.

    Itens sem data são preservados para não perder movimento por falha de
    leitura da listagem.
    """
    hoje = date.today().strftime('%d/%m/%Y')
    return [
        mov for mov in movs
        if not mov.get('data') or mov.get('data') == hoje
    ]
