"""Importa RAGs, modelos e bens exportados por exportar_dados_rag.

Uso:
    python manage.py importar_dados_rag --arquivo E:\\dados_rag.json
    python manage.py importar_dados_rag --arquivo ... --dry-run
"""
import json

from django.core.management.base import BaseCommand
from django.db import transaction

from base.utils import normalize_process_number
from processes.models import DocumentTemplate, Process, RAGExample
from projudi.models import BensEventoAdjudicacao


class Command(BaseCommand):
    help = 'Importa RAGs, modelos e bens de adjudicação de um JSON.'

    def add_arguments(self, parser):
        parser.add_argument('--arquivo', required=True)
        parser.add_argument('--tenant-id', type=int, default=1)
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **options):
        with open(options['arquivo'], encoding='utf-8') as f:
            payload = json.load(f)

        tenant_id = options['tenant_id']
        dry = options['dry_run']

        templates = payload.get('templates') or []
        rags = payload.get('rags') or []
        bens = payload.get('bens_eventos') or []

        self.stdout.write(
            f'Importando modelos={len(templates)}, RAGs={len(rags)}, '
            f'bens={len(bens)} (tenant={tenant_id})')

        if dry:
            for t in templates[:5]:
                self.stdout.write(f'  modelo: {t.get("name")}')
            for r in rags[:5]:
                self.stdout.write(
                    f'  RAG: {r.get("processo")} — '
                    f'{r.get("despacho_ato")}')
            self.stdout.write(self.style.WARNING(
                'DRY-RUN: nada foi gravado.'))
            return

        with transaction.atomic():
            from accounts.models import Tenant

            Tenant.objects.get_or_create(
                id=tenant_id,
                defaults={
                    'name': f'Send of v4 (tenant {tenant_id})',
                    'cnpj': f'{tenant_id:014d}',
                    'role': 'cartorio',
                },
            )

            templates_por_nome = {}
            for dados in templates:
                nome = (dados.get('name') or '').strip()
                if not nome:
                    continue
                tpl, _ = DocumentTemplate.objects.update_or_create(
                    name=nome,
                    defaults={
                        'template_type': dados.get(
                            'template_type') or 'outro',
                        'description': dados.get('description') or '',
                        'html_template': dados.get('html_template') or '',
                        'active': bool(dados.get('active', True)),
                    },
                )
                templates_por_nome[nome] = tpl

            importados_rag = 0
            for dados in rags:
                numero = (dados.pop('processo', '') or '').strip()
                import_key = (dados.pop('import_key', '') or '').strip()
                nomes_tpl = dados.pop('suggested_templates', []) or []
                if not numero:
                    continue
                proc, _ = Process.objects.get_or_create(
                    number=numero,
                    defaults={
                        'number_normalized': normalize_process_number(
                            numero),
                        'tenant_id': tenant_id,
                    },
                )
                if not proc.number_normalized:
                    proc.number_normalized = normalize_process_number(
                        numero)
                    proc.save(update_fields=['number_normalized'])

                rag = None
                if import_key:
                    rag = RAGExample.objects.filter(
                        import_key=import_key).first()

                # JSON antigo/sem chave: tenta achar pelo conteúdo.
                if rag is None and not import_key:
                    candidatos = list(RAGExample.objects.filter(
                        process=proc,
                        despacho_ato=dados.get('despacho_ato') or '',
                        despacho_data=dados.get('despacho_data') or '',
                    ))
                    for cand in candidatos:
                        if (
                            (cand.despacho_observacao or '')
                            == (dados.get('despacho_observacao') or '')
                            and cand.sequencia_cumprimento
                            == dados.get('sequencia_cumprimento')
                            and cand.cumprimentos
                            == dados.get('cumprimentos')
                        ):
                            rag = cand
                            break

                if rag is None:
                    rag = RAGExample(
                        process=proc,
                        tenant_id=tenant_id,
                    )
                for campo, valor in dados.items():
                    setattr(rag, campo, valor)
                if import_key:
                    rag.import_key = import_key
                rag.tenant_id = tenant_id
                rag.save()
                tpls = [
                    templates_por_nome[n]
                    for n in nomes_tpl
                    if n in templates_por_nome
                ]
                if tpls:
                    rag.suggested_templates.set(tpls)
                importados_rag += 1

            from accounts.models import User

            user = User.objects.filter(tenant_id=tenant_id).first()
            importados_bens = 0
            for dados in bens:
                processo = (dados.get('processo') or '').strip()
                evento = str(dados.get('evento') or '').strip()
                if not processo or not evento:
                    continue
                BensEventoAdjudicacao.objects.update_or_create(
                    processo=processo,
                    evento=evento,
                    pagina=int(dados.get('pagina') or 1),
                    defaults={
                        'bens_texto': dados.get('bens_texto') or '',
                        'valor_total': dados.get('valor_total') or '',
                        'valor_extenso': dados.get('valor_extenso') or '',
                        'user': user,
                    },
                )
                importados_bens += 1

        self.stdout.write(self.style.SUCCESS(
            f'✅ Importados: {len(templates_por_nome)} modelos, '
            f'{importados_rag} RAGs, {importados_bens} bens.'))
