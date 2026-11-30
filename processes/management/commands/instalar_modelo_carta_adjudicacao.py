"""Instala/atualiza os modelos locais de carta e mandado de adjudicação.

Os modelos ficam em:
- ``templates/projudi/carta_adjudicacao_documento.html``
- ``templates/projudi/mandado_entrega_documento.html``

A carta usa os bens no corpo e o evento da penhora; o mandado usa os
mesmos bens e referencia a carta pelo processo e pelo número do documento.
"""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from processes.models import DocumentTemplate

NOME_CARTA = 'Carta de Adjudicação — modelo local (evento e bens)'
NOME_MANDADO = 'Mandado de Entrega — bens adjudicados'


class Command(BaseCommand):
    help = 'Instala/atualiza os modelos locais de carta e mandado.'

    def _html(self, nome):
        caminho = (
            Path(settings.BASE_DIR)
            / 'templates'
            / 'projudi'
            / nome
        )
        return caminho.read_text(encoding='utf-8')

    def handle(self, *args, **options):
        carta, criada_carta = DocumentTemplate.objects.update_or_create(
            name=NOME_CARTA,
            defaults={
                'template_type': 'mandado',
                'description': (
                    'Carta de adjudicação com os bens descritos no corpo '
                    'e indicação do evento da penhora.'
                ),
                'html_template': self._html(
                    'carta_adjudicacao_documento.html'),
                'active': True,
            },
        )
        mandado, criado_mandado = DocumentTemplate.objects.update_or_create(
            name=NOME_MANDADO,
            defaults={
                'template_type': 'mandado',
                'description': (
                    'Mandado de entrega vinculado à carta de adjudicação '
                    'pelo processo e pelo número da carta.'
                ),
                'html_template': self._html(
                    'mandado_entrega_documento.html'),
                'active': True,
            },
        )
        self.stdout.write(self.style.SUCCESS(
            f'Carta {"criada" if criada_carta else "atualizada"}: '
            f'#{carta.id} — {carta.name}'))
        self.stdout.write(self.style.SUCCESS(
            f'Mandado {"criado" if criado_mandado else "atualizado"}: '
            f'#{mandado.id} — {mandado.name}'))
