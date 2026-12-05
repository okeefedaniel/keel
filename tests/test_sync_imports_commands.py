"""sync_scheduled_jobs must discover jobs without AppConfig pre-imports.

``@scheduled_job`` registers at import time and Django imports a command
module only when that command runs, so the sync has to import them itself.
(Asserts on ``sys.modules`` rather than the registry: other tests clear the
registry, and an already-imported module does not re-register.)
"""
import sys

import pytest
from django.core.management import call_command

from keel.scheduling.management.commands.sync_scheduled_jobs import import_all_command_modules

DECLARING_MODULES = (
    'keel.accounts.management.commands.reconcile_org_product_access',
    'keel.mentions.management.commands.retry_failed_mention_deliveries',
)


def test_import_all_command_modules_loads_declaring_modules():
    import_all_command_modules()
    for mod in DECLARING_MODULES:
        assert mod in sys.modules


@pytest.mark.django_db
def test_sync_command_runs_clean():
    call_command('sync_scheduled_jobs')
