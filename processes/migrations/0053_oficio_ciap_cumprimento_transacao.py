from django.db import migrations


NOME = 'Ofício CIAP — Solicitação de Informações sobre Cumprimento'

HTML = """
<div style="font-family:'Times New Roman',serif; font-size:12pt; max-width:750px; margin:0 auto;">
  <div style="text-align:center; margin-bottom:6px;">
    <div style="font-size:11pt; font-weight:bold; text-transform:uppercase;">Poder Judiciário do Estado da Bahia</div>
    <div style="font-size:11pt; font-weight:bold;">Tribunal de Justiça do Estado da Bahia</div>
    <div style="font-size:10pt; font-weight:bold;">2ª Vara do Sistema dos Juizados Especiais</div>
    <div style="font-size:10pt; font-weight:bold;">Paulo Afonso</div>
  </div>

  <hr style="border:0.5px solid #000; margin:4px 0;">

  <div style="font-size:9pt; text-align:center; margin:2px 0; line-height:1.2;">
    Rua das Caraibeiras, 420, Quadra 04 - 1º Andar, General Dutra - PAULO AFONSO<br>
    <strong>pafonso-2vsj@tjba.jus.br</strong> | Funcionamento: 13:00 às 19:00 | Tel.: (75)3281-8372
  </div>

  <hr style="border:0.5px solid #000; margin:4px 0;">

  <div style="text-align:right; font-size:10pt; font-family:'Courier New',monospace; margin:8px 0;">
    <strong>Ofício nº {{ numero_documento }} - SEC</strong>
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:4px 0;">
    <strong>Ref. ao Proc. nº {{ processo }}</strong>
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:12px 0; text-align:left; line-height:1.4;">
    Ao(À) Coordenador(a) da Central Integrada de Alternativas Penais - CIAP<br>
    E-mail: <strong>ciap.pauloafonso@seap.ba.gov.br</strong>
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:16px 0; text-align:justify; text-indent:80px;">
    Senhor(a) Coordenador(a),
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:12px 0; text-align:justify; text-indent:80px; line-height:1.4;">
    De ordem do Excelentíssimo Senhor Juiz de Direito da 2ª Vara do Sistema dos Juizados Especiais da Comarca de Paulo Afonso, <strong>Dr. {{ despacho_autor|default:"MARTINHO FERRAZ DA NOBREGA JUNIOR" }}</strong>, solicitamos, no prazo de 5 (cinco) dias, informações acerca do efetivo cumprimento da transação penal pelo(a) beneficiário(a) Sr.(a) <strong>{{ parte.nome }}</strong>{% if parte.rg or parte.cpf_cnpj %}, portador(a) de {% if parte.rg %}RG nº <strong>{{ parte.rg }}</strong>{% endif %}{% if parte.rg and parte.cpf_cnpj %} e {% endif %}{% if parte.cpf_cnpj %}CPF nº <strong>{{ parte.cpf_cnpj }}</strong>{% endif %}{% endif %}{% if parte.nome_pai or parte.nome_mae %}, filho(a) de {% if parte.nome_pai %}<strong>{{ parte.nome_pai }}</strong>{% endif %}{% if parte.nome_pai and parte.nome_mae %} e {% endif %}{% if parte.nome_mae %}<strong>{{ parte.nome_mae }}</strong>{% endif %}{% endif %}.
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:24px 0 6px; text-align:left;">
    Atenciosamente,
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:24px 0 6px; text-align:center;">
    <strong>{{ assinante_nome }}</strong><br>
    <strong>{{ assinante_cargo }}</strong>
  </div>

  <div style="font-size:7pt; font-family:'Courier New',monospace; text-align:center; margin:2px 0;">
    Documento assinado eletronicamente
  </div>

  <div style="font-size:7pt; font-family:'Courier New',monospace; margin:10px 0 0; text-align:justify; line-height:1.2;">
    <sup>1</sup> Documento assinado eletronicamente conforme arts. 1º e 2º da Lei nº. 11.419/06, que dispõe sobre a informatização do processo digital. O documento pode ser acessado no endereço eletrônico https://projudi.tjba.jus.br/projudi sob o número acima epigrafado.
  </div>

  <div style="font-size:7pt; font-family:'Courier New',monospace; text-align:right; margin-top:2px;">
    {{ processo }}
  </div>

  <div style="border:1px solid #000; padding:8px; margin-top:18px; font-size:9pt; font-family:'Courier New',monospace; line-height:1.5;">
    <strong>DESTINATÁRIO:</strong><br>
    CENTRAL INTEGRADA DE ALTERNATIVAS PENAIS PAULO AFONSO<br>
    Avenida Apolônio Sales, 1059, SL 207 Gráfica dos Padres<br>
    BAIRRO: CENTRO<br>
    48.601-195 - PAULO AFONSO/BA
  </div>
</div>
"""


def criar(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    DocumentTemplate.objects.update_or_create(
        name=NOME,
        defaults={
            'template_type': 'oficio',
            'description': (
                'Modalidade CIAP — solicitação de informações sobre o '
                'efetivo cumprimento da transação penal pelo beneficiário.'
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
        ('processes', '0052_embargos_parte_embargante'),
    ]

    operations = [
        migrations.RunPython(criar, reverter),
    ]
