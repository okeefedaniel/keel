"""``expected_when`` keeps library-shipped jobs off deployments where they
have nothing to do, so the canary's ``cron_expected_but_silent`` flag does
not trip on a job nobody should be scheduling."""
import pytest
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from keel.scheduling.models import CommandRun, ScheduledJob
from keel.scheduling.registry import ScheduledJobSpec, job_registry

pytestmark = pytest.mark.django_db


def _spec(slug, expected_when=None):
    return ScheduledJobSpec(
        slug=slug, name=slug, command='x', cron_expression='0 4 * * *',
        owner_product='keel', expected_when=expected_when,
    )


def test_predicate_defaults_and_fails_open():
    assert _spec('a').is_expected_here() is True
    assert _spec('b', lambda: False).is_expected_here() is False

    def boom():
        raise RuntimeError('broken check')
    assert _spec('c', boom).is_expected_here() is True


def test_sync_skips_job_not_expected_here():
    job_registry.register(_spec('ew-not-here', lambda: False))
    job_registry.register(_spec('ew-here', lambda: True))
    call_command('sync_scheduled_jobs', verbosity=0)
    assert ScheduledJob.objects.filter(slug='ew-here').exists()
    assert not ScheduledJob.objects.filter(slug='ew-not-here').exists()


def test_sync_removes_stale_row_without_history_and_keeps_one_with_runs():
    for slug in ('ew-stale', 'ew-ran'):
        job_registry.register(_spec(slug, lambda: False))
        ScheduledJob.objects.create(
            slug=slug, name=slug, command='x', cron_expression='0 4 * * *',
            owner_product='keel',
        )
    CommandRun.objects.create(
        job=ScheduledJob.objects.get(slug='ew-ran'),
        started_at=timezone.now(), status='success',
    )
    call_command('sync_scheduled_jobs', verbosity=0)
    assert not ScheduledJob.objects.filter(slug='ew-stale').exists()
    assert ScheduledJob.objects.filter(slug='ew-ran').exists()


def test_dry_run_removes_nothing():
    job_registry.register(_spec('ew-dry', lambda: False))
    ScheduledJob.objects.create(
        slug='ew-dry', name='d', command='x', cron_expression='0 4 * * *',
        owner_product='keel',
    )
    call_command('sync_scheduled_jobs', dry_run=True, verbosity=0)
    assert ScheduledJob.objects.filter(slug='ew-dry').exists()


def test_keel_shipped_jobs_are_scoped():
    call_command('sync_scheduled_jobs', verbosity=0)  # imports the modules
    reconcile = job_registry.get('keel-reconcile-org-product-access')
    retry = job_registry.get('keel-mentions-retry-failed-deliveries')

    with override_settings(KEEL_PRODUCT_CODE='keel'):
        assert reconcile.is_expected_here() is True
    with override_settings(KEEL_PRODUCT_CODE='purser'):
        assert reconcile.is_expected_here() is False

    with override_settings(BEACON_INTAKE_URL='', BEACON_INTAKE_API_KEY=''):
        assert retry.is_expected_here() is False
    with override_settings(BEACON_INTAKE_URL='https://b.example', BEACON_INTAKE_API_KEY='k'):
        assert retry.is_expected_here() is True
