"""cron_expected_but_silent: a dead scheduler must flip the canary.

The suite's cron was down for six weeks (expired Railway token) while
every canary stayed green, because cron_silent_24h is advisory.
"""
from datetime import timedelta

import pytest
from django.utils import timezone

from keel.ops.canary import _runs_at_least_daily, build_canary_payload
from keel.scheduling.models import CommandRun, ScheduledJob


def _job(slug='j', cron='0 9 * * *', enabled=True, age_hours=48):
    return ScheduledJob.objects.create(
        slug=slug, name=slug, command=slug, cron_expression=cron,
        owner_product='keel', enabled=enabled,
        declared_at=timezone.now() - timedelta(hours=age_hours),
    )


@pytest.mark.parametrize('expr,expected', [
    ('0 9 * * *', True), ('*/15 * * * *', True), ('5 */6 * * *', True),
    ('0 14 * * 1', False), ('0 0 1 * *', False), ('', False), ('garbage', False),
])
def test_runs_at_least_daily(expr, expected):
    assert _runs_at_least_daily(expr) is expected


@pytest.mark.django_db
def test_no_jobs_is_quiet_not_unhealthy():
    p = build_canary_payload()
    assert p['flags']['cron_silent_24h'] is True
    assert p['flags']['cron_expected_but_silent'] is False


@pytest.mark.django_db
def test_daily_job_with_no_runs_is_unhealthy():
    _job()
    p = build_canary_payload()
    assert p['flags']['cron_expected_but_silent'] is True
    assert p['healthy'] is False


@pytest.mark.django_db
def test_recent_run_clears_it():
    job = _job()
    CommandRun.objects.create(job=job, status='success')
    assert build_canary_payload()['flags']['cron_expected_but_silent'] is False


@pytest.mark.django_db
@pytest.mark.parametrize('kwargs', [
    {'enabled': False}, {'cron': '0 14 * * 1'}, {'age_hours': 2},
])
def test_disabled_weekly_or_new_jobs_do_not_trip(kwargs):
    _job(**kwargs)
    assert build_canary_payload()['flags']['cron_expected_but_silent'] is False
