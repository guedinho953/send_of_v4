"""Cria/atualiza o modelo de CARTA DE ADJUDICAÇÃO no banco.

Mesmo padrão dos ofícios: o HTML fica em DocumentTemplate (editável no
admin). A tela de nova carta usa esse modelo; se ele não existir, cai no
arquivo templates/projudi/carta_adjudicacao_documento.html.

Uso:
    .\\.venv\\Scripts\\python.exe criar_modelo_carta_adjudicacao.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ['DJANGO_SETTINGS_MODULE'] = 'core.settings'
os.environ['DJANGO_ALLOW_ASYNC_UNSAFE'] = 'true'

import django  # noqa: E402

django.setup()

from django.template.loader import get_template  # noqa: E402

from processes.models import DocumentTemplate  # noqa: E402

NOME = 'Carta de Adjudicação — bens penhorados'


def main():
    source = get_template(
        'projudi/carta_adjudicacao_documento.html').template.source
    tpl, created = DocumentTemplate.objects.update_or_create(
        name=NOME,
        defaults={
            'template_type': 'mandado',
            'description': (
                'Carta de adjudicação com dados do processo, bens '
                'penhorados, valor total, destinatário e assinatura.'
            ),
            'html_template': source,
            'active': True,
        },
    )
    print(f'   ✅ Modelo de carta #{tpl.id} '
          f'{"criado" if created else "atualizado"}: {tpl.name}')


if __name__ == '__main__':
    main()
