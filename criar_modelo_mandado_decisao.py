"""Cria/atualiza o MODELO DE MANDADO a partir da decisão.

Layout definido pelo Ivan (30/11/2026):
  - cabeçalho do Juizado em cima;
  - título MANDADO / processo;
  - linha "De ordem do Exmo. Sr. Dr. ...";
  - corpo = cópia da decisão/despacho;
  - endereço do destinatário embaixo;
  - assinatura do servidor.

Placeholders usados:
  {{ processo }}, {{ decisao }} (ou {{ despacho_observacao }}),
  {{ despacho_autor }}, {{ parte.nome }}, {{ parte.endereco }},
  {{ parte.telefone }}, {{ parte.email }},
  {{ servidor_nome }}, {{ servidor_cargo }}, {{ data }}.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ['DJANGO_SETTINGS_MODULE'] = 'core.settings'
os.environ['DJANGO_ALLOW_ASYNC_UNSAFE'] = 'true'

import django  # noqa: E402

django.setup()

from processes.models import DocumentTemplate  # noqa: E402

NOME = 'Mandado — cópia da decisão (cabeçalho + endereço + assinatura)'

HTML = """
<div style="font-family:'Times New Roman',serif; font-size:12pt; max-width:750px; margin:0 auto; color:#111;">

  <div style="text-align:center; line-height:1.35; margin-bottom:8px;">
    {% if logo_data_uri %}
      <div style="margin-bottom:2px;">
        <img src="{{ logo_data_uri }}" alt="TJBA" style="height:72px;">
      </div>
    {% endif %}
    <div style="font-size:11pt; font-weight:bold;">PODER JUDICIÁRIO DO ESTADO DA BAHIA</div>
    <div style="font-size:11pt; font-weight:bold;">TRIBUNAL DE JUSTIÇA DO ESTADO DA BAHIA</div>
    <div style="font-size:10pt; font-weight:bold;">
      {{ vara_nome|default:"2ª VARA DO SISTEMA DOS JUIZADOS ESPECIAIS" }}
    </div>
    <div style="font-size:10pt; font-weight:bold;">
      {{ comarca|default:"PAULO AFONSO" }}
    </div>
    <div style="font-size:9pt; margin-top:4px;">
      {{ vara_endereco|default:"Rua das Caraibeiras, 420, Quadra 04 - 1º Andar, General Dultra - Paulo Afonso/BA" }}
    </div>
    <div style="font-size:9pt;">
      {{ vara_contato|default:"pafonso-2vsj@tjba.jus.br | Tel.: (75) 3281-8372" }}
    </div>
  </div>

  <hr style="border:0.5px solid #000; margin:8px 0 12px;">

  <div style="text-align:center; font-size:14pt; font-weight:bold; letter-spacing:1px; margin:12px 0;">
    {{ titulo_documento|default:"MANDADO" }}
  </div>

  <div style="text-align:center; font-size:11pt; margin-bottom:16px;">
    <strong>Processo nº {{ processo }}</strong>
  </div>

  <div style="font-size:11pt; margin:16px 0 10px; text-align:justify;">
    <strong>De ordem do Exmo. Sr. Dr. {{ despacho_autor|default:"Juiz de Direito" }}</strong>
  </div>

  <div style="font-size:11pt; line-height:1.5; text-align:justify; text-indent:40px;">
    {% if decisao %}{{ decisao|safe }}{% else %}{{ despacho_observacao|safe }}{% endif %}
  </div>

  {% if documentos %}
  <div style="font-size:10pt; font-weight:bold; text-transform:uppercase; margin:20px 0 8px;">
    Documento(s) integrante(s)
  </div>
  {% for d in documentos %}
    <div style="font-size:10pt; font-weight:bold; margin:12px 0 4px;">
      {{ d.titulo }}
    </div>
    <div style="font-size:10pt; line-height:1.45; text-align:justify;">
      {{ d.texto|linebreaksbr }}
    </div>
  {% endfor %}
  {% endif %}

  <div style="font-size:10pt; line-height:1.45; margin-top:24px; text-align:left;">
    <strong>Destinatário(a):</strong> {{ parte.nome }}<br>
    {% if parte.endereco %}{{ parte.endereco|safe }}<br>{% endif %}
    {% if parte.telefone %}Tel.: {{ parte.telefone }}<br>{% endif %}
    {% if parte.email %}E-mail: {{ parte.email }}{% endif %}
  </div>

  <div style="font-size:11pt; margin-top:36px; text-align:center;">
    {% firstof data despacho_data %}<br><br>
    __________________________________________<br>
    <strong>{{ servidor_nome|default:"Servidor(a) do Cartório" }}</strong><br>
    {{ servidor_cargo|default:"Servidor(a) de Secretaria" }}
  </div>

</div>
"""


def main():
    tpl, created = DocumentTemplate.objects.update_or_create(
        name=NOME,
        defaults={
            'template_type': 'mandado',
            'description': (
                'Mandado com cabeçalho, cópia da decisão, endereço do '
                'destinatário e assinatura do servidor.'
            ),
            'html_template': HTML,
            'active': True,
        },
    )
    acao = 'criado' if created else 'atualizado'
    print(f'   ✅ Modelo de mandado #{tpl.id} {acao}: {tpl.name}')


if __name__ == '__main__':
    main()
