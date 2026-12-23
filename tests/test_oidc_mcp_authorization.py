"""Keel as the authorization server for an MCP resource server (Helm).

Contract:
- RFC 8414 + OIDC discovery are served at the ORIGIN ROOT with an issuer
  that matches, advertise the ``none`` token-endpoint auth method (public
  clients) and S256 only.
- A public PKCE client that sends ``resource`` gets a token whose
  introspection carries ``aud`` (RFC 8707), ``scope`` and ``sub``.
- A token issued without ``resource`` has no ``aud`` -- a resource server
  that requires its own audience rejects it.
- ``register_mcp_client`` is idempotent and creates a public, consent-
  showing client.
"""
import base64
import hashlib
from urllib.parse import parse_qs, urlparse

import pytest
from django.core.management import call_command

from keel.accounts.models import KeelUser

REDIRECT = 'https://claude.ai/api/mcp/auth_callback'
RESOURCE = 'https://helm.docklabs.ai/mcp'
VERIFIER = 'v' * 64
CHALLENGE = base64.urlsafe_b64encode(
    hashlib.sha256(VERIFIER.encode()).digest()
).rstrip(b'=').decode()


@pytest.fixture(autouse=True)
def _plain_static(settings):
    # The consent page renders the auth layout; the manifest storage has
    # no manifest under test.
    # Re-assert the urlconf: other test modules swap ROOT_URLCONF and the
    # resolver cache can outlive them (setting it clears the caches).
    settings.ROOT_URLCONF = 'keel_site.urls'
    settings.STORAGES = {
        **settings.STORAGES,
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    }


@pytest.fixture
def user(db):
    return KeelUser.objects.create_user(username='mcpuser', email='mcp@example.com', password='x')


@pytest.fixture
def public_app(db):
    call_command('register_mcp_client')
    from oauth2_provider.models import Application
    return Application.objects.get(name='Claude (Helm MCP)')


@pytest.fixture
def rs_app(db):
    from oauth2_provider.models import Application
    return Application.objects.create(
        name='helm', client_id='helm-id', client_secret='helm-secret',
        client_type=Application.CLIENT_CONFIDENTIAL,
        authorization_grant_type=Application.GRANT_AUTHORIZATION_CODE,
        redirect_uris='https://helm.example.com/cb/',
    )


def _basic(cid='helm-id', secret='helm-secret'):
    return 'Basic ' + base64.b64encode(f'{cid}:{secret}'.encode()).decode()


def _token(client, user, app, resource=RESOURCE, scope='helm.tasks'):
    client.force_login(user)
    params = {
        'response_type': 'code', 'client_id': app.client_id,
        'redirect_uri': REDIRECT, 'scope': scope, 'state': 's',
        'code_challenge': CHALLENGE, 'code_challenge_method': 'S256',
    }
    if resource:
        params['resource'] = resource
    page = client.get('/oauth/authorize/', params)
    assert page.status_code == 200, page  # consent screen, not auto-approve
    assert b'Read and complete your Helm tasks' in page.content
    form = dict(params, allow='Authorize')
    resp = client.post('/oauth/authorize/?' + '&'.join(f'{k}={v}' for k, v in params.items()), form)
    assert resp.status_code == 302, resp.content
    code = parse_qs(urlparse(resp['Location']).query)['code'][0]
    body = {
        'grant_type': 'authorization_code', 'code': code,
        'redirect_uri': REDIRECT, 'client_id': app.client_id,
        'code_verifier': VERIFIER,
    }
    if resource:
        body['resource'] = resource
    tok = client.post('/oauth/token/', body)
    assert tok.status_code == 200, tok.content
    return tok.json()


@pytest.mark.django_db
@pytest.mark.parametrize('path', [
    '/.well-known/oauth-authorization-server',
    '/.well-known/openid-configuration',
])
def test_root_metadata(client, path):
    data = client.get(path).json()
    assert data['issuer'] == 'https://keel.docklabs.ai'
    assert data['authorization_endpoint'].endswith('/oauth/authorize/')
    assert data['token_endpoint'].endswith('/oauth/token/')
    assert 'none' in data['token_endpoint_auth_methods_supported']
    assert data['code_challenge_methods_supported'] == ['S256']
    assert 'helm.tasks' in data['scopes_supported']


@pytest.mark.django_db
def test_resource_bound_token_introspects_with_aud_and_sub(client, user, public_app, rs_app):
    tok = _token(client, user, public_app)
    assert tok.get('refresh_token')
    resp = client.post('/oauth/introspect/', {'token': tok['access_token']},
                       HTTP_AUTHORIZATION=_basic())
    data = resp.json()
    assert data['active'] is True
    assert data['aud'] == [RESOURCE]
    assert data['sub'] == str(user.pk)
    assert 'helm.tasks' in data['scope'].split()
    assert data['client_id'] == public_app.client_id


@pytest.mark.django_db
def test_token_without_resource_has_no_aud(client, user, public_app, rs_app):
    tok = _token(client, user, public_app, resource=None)
    data = client.post('/oauth/introspect/', {'token': tok['access_token']},
                       HTTP_AUTHORIZATION=_basic()).json()
    assert data['active'] is True
    assert 'aud' not in data


@pytest.mark.django_db
def test_introspect_requires_client_auth_and_hides_unknown(client, rs_app):
    assert client.post('/oauth/introspect/', {'token': 'nope'}).status_code in (401, 403)
    data = client.post('/oauth/introspect/', {'token': 'nope'},
                       HTTP_AUTHORIZATION=_basic()).json()
    assert data == {'active': False}


@pytest.mark.django_db
def test_plain_pkce_issues_no_code(client, user, public_app):
    client.force_login(user)
    params = {
        'response_type': 'code', 'client_id': public_app.client_id,
        'redirect_uri': REDIRECT, 'scope': 'helm.tasks', 'state': 's',
        'code_challenge': VERIFIER, 'code_challenge_method': 'plain',
    }
    resp = client.post('/oauth/authorize/', dict(params, allow='Authorize'))
    assert 'code=' not in resp.get('Location', '')
    from oauth2_provider.models import Grant
    assert not Grant.objects.exists()


@pytest.mark.django_db
def test_register_mcp_client_idempotent(public_app):
    from oauth2_provider.models import Application
    call_command('register_mcp_client')
    apps = Application.objects.filter(name='Claude (Helm MCP)')
    assert apps.count() == 1
    app = apps.get()
    assert app.client_type == Application.CLIENT_PUBLIC
    assert app.skip_authorization is False
    assert REDIRECT in app.redirect_uris.split()
