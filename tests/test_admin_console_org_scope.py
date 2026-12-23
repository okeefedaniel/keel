"""Organization scoping of the Keel admin console (keel.accounts.views).

Keel's database holds every customer organization's users, and the
admin-console gate admits customer-side admins (``agency_admin``). These
tests pin the tenant boundary:

- A non-superuser admin lists, opens and mutates only users (and
  invitations) of their own organization.
- Another organization's user / access row / invitation is a 404 — not a
  403 — and nothing is mutated.
- A non-superuser with no organization sees nothing (fail closed).
- The ``system_admin`` *role* is not cross-organization.
- Django superusers keep cross-organization access.
- Direct grants are limited to the org's subscribed products, mirroring
  the invitation matrix.
"""
from datetime import timedelta

import pytest
from django.http import Http404
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

_STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}


@pytest.fixture(autouse=True)
def _plain_static_storage(settings):
    """Rendered pages must not need a collectstatic manifest."""
    settings.STORAGES = _STORAGES


# ---------------------------------------------------------------------------
# Fixtures — two organizations, each with an admin and a regular user
# ---------------------------------------------------------------------------
def _make_org(slug, name, products):
    from keel.accounts.models import Organization, OrganizationProductSubscription

    today = timezone.now().date()
    org = Organization.objects.create(slug=slug, name=name)
    for code in products:
        OrganizationProductSubscription.objects.create(
            organization=org, product=code, is_active=True, started_at=today,
        )
    return org


def _make_user(username, org, role=None, **extra):
    from keel.accounts.models import KeelUser, ProductAccess

    user = KeelUser.objects.create_user(
        username=username, email=f'{username}@example.com', password='x',
        organization=org, **extra,
    )
    if role:
        ProductAccess.objects.create(
            user=user, product='harbor', role=role, is_active=True,
        )
    return user


def _make_invitation(email, org, invited_by):
    from keel.accounts.models import Invitation

    return Invitation.objects.create(
        email=email, product='harbor', role='reviewer',
        invited_by=invited_by, organization=org,
        expires_at=timezone.now() + timedelta(days=7),
    )


@pytest.fixture
def org_a(db):
    # Subscribes to harbor + beacon, deliberately NOT lookout.
    return _make_org('scope-org-a', 'Scope Org A', ('harbor', 'beacon'))


@pytest.fixture
def org_b(db):
    return _make_org('scope-org-b', 'Scope Org B', ('harbor', 'lookout'))


@pytest.fixture
def admin_a(org_a):
    return _make_user('scope-admin-a', org_a, role='agency_admin')


@pytest.fixture
def user_a(org_a):
    return _make_user('scope-user-a', org_a, role='reviewer')


@pytest.fixture
def admin_b(org_b):
    return _make_user('scope-admin-b', org_b, role='agency_admin')


@pytest.fixture
def user_b(org_b):
    return _make_user('scope-user-b', org_b, role='reviewer')


@pytest.fixture
def sysadmin_a(org_a):
    """Non-superuser holding the system_admin ROLE in org A."""
    return _make_user('scope-sysadmin-a', org_a, role='system_admin')


@pytest.fixture
def superuser(db):
    """Cross-org Django superuser (no organization), like dokadmin."""
    from keel.accounts.models import KeelUser

    return KeelUser.objects.create_user(
        username='scope-super', email='scope-super@example.com', password='x',
        is_superuser=True, is_staff=True,
    )


@pytest.fixture
def everyone(admin_a, user_a, admin_b, user_b):
    return admin_a, user_a, admin_b, user_b


@pytest.fixture
def invite_a(org_a, admin_a):
    return _make_invitation('invitee-a@example.com', org_a, admin_a)


@pytest.fixture
def invite_b(org_b, admin_b):
    return _make_invitation('invitee-b@example.com', org_b, admin_b)


def _harbor_access(user):
    from keel.accounts.models import ProductAccess
    return ProductAccess.objects.get(user=user, product='harbor')


# ---------------------------------------------------------------------------
# Scoping helpers
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_visible_users_scoped_to_own_org(everyone):
    from keel.accounts.views import _visible_users

    admin_a, user_a, admin_b, user_b = everyone
    assert set(_visible_users(admin_a)) == {admin_a, user_a}
    assert set(_visible_users(admin_b)) == {admin_b, user_b}


@pytest.mark.django_db
def test_visible_users_superuser_sees_all(everyone, superuser):
    from keel.accounts.views import _visible_users

    assert set(_visible_users(superuser)) == {*everyone, superuser}


