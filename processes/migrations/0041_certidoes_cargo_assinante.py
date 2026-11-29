from django.db import migrations


CARGOS_ANTIGOS = (
    'Servidor Secretaria 2',
    'Servidor de Secretaria 2',
)


def atualizar_cargo(apps, schema_editor):
    """Troca o cargo fixo pelo placeholder escolhido na tela.

    Os modelos antigos de certidão (Tempestividade/Trânsito e Recurso
    Inominado) gravavam "Servidor Secretaria 2" direto no HTML. Assim,
    mesmo escolhendo "Secretário em Substituição" no formulário, o
    documento saía com o cargo antigo.
    """
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    for template in DocumentTemplate.objects.filter(template_type='certidao'):
        html = template.html_template or ''
        novo = html
        for cargo in CARGOS_ANTIGOS:
            novo = novo.replace(cargo, '{{ servidor_cargo }}')
        if novo != html:
            template.html_template = novo
            template.save(update_fields=['html_template'])


class Migration(migrations.Migration):

    dependencies = [
        ('processes', '0040_alter_ragexample_tipo_certidao'),
    ]

    operations = [
        migrations.RunPython(atualizar_cargo, migrations.RunPython.noop),
    ]
