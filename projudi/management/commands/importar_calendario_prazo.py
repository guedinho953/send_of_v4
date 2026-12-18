"""Importa feriados, suspensões e configuração do calendário/prazo.

Uso:
    python manage.py importar_calendario_prazo --arquivo calendario_prazo.json
    python manage.py importar_calendario_prazo --arquivo calendario_prazo.json --tenant-id 1
    python manage.py importar_calendario_prazo --arquivo calendario_prazo.json --substituir
"""

import json
from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Tenant
from projudi.models import Court, Feriado, SuspensaoPrazo, Vara


def _data(valor):
    if not valor:
        return None
    try:
        return date.fromisoformat(str(valor)[:10])
    except (TypeError, ValueError):
        return None


class Command(BaseCommand):
    help = 'Importa Feriado e SuspensaoPrazo de um JSON exportado.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--arquivo', required=True,
            help='Arquivo JSON gerado por exportar_calendario_prazo.',
        )
        parser.add_argument(
            '--tenant-id', type=int, default=None,
            help='Importa tudo para este tenant, ignorando o tenant do arquivo.',
        )
        parser.add_argument(
            '--substituir', action='store_true',
            help='Apaga feriados/suspensões do tenant antes de importar.',
        )

    def handle(self, *args, **opts):
        caminho = Path(opts['arquivo']).expanduser()
        if not caminho.exists():
            raise CommandError(f'Arquivo não encontrado: {caminho}')
        try:
            dados = json.loads(caminho.read_text(encoding='utf-8'))
        except Exception as exc:
            raise CommandError(f'JSON inválido: {exc}') from exc

        if opts['tenant_id']:
            try:
                tenant_fixo = Tenant.objects.get(pk=opts['tenant_id'])
            except Tenant.DoesNotExist as exc:
                raise CommandError(
                    f'Tenant id={opts["tenant_id"]} não existe.'
                ) from exc
        else:
            tenant_fixo = None

        tenants = {t.name.strip(): t for t in Tenant.objects.all()}
        apenas_tenant = next(iter(tenants.values())) if len(tenants) == 1 else None
        desconhecidos = set()

        def resolver_tenant(nome):
            if tenant_fixo is not None:
                return tenant_fixo
            alvo = (nome or '').strip()
            if alvo and alvo in tenants:
                return tenants[alvo]
            if apenas_tenant is not None:
                return apenas_tenant
            desconhecidos.add(alvo or '(sem nome)')
            return None

        feriados = dados.get('feriados') or []
        suspensoes = dados.get('suspensoes') or []
        criados = atualizados = ignorados = 0

        with transaction.atomic():
            tenants_afetados = set()
            for item in feriados + suspensoes:
                t = resolver_tenant(item.get('tenant'))
                if t is not None:
                    tenants_afetados.add(t.id)
            if opts['substituir']:
                for tenant_id in tenants_afetados:
                    Feriado.objects.filter(tenant_id=tenant_id).delete()
                    SuspensaoPrazo.objects.filter(tenant_id=tenant_id).delete()

            for item in feriados:
                tenant = resolver_tenant(item.get('tenant'))
                if tenant is None:
                    ignorados += 1
                    continue
                tipo = item.get('tipo') or 'fixo'
                escopo = item.get('escopo') or 'nacional'
                data = _data(item.get('data'))
                mes = item.get('mes')
                dia = item.get('dia')
                court = Court.objects.filter(
                    tenant=tenant, code=item.get('court') or '').first()
                vara = Vara.objects.filter(
                    tenant=tenant, code=item.get('vara') or '').first()
                lookup = {
                    'tenant': tenant,
                    'tipo': tipo,
                    'nome': item.get('nome') or '',
                    'escopo': escopo,
                }
                if tipo == 'fixo':
                    lookup.update({'mes': mes, 'dia': dia})
                else:
                    lookup.update({'data': data})
                _, created = Feriado.objects.update_or_create(
                    **lookup,
                    defaults={
                        'data': data if tipo != 'fixo' else item.get('data') and data,
                        'mes': mes,
                        'dia': dia,
                        'court': court,
                        'vara': vara,
                        'observacao': item.get('observacao') or '',
                        'is_active': bool(item.get('is_active', True)),
                    },
                )
                if created:
                    criados += 1
                else:
                    atualizados += 1

            for item in suspensoes:
                tenant = resolver_tenant(item.get('tenant'))
                if tenant is None:
                    ignorados += 1
                    continue
                inicio = _data(item.get('data_inicio'))
                fim = _data(item.get('data_fim'))
                if not inicio or not fim:
                    ignorados += 1
                    continue
                court = Court.objects.filter(
                    tenant=tenant, code=item.get('court') or '').first()
                vara = Vara.objects.filter(
                    tenant=tenant, code=item.get('vara') or '').first()
                _, created = SuspensaoPrazo.objects.update_or_create(
                    tenant=tenant,
                    nome=item.get('nome') or '',
                    data_inicio=inicio,
                    data_fim=fim,
                    defaults={
                        'tipo': item.get('tipo') or 'ponto_facultativo',
                        'escopo': item.get('escopo') or 'nacional',
                        'court': court,
                        'vara': vara,
                        'observacao': item.get('observacao') or '',
                        'is_active': bool(item.get('is_active', True)),
                    },
                )
                if created:
                    criados += 1
                else:
                    atualizados += 1

        self.stdout.write(self.style.SUCCESS(
            f'Calendário/prazo importado: {criados} criado(s), '
            f'{atualizados} atualizado(s), {ignorados} ignorado(s).'
        ))
        if desconhecidos:
            self.stdout.write(self.style.WARNING(
                'Tenants não encontrados (use --tenant-id): '
                + ', '.join(sorted(desconhecidos))
            ))