@pytest.mark.django_db
def test_visible_users_system_admin_role_is_not_cross_org(everyone, sysadmin_a):
    from keel.accounts.views import _visible_users

    admin_a, user_a, _admin_b, _user_b = everyone
    assert set(_visible_users(sysadmin_a)) == {admin_a, user_a, sysadmin_a}


@pytest.mark.django_db
def test_visible_helpers_fail_closed_without_org(everyone, invite_a, invite_b):
    """A non-superuser with no organization sees no users, no invitations.

    The DB CheckConstraint blocks persisting that state, so it is
    simulated on the in-memory instance — exactly what a view would see
    if the invariant were ever broken.
    """
    from keel.accounts.views import (
        _grantable_product_codes, _visible_invitations, _visible_users,
    )

    admin_a = everyone[0]
    admin_a.organization_id = None
    assert not _visible_users(admin_a).exists()
    assert not _visible_invitations(admin_a).exists()
    assert _grantable_product_codes(admin_a) == set()


# ---------------------------------------------------------------------------
# user_list
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_user_list_shows_only_own_org(client, everyone):
    admin_a, user_a, admin_b, user_b = everyone
    client.force_login(admin_a)
    resp = client.get(reverse('keel_accounts:user_list'))
    assert resp.status_code == 200
    assert set(resp.context['users']) == {admin_a, user_a}
    body = resp.content.decode()
    assert user_a.email in body
    assert user_b.email not in body
    assert admin_b.email not in body


@pytest.mark.django_db
def test_user_list_search_and_product_filter_cannot_reach_other_org(client, everyone):
    admin_a, _user_a, _admin_b, user_b = everyone
    client.force_login(admin_a)
    resp = client.get(reverse('keel_accounts:user_list'), {'q': user_b.username})
    assert list(resp.context['users']) == []
    resp = client.get(reverse('keel_accounts:user_list'), {'product': 'harbor'})
    assert user_b not in set(resp.context['users'])
    assert {u.organization_id for u in resp.context['users']} == {admin_a.organization_id}


@pytest.mark.django_db
def test_user_list_superuser_sees_both_orgs(client, everyone, superuser):
    client.force_login(superuser)
    resp = client.get(reverse('keel_accounts:user_list'))
    assert resp.status_code == 200
    assert set(everyone) <= set(resp.context['users'])


# ---------------------------------------------------------------------------
# dashboard
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_dashboard_counts_and_recent_users_scoped(client, everyone, invite_a, invite_b):
    admin_a, user_a, admin_b, user_b = everyone
    client.force_login(admin_a)
    resp = client.get(reverse('keel_accounts:dashboard'))
    assert resp.status_code == 200
    assert resp.context['total_users'] == 2
    assert resp.context['total_invitations'] == 1
    assert set(resp.context['recent_users']) == {admin_a, user_a}
    harbor = next(p for p in resp.context['products'] if p['code'] == 'harbor')
    assert harbor['user_count'] == 2
    body = resp.content.decode()
    assert user_b.email not in body
    assert admin_b.email not in body


@pytest.mark.django_db
def test_dashboard_superuser_sees_both_orgs(client, everyone, superuser, invite_a, invite_b):
    client.force_login(superuser)
    resp = client.get(reverse('keel_accounts:dashboard'))
    assert resp.status_code == 200
    assert resp.context['total_users'] == 5  # 4 org users + the superuser
    assert resp.context['total_invitations'] == 2
    assert set(everyone) <= set(resp.context['recent_users'])


# ---------------------------------------------------------------------------
# user_detail
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_user_detail_own_org_ok_other_org_404(client, everyone):
    admin_a, user_a, admin_b, user_b = everyone
    client.force_login(admin_a)
    ok = client.get(reverse('keel_accounts:user_detail', args=[user_a.pk]))
    assert ok.status_code == 200
    assert ok.context['target_user'] == user_a
    for other in (user_b, admin_b):
        resp = client.get(reverse('keel_accounts:user_detail', args=[other.pk]))
        assert resp.status_code == 404


@pytest.mark.django_db
def test_user_detail_system_admin_role_gets_404_on_other_org(client, everyone, sysadmin_a):
    user_b = everyone[3]
    client.force_login(sysadmin_a)
    resp = client.get(reverse('keel_accounts:user_detail', args=[user_b.pk]))
    assert resp.status_code == 404


@pytest.mark.django_db
def test_user_detail_superuser_opens_both_orgs(client, everyone, superuser):
    client.force_login(superuser)
    for target in everyone:
        resp = client.get(reverse('keel_accounts:user_detail', args=[target.pk]))
        assert resp.status_code == 200


