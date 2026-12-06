"""Sync the in-code @scheduled_job declarations into the ScheduledJob table.

Idempotent. Run this on every deploy (e.g., from startup.py) so the
admin dashboard stays in sync with what's declared in code. Admin-edited
fields (``enabled``, ``notes``) are preserved across runs — only
declaration-owned fields (name, command, cron_expression, owner_product,
description, timeout_minutes) are overwritten.

Reports:
- Created: new jobs that weren't in the DB.
- Updated: existing jobs whose declaration changed.
- Orphaned: DB rows whose decorator was removed from code.

Orphans are flagged in the report and on the dashboard but not deleted —
admins decide whether to clean them up. (A removed cron is rarely
intentional; better to surface it than silently lose history.)
"""
import importlib
import logging

from django.core.management import get_commands
from django.core.management.base import BaseCommand
from django.utils import timezone

from keel.scheduling.models import ScheduledJob
from keel.scheduling.registry import job_registry


logger = logging.getLogger(__name__)


def import_all_command_modules():
    """Import every installed management command module.

    ``@scheduled_job`` registers at import time, and Django only imports
    a command module when that command runs. Without this, the registry
    is empty at sync time unless a product pre-imports its commands in
    ``AppConfig.ready()`` — only Helm and Lookout did, so every other
    product synced zero jobs, wrote no CommandRun rows, and showed an
    empty /scheduling/ page.
    """
    for name, app in get_commands().items():
        app_name = app if isinstance(app, str) else type(app).__module__.rsplit('.management', 1)[0]
        if app_name.startswith('django.'):
            continue
        try:
            importlib.import_module(f'{app_name}.management.commands.{name}')
        except Exception:
            logger.warning('sync_scheduled_jobs: could not import command %s.%s', app_name, name, exc_info=True)


class Command(BaseCommand):
    help = 'Sync @scheduled_job declarations into the ScheduledJob table.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run', action='store_true',
            help='Print what would change without writing to the DB.',
        )

    def handle(self, *args, **opts):
        dry = opts['dry_run']
        import_all_command_modules()
        all_specs = job_registry.all()
        # A spec with ``expected_when`` returning False has nothing to do
        # on this deployment: don't list it, don't expect it to run.
        specs = [s for s in all_specs if s.is_expected_here()]
        not_expected = [s for s in all_specs if not s.is_expected_here()]
        existing = {j.slug: j for j in ScheduledJob.objects.all()}

        # Stale rows for not-expected jobs (synced before the predicate
        # existed, or before a peer was unconfigured). Remove them unless
        # they carry run history — CommandRun cascades, and a job that
        # has actually run here is worth a human look.
        removed = []
        kept_with_history = []
        for spec in not_expected:
            row = existing.get(spec.slug)
            if row is None:
                continue
            if row.runs.exists():
                kept_with_history.append(spec.slug)
            else:
                if not dry:
                    row.delete()
                removed.append(spec.slug)

        created = []
        updated = []
        unchanged = []

        for spec in specs:
            row = existing.get(spec.slug)
            decl_fields = {
                'name': spec.name,
                'command': spec.command,
                'cron_expression': spec.cron_expression,
                'owner_product': spec.owner_product,
                'description': spec.description,
                'timeout_minutes': spec.timeout_minutes,
            }
            if row is None:
                if not dry:
                    ScheduledJob.objects.create(
                        slug=spec.slug,
                        notes=spec.notes,  # initial notes from spec
                        declared_at=timezone.now(),
                        **decl_fields,
                    )
                created.append(spec.slug)
                continue
            # Compute diff vs DB.
            changed = {f: v for f, v in decl_fields.items() if getattr(row, f) != v}
            if changed:
                if not dry:
                    for f, v in changed.items():
                        setattr(row, f, v)
                    row.save(update_fields=list(changed.keys()) + ['updated_at'])
                updated.append((spec.slug, list(changed.keys())))
            else:
                unchanged.append(spec.slug)

        # Orphaned: in DB but no longer declared.
        declared_slugs = {s.slug for s in all_specs}
        orphaned = [slug for slug in existing if slug not in declared_slugs]

        # Report.
        if created:
            self.stdout.write(self.style.SUCCESS(
                f'Created {len(created)} new jobs:'
            ))
            for slug in created:
                self.stdout.write(f'  + {slug}')
        if updated:
            self.stdout.write(self.style.WARNING(
                f'Updated {len(updated)} jobs:'
            ))
            for slug, fields in updated:
                self.stdout.write(f'  ~ {slug} ({", ".join(fields)})')
        if unchanged:
            self.stdout.write(
                f'Unchanged: {len(unchanged)} job(s) already in sync.'
            )
        if removed:
            self.stdout.write(self.style.WARNING(
                f'Removed {len(removed)} job(s) not expected on this deployment:'
            ))
            for slug in removed:
                self.stdout.write(f'  - {slug}')
        if kept_with_history:
            self.stdout.write(self.style.WARNING(
                f'Not expected here but kept (has run history): '
                f'{", ".join(kept_with_history)}'
            ))
        if orphaned:
            self.stdout.write(self.style.ERROR(
                f'Orphaned (in DB but no longer declared): {len(orphaned)}'
            ))
            for slug in orphaned:
                self.stdout.write(f'  ! {slug}')
            self.stdout.write(self.style.WARNING(
                'Orphaned jobs are NOT deleted automatically — '
                'review and clean up manually if intentional.'
            ))
        if dry:
            self.stdout.write(self.style.WARNING('(dry-run — no changes written)'))
