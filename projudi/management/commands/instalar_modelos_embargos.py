"""Instala/atualiza os modelos separados de embargos.

O modelo base continua existindo como fallback. Estes dois modelos são
usados automaticamente conforme a data do protocolo:
  - tempestivo: Certidão de Tempestividade dos Embargos à Execução
  - intempestivo: Certidão de Intempestividade dos Embargos à Execução
"""

from django.core.management.base import BaseCommand

from processes.models import DocumentTemplate

BASE = 'Certidão de Impugnação/Embargos à Execução'
TEMPESTIVIDADE = 'Certidão de Tempestividade dos Embargos à Execução'
INTEMPESTIVIDADE = 'Certidão de Intempestividade dos Embargos à Execução'
TITULO_BASE = 'CERTIDÃO DE IMPUGNAÇÃO/EMBARGOS À EXECUÇÃO'


def _processo_no_topo(html):
    """Coloca o bloco do processo antes do título da certidão."""
    import re

    titulo = re.search(
        r'(\s*<div style="font-size:14pt; font-weight:bold; '
        r'text-align:center; margin:22px 0 30px;">\s*'
        r'\{\{ titulo_certidao \}\}\s*</div>)',
        html, re.S,
    )
    processo = re.search(
        r'(\s*<div style="font-size:12pt; font-family:\'Courier New\','
        r'monospace; margin:0 0 24px;">\s*<table.*?</table>\s*</div>)',
        html, re.S,
    )
    if not titulo or not processo or processo.start() < titulo.start():
        return html
    return (
        html[:titulo.start()]
        + processo.group(1)
        + html[titulo.end():processo.start()]
        + titulo.group(1)
        + html[processo.end():]
    )


class Command(BaseCommand):
    help = 'Instala os modelos de tempestividade e intempestividade dos embargos.'

    def handle(self, *args, **options):
        base = DocumentTemplate.objects.filter(
            name=BASE, template_type='certidao', active=True,
        ).first()
        if not base:
            self.stderr.write(
                f'Modelo base não encontrado: {BASE}'
            )
            return

        for nome in (TEMPESTIVIDADE, INTEMPESTIVIDADE):
            # O título fica no texto do modelo/RAG, não no template base,
            # para não duplicar quando o usuário escreve o título.
            html = (base.html_template or '').replace(
                TITULO_BASE, '{{ titulo_certidao }}')
            html = _processo_no_topo(html)
            template, criado = DocumentTemplate.objects.update_or_create(
                name=nome,
                defaults={
                    'template_type': 'certidao',
                    'description': (
                        'Modelo de embargos à execução para usar conforme '
                        'a tempestividade apurada.'
                    ),
                    'html_template': html,
                    'active': True,
                },
            )
            self.stdout.write(self.style.SUCCESS(
                f'Modelo {"criado" if criado else "atualizado"}: '
                f'#{template.id} — {template.name}'
            ))