@pytest.mark.django_db
def test_user_detail_grant_form_offers_only_subscribed_products(client, everyone, superuser):
    from keel.accounts.models import get_product_choices

    admin_a, user_a, _admin_b, _user_b = everyone
    client.force_login(admin_a)
    resp = client.get(reverse('keel_accounts:user_detail', args=[user_a.pk]))
    assert {code for code, _ in resp.context['products']} == {'harbor', 'beacon'}

    client.force_login(superuser)
    resp = client.get(reverse('keel_accounts:user_detail', args=[user_a.pk]))
    assert list(resp.context['products']) == list(get_product_choices())


# ---------------------------------------------------------------------------
# grant_access
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_grant_access_other_org_404_and_nothing_granted(client, everyone):
    from keel.accounts.models import ProductAccess

    admin_a, _user_a, _admin_b, user_b = everyone
    before = list(ProductAccess.objects.filter(user=user_b).values_list('product', 'role', 'is_active'))
    client.force_login(admin_a)
    resp = client.post(reverse('keel_accounts:grant_access', args=[user_b.pk]), {
        'product': 'beacon', 'role': 'analyst',
    })
    assert resp.status_code == 404
    assert list(
        ProductAccess.objects.filter(user=user_b).values_list('product', 'role', 'is_active')
    ) == before
    # An existing row is not rewritten either (update_or_create path).
    resp = client.post(reverse('keel_accounts:grant_access', args=[user_b.pk]), {
        'product': 'harbor', 'role': 'program_officer',
    })
    assert resp.status_code == 404
    assert _harbor_access(user_b).role == 'reviewer'
    assert _harbor_access(user_b).granted_by_id is None


@pytest.mark.django_db
def test_grant_access_own_org_works(client, everyone):
    admin_a, user_a, _admin_b, _user_b = everyone
    client.force_login(admin_a)
    resp = client.post(reverse('keel_accounts:grant_access', args=[user_a.pk]), {
        'product': 'harbor', 'role': 'program_officer',
    })
    assert resp.status_code == 302
    access = _harbor_access(user_a)
    assert access.role == 'program_officer'
    assert access.granted_by == admin_a


@pytest.mark.django_db
def test_grant_access_blocks_unsubscribed_product(client, everyone):
    """Org A does not subscribe to lookout — same gate as the invite matrix."""
    from keel.accounts.models import ProductAccess, get_product_roles

    admin_a, user_a, _admin_b, _user_b = everyone
    role = next(
        slug for slug, _ in get_product_roles('lookout')
        if slug not in ('system_admin', 'agency_admin', 'admin')
    )
    client.force_login(admin_a)
    resp = client.post(reverse('keel_accounts:grant_access', args=[user_a.pk]), {
        'product': 'lookout', 'role': role,
    })
    assert resp.status_code == 302
    assert not ProductAccess.objects.filter(user=user_a, product='lookout').exists()


@pytest.mark.django_db
def test_grant_access_superuser_cross_org_and_unsubscribed(client, everyone, superuser):
    from keel.accounts.models import ProductAccess, get_product_roles

    user_b = everyone[3]
    role = get_product_roles('beacon')[0][0]
    client.force_login(superuser)
    # Org B does not subscribe to beacon; superuser grants are unchanged.
    resp = client.post(reverse('keel_accounts:grant_access', args=[user_b.pk]), {
        'product': 'beacon', 'role': role,
    })
    assert resp.status_code == 302
    assert ProductAccess.objects.filter(
        user=user_b, product='beacon', role=role, is_active=True,
    ).exists()


# ---------------------------------------------------------------------------
# revoke_access
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_revoke_access_other_org_404_and_still_active(client, everyone):
    admin_a, _user_a, admin_b, user_b = everyone
    client.force_login(admin_a)
    for victim in (user_b, admin_b):
        access = _harbor_access(victim)
        resp = client.post(reverse('keel_accounts:revoke_access', args=[access.pk]))
        assert resp.status_code == 404
        access.refresh_from_db()
        assert access.is_active is True


@pytest.mark.django_db
def test_revoke_access_own_org_works(client, everyone):
    admin_a, user_a, _admin_b, _user_b = everyone
    access = _harbor_access(user_a)
    client.force_login(admin_a)
    resp = client.post(reverse('keel_accounts:revoke_access', args=[access.pk]))
    assert resp.status_code == 302
    access.refresh_from_db()
    assert access.is_active is False


@pytest.mark.django_db
def test_revoke_access_superuser_cross_org(client, everyone, superuser):
    user_b = everyone[3]
    access = _harbor_access(user_b)
    client.force_login(superuser)
    resp = client.post(reverse('keel_accounts:revoke_access', args=[access.pk]))
    assert resp.status_code == 302
    access.refresh_from_db()
    assert access.is_active is False


