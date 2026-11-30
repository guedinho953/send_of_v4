"""Grava a transcrição conferida dos bens do evento 72, p. 28.

Processo 0001870-06.2025.8.05.0191 — auto de penhora/avaliação
(Universo Associação). Serve para o formulário da carta já abrir
preenchido; o usuário pode editar e gerar novamente.

Uso:
    .\\.venv\\Scripts\\python.exe seed_bens_evento_72_carta.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ['DJANGO_SETTINGS_MODULE'] = 'core.settings'
os.environ['DJANGO_ALLOW_ASYNC_UNSAFE'] = 'true'

import django  # noqa: E402

django.setup()

from accounts.models import User  # noqa: E402
from projudi.models import BensEventoAdjudicacao  # noqa: E402

PROCESSO = '0001870-06.2025.8.05.0191'
EVENTO = '72'
PAGINA = 28

BENS = """02; Ar Condicionado Split Gree 12000, 220w, pouco usado; 2.800,00
01; Mesa Diretor office com armário lateral, semi-novo; 1.000,00
03; Ventiladores cor preta, marca Ventisol, bom estado; 750,00"""


def main():
    user = User.objects.filter(is_active=True).first()
    obj, created = BensEventoAdjudicacao.objects.update_or_create(
        processo=PROCESSO,
        evento=EVENTO,
        pagina=PAGINA,
        defaults={
            'bens_texto': BENS,
            'valor_total': '4.550,00',
            'valor_extenso': (
                'Quatro mil, quinhentos e cinquenta reais'),
            'user': user,
        },
    )
    print(f'   ✅ Bens do evento {EVENTO}, p. {PAGINA} '
          f'{"criados" if created else "atualizados"} (#{obj.id})')


if __name__ == '__main__':
    main()
