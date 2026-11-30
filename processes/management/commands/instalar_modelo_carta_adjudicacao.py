"""Instala/atualiza o modelo local da Carta de Adjudicação.

O modelo fica em ``templates/projudi/carta_adjudicacao_documento.html``
e usa os bens no corpo da carta, além do evento da penhora.
"""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from processes.models import DocumentTemplate

NOME_MODELO = 'Carta de Adjudicação — modelo local (evento e bens)'


class Command(BaseCommand):
    help = 'Instala/atualiza o modelo local da Carta de Adjudicação.'

    def handle(self, *args, **options):
        caminho = (
            Path(settings.BASE_DIR)
            / 'templates'
            / 'projudi'
            / 'carta_adjudicacao_documento.html'
        )
        html = caminho.read_text(encoding='utf-8')
        template, criado = DocumentTemplate.objects.update_or_create(
            name=NOME_MODELO,
            defaults={
                'template_type': 'mandado',
                'description': (
                    'Carta de adjudicação com os bens descritos no corpo '
                    'e indicação do evento da penhora.'
                ),
                'html_template': html,
                'active': True,
            },
        )
        acao = 'criado' if criado else 'atualizado'
        self.stdout.write(self.style.SUCCESS(
            f'Modelo {acao}: #{template.id} — {template.name}'))
