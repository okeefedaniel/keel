"""Keel's own site must send a Content-Security-Policy header."""
import pytest


@pytest.mark.django_db
def test_keel_site_sends_csp(client):
    # The OIDC discovery document is public and template-free, so this
    # does not depend on a collected static manifest.
    resp = client.get('/oauth/.well-known/openid-configuration')
    assert resp.status_code == 200
    csp = resp.headers.get('Content-Security-Policy', '')
    assert "default-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert '{nonce}' not in csp
