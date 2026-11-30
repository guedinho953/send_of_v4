"""Exporta RAGs, modelos de documento e cache de bens para JSON.

Uso:
    python manage.py exportar_dados_rag --saida E:\\dados_rag.json
"""
import json
from datetime import datetime

from django.core.management.base import BaseCommand

from processes.models import DocumentTemplate, RAGExample
from projudi.models import BensEventoAdjudicacao


class Command(BaseCommand):
    help = 'Exporta RAGs, modelos e bens de adjudicação para JSON.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--saida', default='dados_rag_export.json',
            help='Arquivo JSON de saída.')
        parser.add_argument(
            '--tenant-id', type=int, default=None,
            help='Filtra por tenant (opcional).')

    def handle(self, *args, **options):
        tenant_id = options.get('tenant_id')
        templates_qs = DocumentTemplate.objects.all()
        rags_qs = RAGExample.objects.select_related('process')
        bens_qs = BensEventoAdjudicacao.objects.all()
        if tenant_id:
            rags_qs = rags_qs.filter(tenant_id=tenant_id)
            bens_qs = bens_qs.filter(user__tenant_id=tenant_id)

        templates = []
        for t in templates_qs.order_by('name'):
            templates.append({
                'name': t.name,
                'template_type': t.template_type,
                'description': t.description,
                'html_template': t.html_template,
                'active': t.active,
            })

        rags = []
        ign = {'id', 'process', 'tenant', 'created_at', 'updated_at'}
        for r in rags_qs.order_by('id'):
            dados = {}
            for field in r._meta.fields:
                if field.name in ign:
                    continue
                dados[field.name] = getattr(r, field.name)
            dados['processo'] = (
                r.process.number if r.process_id else '')
            dados['import_key'] = (
                r.import_key or f'send_of_v4:{r.id}')
            dados['suggested_templates'] = list(
                r.suggested_templates.values_list('name', flat=True))
            rags.append(dados)

        bens = []
        ign_b = {'id', 'user', 'created_at', 'updated_at'}
        for b in bens_qs.order_by('id'):
            dados = {}
            for field in b._meta.fields:
                if field.name in ign_b:
                    continue
                dados[field.name] = getattr(b, field.name)
            bens.append(dados)

        payload = {
            'exported_at': datetime.now().isoformat(timespec='seconds'),
            'templates': templates,
            'rags': rags,
            'bens_eventos': bens,
        }
        saida = options['saida']
        with open(saida, 'w', encoding='utf-8') as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

        self.stdout.write(self.style.SUCCESS(
            f'✅ Exportado: {saida}'))
        self.stdout.write(
            f'   Modelos: {len(templates)} | RAGs: {len(rags)} | '
            f'Bens: {len(bens)}')
