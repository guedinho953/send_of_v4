"""Instala/atualiza o modelo local da Certidão de Crédito."""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from processes.models import DocumentTemplate
from projudi.certidao_constants import NOME_CERTIDAO_CREDITO

NOME_MODELO = NOME_CERTIDAO_CREDITO


class Command(BaseCommand):
    help = 'Instala/atualiza o modelo da Certidão de Crédito.'

    def handle(self, *args, **options):
        caminho = (
            Path(settings.BASE_DIR)
            / 'templates'
            / 'projudi'
            / 'certidao_credito_documento.html'
        )
        html = caminho.read_text(encoding='utf-8')
        template, criado = DocumentTemplate.objects.update_or_create(
            name=NOME_MODELO,
            defaults={
                'template_type': 'certidao',
                'description': (
                    'Certidão de Crédito para execução arquivada, com '
                    'contexto do processo e valores.'
                ),
                'html_template': html,
                'active': True,
            },
        )
        self.stdout.write(self.style.SUCCESS(
            f'Modelo {"criado" if criado else "atualizado"}: '
            f'#{template.id} — {template.name}'))
