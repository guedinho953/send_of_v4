from django.db import migrations


TITULO_ANTIGO = (
    '<div style="font-size:14pt; font-weight:bold; text-align:center; '
    'margin:22px 0 30px;">CERTIDÃO DE PRAZO</div>'
)
TITULO_NOVO = (
    '<div style="font-size:14pt; font-weight:bold; text-align:center; '
    'margin:22px 0 30px;">'
    '{{ titulo_certidao|default:"CERTIDÃO DE PRAZO" }}</div>'
)
PROMOVIDO_ANTIGO = (
    '    <tr><td><strong>PROMOVIDO(A)(S)</strong></td><td>-</td>'
    '<td>{{ parte }}</td></tr>'
)
PROMOVIDO_NOVO = (
    '    {% if not ocultar_promovido %}\n'
    '    <tr><td><strong>PROMOVIDO(A)(S)</strong></td><td>-</td>'
    '<td>{{ parte }}</td></tr>\n'
    '    {% endif %}'
)


def atualizar_template(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    template = DocumentTemplate.objects.filter(
        name='Certidão de Prazo'
    ).first()
    if not template:
        return
    html = template.html_template or ''
    if TITULO_ANTIGO in html:
        html = html.replace(TITULO_ANTIGO, TITULO_NOVO)
    if PROMOVIDO_ANTIGO in html:
        html = html.replace(PROMOVIDO_ANTIGO, PROMOVIDO_NOVO)
    if html != template.html_template:
        template.html_template = html
        template.save(update_fields=['html_template'])


class Migration(migrations.Migration):

    dependencies = [
        ('projudi', '0028_corrige_texto_certidao_prazo'),
    ]

    operations = [
        migrations.RunPython(atualizar_template, migrations.RunPython.noop),
    ]
