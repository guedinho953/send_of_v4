from django.db import migrations


NOMES = [
    'Certidão de Decurso de Prazo para Pagamento Voluntário',
    'MUDANÇA DECURSO DO PRAZO PAGAMENTO VOLUNTÁRIO',
]

LINHA_12 = (
    '    <tr>\n'
    '      <td><strong>PUBLICAÇÃO</strong></td>\n'
    '      <td>-</td>\n'
    '      <td>{{ data_publicacao }}</td>\n'
    '    </tr>'
)


def atualizar(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    for tpl in DocumentTemplate.objects.filter(name__in=NOMES):
        html = tpl.html_template or ''
        original = html
        html = html.replace(
            '<strong>PUBLICAÇÃO</strong> - {{ data_publicacao }}<br>',
            '{% if data_publicacao %}<strong>PUBLICAÇÃO</strong> - '
            '{{ data_publicacao }}<br>{% endif %}',
        )
        html = html.replace(
            '. Publicação em\n    {{ data_publicacao }}; início do prazo em',
            '.{% if data_publicacao %} Publicação em\n    '
            '{{ data_publicacao }};{% endif %} início do prazo em',
        )
        if LINHA_12 in html:
            html = html.replace(
                LINHA_12,
                '    {% if data_publicacao %}\n'
                + LINHA_12
                + '\n    {% endif %}',
            )
        if html != original:
            tpl.html_template = html
            tpl.save(update_fields=['html_template'])


class Migration(migrations.Migration):
    dependencies = [
        ('processes', '0042_certidao_inominado_recorrente'),
    ]

    operations = [
        migrations.RunPython(atualizar, migrations.RunPython.noop),
    ]
