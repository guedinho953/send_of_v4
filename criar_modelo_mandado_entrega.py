"""Cria/atualiza o modelo de MANDADO DE ENTREGA.

Mesmo padrão dos ofícios/carta de adjudicação: HTML no DocumentTemplate,
editável no admin. O mandado reutiliza os bens da carta de adjudicação.

Uso:
    .\\.venv\\Scripts\\python.exe criar_modelo_mandado_entrega.py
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

NOME = 'Mandado de Entrega — bens adjudicados'


def main():
    source = get_template(
        'projudi/mandado_entrega_documento.html').template.source
    tpl, created = DocumentTemplate.objects.update_or_create(
        name=NOME,
        defaults={
            'template_type': 'mandado',
            'description': (
                'Mandado de entrega dos bens adjudicados na carta de '
                'adjudicação, com endereço do executado e assinatura.'
            ),
            'html_template': source,
            'active': True,
        },
    )
    print(f'   ✅ Modelo de mandado de entrega #{tpl.id} '
          f'{"criado" if created else "atualizado"}: {tpl.name}')


if __name__ == '__main__':
    main()
