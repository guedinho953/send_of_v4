from django.db import migrations


NOME = 'Certidão de Trânsito em Julgado'

HTML = """
<div style="font-family:'Times New Roman',serif; font-size:14pt; max-width:780px; margin:0 auto;">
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
    {{ titulo_certidao }}
  </div>

  <div style="font-size:13pt; font-family:'Courier New',monospace; line-height:1.5; margin-bottom:14px;">
    <strong>PROCESSO N.º</strong> - {{ processo }}
  </div>

  <div style="font-size:13pt; font-family:'Courier New',monospace; margin:0 0 16px; text-align:justify; line-height:1.5;">
    {{ intro }}
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:0 0 20px;">
    {{ detalhes|safe }}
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


def criar(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    DocumentTemplate.objects.update_or_create(
        name=NOME,
        defaults={
            'template_type': 'certidao',
            'description': (
                'Certidão de trânsito em julgado, com status por parte, '
                'intimação, último dia e data de trânsito.'
            ),
            'html_template': HTML,
            'active': True,
        },
    )


def reverter(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    DocumentTemplate.objects.filter(name=NOME).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('processes', '0046_certidao_adjudicacao_layout'),
    ]

    operations = [
        migrations.RunPython(criar, reverter),
    ]
