from django.db import migrations


NOME = 'MUDANÇA DECURSO DO PRAZO PAGAMENTO VOLUNTÁRIO'

BLOCO_DISP = (
    '    <tr>\n'
    '      <td><strong>DISPONIBILIZAÇÃO</strong></td>\n'
    '      <td>-</td>\n'
    '      <td>{{ data_intimacao }}</td>\n'
    '    </tr>'
)


def atualizar(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    tpl = DocumentTemplate.objects.filter(name=NOME).first()
    if not tpl:
        return
    html = (tpl.html_template or '').replace('\r\n', '\n')
    original = html
    html = html.replace(
        '<td>evento {{ evento_intimacao }}</td>',
        '<td>evento {{ evento_intimacao }} em {{ data_intimacao }}</td>',
        1,
    )
    if BLOCO_DISP in html:
        html = html.replace(
            BLOCO_DISP,
            "    {% if meio != 'mandado' and meio != 'ar' %}\n"
            + BLOCO_DISP
            + '\n    {% endif %}',
            1,
        )
    if html != original:
        tpl.html_template = html
        tpl.save(update_fields=['html_template'])


class Migration(migrations.Migration):
    dependencies = [
        ('processes', '0043_publicacao_condicional_decurso'),
    ]

    operations = [
        migrations.RunPython(atualizar, migrations.RunPython.noop),
    ]
