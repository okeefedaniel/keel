"""Create (or show) the public OAuth client an MCP host uses to reach a
DockLabs MCP server.

    python manage.py register_mcp_client
    python manage.py register_mcp_client --name "Claude (Helm MCP)" \\
        --redirect-uri https://claude.ai/api/mcp/auth_callback

Idempotent by ``--name``: re-running prints the existing client ID and
reconciles the redirect URIs. The client is PUBLIC (PKCE, no secret) and
does NOT skip the consent screen -- unlike the suite's own first-party
product clients, this one acts for a third-party application.
"""
from django.core.management.base import BaseCommand

DEFAULT_NAME = 'Claude (Helm MCP)'
# Claude's hosted apps (web, desktop, mobile) all use the first URL; the
# claude.com variant is allow-listed because Anthropic has said the
# callback may move there.
DEFAULT_REDIRECT_URIS = [
    'https://claude.ai/api/mcp/auth_callback',
    'https://claude.com/api/mcp/auth_callback',
]


class Command(BaseCommand):
    help = 'Create or show the public OAuth client for an MCP host (e.g. Claude).'

    def add_arguments(self, parser):
        parser.add_argument('--name', default=DEFAULT_NAME)
        parser.add_argument(
            '--redirect-uri', action='append', dest='redirect_uris',
            help='Repeatable. Defaults to the Claude callback URLs.',
        )

    def handle(self, *args, **opts):
        from oauth2_provider.generators import generate_client_id
        from oauth2_provider.models import Application

        redirect_uris = ' '.join(opts['redirect_uris'] or DEFAULT_REDIRECT_URIS)
        app = Application.objects.filter(name=opts['name']).first()
        if app is None:
            app = Application(
                name=opts['name'],
                client_id=generate_client_id(),
                client_secret='',
                client_type=Application.CLIENT_PUBLIC,
                authorization_grant_type=Application.GRANT_AUTHORIZATION_CODE,
                algorithm=Application.RS256_ALGORITHM,
                skip_authorization=False,
                redirect_uris=redirect_uris,
            )
            app.save()
            self.stdout.write(self.style.SUCCESS(f'Created "{app.name}".'))
        else:
            if app.client_type != Application.CLIENT_PUBLIC:
                self.stderr.write(self.style.ERROR(
                    f'"{app.name}" exists but is not a public client; refusing to touch it.'
                ))
                return
            if app.redirect_uris != redirect_uris or app.skip_authorization:
                app.redirect_uris = redirect_uris
                app.skip_authorization = False
                app.save(update_fields=['redirect_uris', 'skip_authorization'])
                self.stdout.write(f'Updated "{app.name}".')
            else:
                self.stdout.write(f'"{app.name}" already exists.')
        self.stdout.write(f'client_id: {app.client_id}')
        self.stdout.write('client_secret: (none -- public client, leave blank)')
