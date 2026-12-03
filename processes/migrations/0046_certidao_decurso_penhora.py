from django.db import migrations


NOME = 'Certidão de Decurso de Prazo — Penhora'

HTML = """
<div style="font-family:'Times New Roman',serif; font-size:14pt; max-width:750px; margin:0 auto;">
  <div style="text-align:center; margin-bottom:6px;">
    <img src="https://projudi.tjba.jus.br/projudi/imagens/brasaoPetroBranco.jpg"
         alt="Brasão TJBA" style="width:80px; margin-bottom:4px;">
    <div style="font-size:15pt; font-weight:bold; text-transform:uppercase;">
      Poder Judiciário do Estado da Bahia
    </div>
    <div style="font-size:15pt; font-weight:bold;">
      Tribunal de Justiça do Estado da Bahia
    </div>
    <div style="font-size:13pt; font-weight:bold;">
      2ª Vara do Sistema dos Juizados Especiais
    </div>
    <div style="font-size:13pt; font-weight:bold;">Paulo Afonso</div>
  </div>

  <hr style="border:0.5px solid #000; margin:4px 0;">

  <div style="font-size:12pt; text-align:center; line-height:1.2;">
    Rua das Caraibeiras, 420, Quadra 04 - 1º Andar, General Dutra -
    PAULO AFONSO<br>
    <strong>pafonso-2vsj@tjba.jus.br</strong> | Funcionamento: 13:00 às
    19:00 | Tel.: (75)3281-8372
  </div>

  <hr style="border:0.5px solid #000; margin:4px 0;">

  <div style="font-size:17pt; font-weight:bold; text-align:center; margin:22px 0 24px;">
    CERTIDÃO DE DECURSO DE PRAZO — PENHORA
  </div>

  <div style="font-size:13pt; font-family:'Courier New',monospace; line-height:1.5; margin-bottom:18px;">
    <strong>PROCESSO N.º</strong> - {{ processo }}<br>
    {% if promovente %}<strong>PROMOVENTE/EXEQUENTE</strong> - {{ promovente }}<br>{% endif %}
    {% if executado %}<strong>PROMOVIDO/EXECUTADO</strong> - {{ executado }}<br>{% endif %}
    {% if evento_penhora %}<strong>PENHORA</strong> - evento {{ evento_penhora }}<br>{% endif %}
    {% if data_intimacao %}<strong>INTIMAÇÃO</strong> - {{ data_intimacao }}<br>{% endif %}
    {% if data_publicacao %}<strong>PUBLICAÇÃO</strong> - {{ data_publicacao }}<br>{% endif %}
    <strong>INÍCIO DO PRAZO</strong> - {{ data_inicio_contagem }}<br>
    <strong>PRAZO</strong> - {{ prazo_dias }} dias úteis<br>
    <strong>ÚLTIMO DIA</strong> - {{ ultimo_dia }}<br>
    <strong>DECURSO</strong> - {{ data_decurso }}
  </div>

  <div style="font-size:14pt; font-family:'Courier New',monospace; margin:0 0 24px; text-align:justify; text-indent:80px; line-height:1.5;">
    {{ observacao_prazo }}
  </div>

  <div style="font-size:14pt; font-family:'Courier New',monospace; margin:0 0 10px; text-align:justify; text-indent:80px;">
    O referido é verdade,<br>Dou fé.
  </div>

  <div style="font-size:14pt; font-family:'Courier New',monospace; margin:30px 0 6px; text-align:center;">
    <div style="margin-bottom:16px;">Paulo Afonso-BA, {{ data }}.</div>
    <strong>{{ servidor }}</strong><br>
    {{ servidor_cargo }}<br>
    Documento Assinado Eletronicamente<sup>1</sup>
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:10px 0 0; text-align:justify; line-height:1.2;">
    <sup>1</sup> Documento assinado eletronicamente conforme arts. 1º e 2º
    da Lei nº. 11.419/06, que dispõe sobre a informatização do processo
    digital. O documento pode ser acessado no endereço eletrônico
    https://projudi.tjba.jus.br/projudi/ sob o número acima epigrafado.
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; text-align:right; margin-top:16px; margin-bottom:24px;">
    {{ processo }}
  </div>
</div>
"""


def criar_template(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    DocumentTemplate.objects.update_or_create(
        name=NOME,
        defaults={
            'template_type': 'certidao',
            'description': (
                'Certidão de decurso do prazo de impugnação/embargos à '
                'penhora, com evento da penhora, intimação e prazos.'
            ),
            'html_template': HTML,
            'active': True,
        },
    )


def remover_template(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    DocumentTemplate.objects.filter(name=NOME).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('processes', '0045_ragexample_import_key'),
    ]

    operations = [
        migrations.RunPython(criar_template, remover_template),
    ]
