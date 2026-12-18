"""Exporta feriados, suspensões e configuração do calendário/prazo.

Uso:
    python manage.py exportar_calendario_prazo
    python manage.py exportar_calendario_prazo --saida calendario_prazo.json
    python manage.py exportar_calendario_prazo --tenant-id 1
"""

import json
from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand

from projudi.models import Feriado, SuspensaoPrazo


class Command(BaseCommand):
    help = 'Exporta Feriado e SuspensaoPrazo para um JSON portável.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--saida', default='calendario_prazo.json',
            help='Arquivo de saída (padrão: calendario_prazo.json).',
        )
        parser.add_argument(
            '--tenant-id', type=int, default=None,
            help='Exporta somente os registros deste tenant.',
        )

    def handle(self, *args, **opts):
        feriados = Feriado.objects.select_related(
            'tenant', 'court', 'vara').order_by(
                'tenant_id', 'tipo', 'nome', 'data', 'mes', 'dia')
        suspensoes = SuspensaoPrazo.objects.select_related(
            'tenant', 'court', 'vara').order_by(
                'tenant_id', 'data_inicio', 'data_fim', 'nome')
        if opts['tenant_id']:
            feriados = feriados.filter(tenant_id=opts['tenant_id'])
            suspensoes = suspensoes.filter(tenant_id=opts['tenant_id'])

        def iso(valor):
            return valor.isoformat() if valor else None

        dados = {
            'versao': 1,
            'exportado_em': date.today().isoformat(),
            'feriados': [
                {
                    'tenant': f.tenant.name if f.tenant else '',
                    'nome': f.nome,
                    'tipo': f.tipo,
                    'escopo': f.escopo,
                    'data': iso(f.data),
                    'mes': f.mes,
                    'dia': f.dia,
                    'court': f.court.code if f.court else '',
                    'vara': f.vara.code if f.vara else '',
                    'observacao': f.observacao,
                    'is_active': f.is_active,
                }
                for f in feriados
            ],
            'suspensoes': [
                {
                    'tenant': s.tenant.name if s.tenant else '',
                    'nome': s.nome,
                    'tipo': s.tipo,
                    'escopo': s.escopo,
                    'data_inicio': iso(s.data_inicio),
                    'data_fim': iso(s.data_fim),
                    'court': s.court.code if s.court else '',
                    'vara': s.vara.code if s.vara else '',
                    'observacao': s.observacao,
                    'is_active': s.is_active,
                }
                for s in suspensoes
            ],
        }

        destino = Path(opts['saida']).expanduser()
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(
            json.dumps(dados, ensure_ascii=False, indent=2),
            encoding='utf-8',
        )
        self.stdout.write(self.style.SUCCESS(
            f'Calendário/prazo exportado: {len(dados["feriados"])} '
            f'feriado(s), {len(dados["suspensoes"])} suspensão(ões) '
            f'→ {destino.resolve()}'
        ))
