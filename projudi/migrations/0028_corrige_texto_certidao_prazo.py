from django.db import migrations


ANTIGO = (
    '  Certifico que, referente ao processo em epígrafe, '
    '{% if recorrente %}tendo como recorrente '
    '<strong>{{ recorrente }}</strong>, {% endif %}{{ observacao_prazo }}'
)
NOVO = '  {{ observacao_prazo }}'


def atualizar_template(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    template = DocumentTemplate.objects.filter(
        name='Certidão de Prazo'
    ).first()
    if not template:
        return
    html = template.html_template or ''
    if ANTIGO in html:
        html = html.replace(ANTIGO, NOVO)
    else:
        # Tolerância para pequenas diferenças de espaços em modelos já
        # existentes no banco.
        html = html.replace(
            'Certifico que, referente ao processo em epígrafe, ', ''
        )
        html = html.replace(
            '{% if recorrente %}tendo como recorrente '
            '<strong>{{ recorrente }}</strong>, {% endif %}', ''
        )
    if html != template.html_template:
        template.html_template = html
        template.save(update_fields=['html_template'])


class Migration(migrations.Migration):

    dependencies = [
        ('processes', '0039_ragexample_acoes_fluxo_ragexample_evento_intimacao_and_more'),
        ('projudi', '0027_transito_renuncia'),
    ]

    operations = [
        migrations.RunPython(atualizar_template, migrations.RunPython.noop),
    ]