# ---------------------------------------------------------------------------
# Invitations
# ---------------------------------------------------------------------------
@pytest.mark.django_db
def test_invitation_list_shows_only_own_org(client, everyone, invite_a, invite_b):
    admin_a = everyone[0]
    client.force_login(admin_a)
    resp = client.get(reverse('keel_accounts:invitation_list'))
    assert resp.status_code == 200
    assert list(resp.context['invitations']) == [invite_a]
    assert invite_b.email not in resp.content.decode()


@pytest.mark.django_db
def test_invitation_list_superuser_sees_both_orgs(client, everyone, superuser, invite_a, invite_b):
    client.force_login(superuser)
    resp = client.get(reverse('keel_accounts:invitation_list'))
    assert resp.status_code == 200
    assert set(resp.context['invitations']) == {invite_a, invite_b}


@pytest.mark.django_db
def test_revoke_invitation_other_org_404_and_still_pending(client, everyone, invite_b):
    admin_a = everyone[0]
    client.force_login(admin_a)
    resp = client.post(reverse('keel_accounts:revoke_invitation', args=[invite_b.pk]))
    assert resp.status_code == 404
    invite_b.refresh_from_db()
    assert invite_b.status == 'pending'


@pytest.mark.django_db
def test_revoke_invitation_own_org_works(client, everyone, invite_a):
    admin_a = everyone[0]
    client.force_login(admin_a)
    resp = client.post(reverse('keel_accounts:revoke_invitation', args=[invite_a.pk]))
    assert resp.status_code == 302
    invite_a.refresh_from_db()
    assert invite_a.status == 'revoked'


@pytest.mark.django_db
def test_revoke_invitation_superuser_cross_org(client, everyone, superuser, invite_b):
    client.force_login(superuser)
    resp = client.post(reverse('keel_accounts:revoke_invitation', args=[invite_b.pk]))
    assert resp.status_code == 302
    invite_b.refresh_from_db()
    assert invite_b.status == 'revoked'


# ---------------------------------------------------------------------------
# Admin with no organization — fail closed at the view layer
# ---------------------------------------------------------------------------
@pytest.fixture
def orgless_request(everyone, monkeypatch):
    """Build requests whose user is an admin with organization unset.

    The DB CheckConstraint forbids saving a non-superuser without an
    org, so the state is simulated in memory and the views are called
    directly. ``render`` is captured so list views expose their context
    without needing the full middleware / template stack.
    """
    from keel.accounts import views

    admin_a = everyone[0]
    admin_a.organization_id = None
    captured = {}

    def _fake_render(request, template, context=None, **kwargs):
        captured['template'] = template
        captured['context'] = context or {}
        from django.http import HttpResponse
        return HttpResponse('ok')

    monkeypatch.setattr(views, 'render', _fake_render)
    factory = RequestFactory()

    def _build(method='get', data=None):
        request = getattr(factory, method)('/keel/', data or {})
        request.user = admin_a
        request.session = {}
        return request

    return _build, captured


@pytest.mark.django_db
def test_orgless_admin_lists_are_empty(orgless_request, invite_a, invite_b):
    from keel.accounts import views

    build, captured = orgless_request

    assert views.user_list(build()).status_code == 200
    assert list(captured['context']['users']) == []

    assert views.dashboard(build()).status_code == 200
    assert captured['context']['total_users'] == 0
    assert captured['context']['total_invitations'] == 0
    assert list(captured['context']['recent_users']) == []
    assert all(p['user_count'] == 0 for p in captured['context']['products'])

    assert views.invitation_list(build()).status_code == 200
    assert list(captured['context']['invitations']) == []
    assert captured['context']['products'] == []


@pytest.mark.django_db
def test_orgless_admin_gets_404_everywhere_and_mutates_nothing(
    orgless_request, everyone, invite_a, invite_b,
):
    from keel.accounts import views

    build, _captured = orgless_request
    _admin_a, user_a, _admin_b, user_b = everyone

    # Even users / invitations of the org the admin "used to" be in.
    for target in (user_a, user_b):
        with pytest.raises(Http404):
            views.user_detail(build(), user_id=target.pk)
        with pytest.raises(Http404):
            views.grant_access(
                build('post', {'product': 'harbor', 'role': 'program_officer'}),
                user_id=target.pk,
            )
        access = _harbor_access(target)
        with pytest.raises(Http404):
            views.revoke_access(build('post'), access_id=access.pk)
        access.refresh_from_db()
        assert access.is_active is True
        assert access.role == 'reviewer'

    for invite in (invite_a, invite_b):
        with pytest.raises(Http404):
            views.revoke_invitation(build('post'), invitation_id=invite.pk)
        invite.refresh_from_db()
        assert invite.status == 'pending'
