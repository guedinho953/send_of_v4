"""Gera um HTML autônomo do calendário forense + contador de prazo.

O arquivo gerado funciona offline em qualquer navegador, sem Django,
Python ou instalação — útil para PC corporativo.

Uso:
    python manage.py exportar_calendario_prazo_offline
    python manage.py exportar_calendario_prazo_offline --tenant-id 1
    python manage.py exportar_calendario_prazo_offline --saida calendario.html
"""

import json
from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.template.loader import render_to_string

from accounts.models import Tenant
from projudi.feriados_nacionais import (
    FERIADOS_NACIONAIS_FIXOS, NOME_RECESSO, RECESSO_FIM,
    RECESSO_INICIO,
)
from projudi.models import Feriado, SuspensaoPrazo


class Command(BaseCommand):
    help = 'Gera HTML offline autônomo com calendário forense e contador de prazo.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--tenant-id', type=int, default=None,
            help='Tenant dos feriados/suspensões (padrão: primeiro tenant).',
        )
        parser.add_argument(
            '--saida', default='calendario_prazo_offline.html',
            help='Arquivo HTML de saída.',
        )

    def handle(self, *args, **opts):
        if opts['tenant_id']:
            tenant = Tenant.objects.filter(id=opts['tenant_id']).first()
            if tenant is None:
                raise CommandError(
                    f'Tenant id={opts["tenant_id"]} não existe.'
                )
        else:
            tenant = Tenant.objects.order_by('id').first()
        if tenant is None:
            raise CommandError('Nenhum tenant cadastrado.')

        # Fixos: os nacionais canônicos + os cadastrados no banco.
        fixos = {
            (mes, dia): nome
            for mes, dia, nome in FERIADOS_NACIONAIS_FIXOS
        }
        datas = {}
        for f in Feriado.objects.filter(
            tenant=tenant, is_active=True,
        ).order_by('tipo', 'nome'):
            if f.tipo == 'fixo' and f.mes and f.dia:
                fixos[(f.mes, f.dia)] = f.nome
            elif f.data:
                datas.setdefault(f.data.isoformat(), [])
                if f.nome not in datas[f.data.isoformat()]:
                    datas[f.data.isoformat()].append(f.nome)

        suspensoes = list(
            SuspensaoPrazo.objects.filter(
                tenant=tenant, is_active=True,
            ).order_by('data_inicio')
        )
        tem_recesso_db = any(s.tipo == 'recesso_local' for s in suspensoes)
        dados = {
            'tenant': tenant.name,
            'gerado_em': date.today().isoformat(),
            'fixos': [
                {'mes': mes, 'dia': dia, 'nome': nome}
                for (mes, dia), nome in sorted(fixos.items())
            ],
            'datas': [
                {'data': data, 'nome': ' / '.join(nomes)}
                for data, nomes in sorted(datas.items())
            ],
            'suspensoes': [
                {
                    'inicio': s.data_inicio.isoformat(),
                    'fim': s.data_fim.isoformat(),
                    'nome': s.nome,
                    'tipo': s.tipo,
                }
                for s in suspensoes
            ],
            'recesso': (
                None if tem_recesso_db else {
                    'inicio': list(RECESSO_INICIO),
                    'fim': list(RECESSO_FIM),
                    'nome': NOME_RECESSO,
                }
            ),
        }
        dados_json = json.dumps(dados, ensure_ascii=False).replace('</', '<\\/')
        titulo = (
            f'{tenant.name} — calendário e contador offline '
            f'(gerado em {date.today().strftime("%d/%m/%Y")})'
        )
        html = render_to_string(
            'projudi/calendario_prazo_offline.html',
            {'dados_json': dados_json, 'titulo': titulo},
        )
        with open(opts['saida'], 'w', encoding='utf-8') as fh:
            fh.write(html)
        self.stdout.write(self.style.SUCCESS(
            f'HTML offline gerado ({len(dados["fixos"])} fixos, '
            f'{len(dados["datas"])} datas, {len(dados["suspensoes"])} '
            f'suspensões): {opts["saida"]}'
        ))
