"""URL configuration for keel.docklabs.ai."""
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.shortcuts import redirect
from django.urls import include, path

from keel.accounts.forms import LoginForm
from keel.accounts.views import (
    accept_invitation,
    accept_invitation_complete,
    accept_invitation_signout,
)
from keel.core.demo import demo_login_view
from keel.core.views import favicon_view, robots_txt, suite_logout_endpoint
from keel.oidc.views import ai_key_status as oidc_ai_key_status
from keel.oidc.views import session_status as oidc_session_status
from keel.oidc.views import KeelIntrospectTokenView
from oauth2_provider.views import ConnectDiscoveryInfoView, OAuthServerMetadataView
from keel.requests.views import api_ingest, api_ingest_batch
from . import dashboard, notifications_admin, tools
from .audit.views import AuditLogListView
from .ops.views import OpsConsoleView


def home(request):
    if request.user.is_authenticated:
        return redirect('platform_dashboard')
    return redirect('login')


urlpatterns = [
    # Home → platform dashboard
    path('', home, name='home'),
    path('favicon.ico', favicon_view, name='favicon'),
    path('robots.txt', robots_txt, name='robots_txt'),
    path('dashboard/', dashboard.platform_dashboard, name='platform_dashboard'),
    path('api/activity/', dashboard.activity_feed_api, name='activity_feed_api'),

    # Public API (cross-origin, API-key authenticated)
    path('api/requests/ingest/', api_ingest, name='api_ingest'),
    path('api/requests/ingest/batch/', api_ingest_batch, name='api_ingest_batch'),
    path('api/notifications/config/', notifications_admin.api_notification_config, name='api_notification_config'),

    # Auth
    path('accounts/login/', auth_views.LoginView.as_view(
        template_name='login.html',
        authentication_form=LoginForm,
    ), name='login'),
    # Accept both GET and POST — Django 5's LogoutView defaults to
    # POST-only (CSRF safety against <img>-tag logouts), but suite
    # users need to be able to sign out from a stale session with a
    # plain link click.
    path(
        'accounts/logout/',
        auth_views.LogoutView.as_view(http_method_names=['get', 'post', 'options']),
        name='logout',
    ),

    # Demo login — keel's login template renders Quick Demo Login
    # buttons when DEMO_MODE=True; they POST here.
    path('demo-login/', demo_login_view, name='demo_login'),

    # Suite-wide logout — products chain their own logout through here
    # so the Keel IdP session is cleared at the same time. See
    # keel.core.views.SuiteLogoutView for the product-side half.
    path('suite/logout/', suite_logout_endpoint, name='suite_logout'),
    path('accounts/password/', auth_views.PasswordChangeView.as_view(
        template_name='password_change.html',
        success_url='/accounts/password/done/',
    ), name='password_change'),
    path('accounts/password/done/', auth_views.PasswordChangeDoneView.as_view(
        template_name='password_change_done.html',
    ), name='password_change_done'),

    # Password reset (forgot password)
    path('accounts/password/reset/', auth_views.PasswordResetView.as_view(
        template_name='password_reset.html',
        email_template_name='password_reset_email.html',
        subject_template_name='password_reset_subject.txt',
        success_url='/accounts/password/reset/sent/',
    ), name='password_reset'),
    path('accounts/password/reset/sent/', auth_views.PasswordResetDoneView.as_view(
        template_name='password_reset_sent.html',
    ), name='password_reset_done'),
    path('accounts/password/reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='password_reset_confirm.html',
        success_url='/accounts/password/reset/complete/',
    ), name='password_reset_confirm'),
    path('accounts/password/reset/complete/', auth_views.PasswordResetCompleteView.as_view(
        template_name='password_reset_complete.html',
    ), name='password_reset_complete'),

    # OAuth2/OIDC identity provider (Phase 2b — Keel as IdP)
    # Provides:
    #   /oauth/authorize/                            authorization endpoint
    #   /oauth/token/                                token endpoint
    #   /oauth/revoke_token/                         token revocation
    #   /oauth/userinfo/                             OIDC userinfo endpoint
    #   /oauth/.well-known/openid-configuration      OIDC discovery
    #   /oauth/.well-known/jwks.json                 public signing keys
    #   /oauth/introspect/                           RFC 7662 (+ ``sub``)
    # The introspect override MUST come before the include so it wins.
    path('oauth/introspect/', KeelIntrospectTokenView.as_view(), name='keel_introspect'),
    path('oauth/', include('oauth2_provider.urls', namespace='oauth2_provider')),

    # Authorization-server metadata at the ORIGIN ROOT. Keel's issuer is
    # ``https://keel.docklabs.ai`` (no path), so RFC 8414 / OIDC Discovery
    # clients -- MCP clients in particular -- look here, not under /oauth/.
    # The /oauth/.well-known/... copies stay for the suite's allauth clients.
    path('.well-known/oauth-authorization-server', OAuthServerMetadataView.as_view(),
         name='root_oauth_server_metadata'),
    path('.well-known/openid-configuration', ConnectDiscoveryInfoView.as_view(),
         name='root_openid_configuration'),

    # Suite-wide session-status lookup. Peer products poll this from
    # SessionFreshnessMiddleware to detect that a user logged out at
    # Keel from another product and tear down their stale local session.
    path('oauth/session-status/', oidc_session_status, name='session_status'),

    # Live AI-key-presence lookup. Peer products poll this from
    # AIKeyClaimRefreshMiddleware to self-heal a stale ai_key_present
    # claim (the login-time snapshot) when a user sets their key mid-session.
    path('oauth/ai-key-status/', oidc_ai_key_status, name='ai_key_status'),

    # Keel admin modules
    path('keel/accounts/', include('keel.accounts.urls')),
    path('keel/requests/', include('keel.requests.urls')),
    path('keel/notifications/', include('keel.notifications.urls')),
    path('keel/mentions/', include('keel.mentions.urls')),
    path('scheduling/', include('keel.scheduling.urls')),

    # Cross-product AI key handoff. Products call this with the user's
    # OIDC access token (must include the `ai` scope) to fetch the
    # plaintext Anthropic key for AI features. See keel.ai.views.
    path('api/v1/ai/', include('keel.ai.urls')),

    # Profile sync from suite-mode products back to Keel IdP.
    # PATCH /api/v1/settings/profile/ — authenticated by user's OIDC token.
    path('api/v1/settings/', include('keel.settings.api_urls')),

    # Suite-wide /settings/ — registered panels (Profile, Account,
    # AI, Notifications). On Keel itself, this is where users enter
    # their Anthropic key on /settings/ai/. Products mount the same
    # include in their own urls.py so the framework is shared.
    path('settings/', include('keel.settings.urls')),

    # Invitation acceptance (clean URL — emails point users here directly).
    # Bind the views directly rather than re-include `keel.accounts.urls`
    # so the URLs stay at /invite/<token>/ instead of nesting under
    # /keel/accounts/. Earlier versions had `include([])` here which
    # silently 404'd every accept-invitation click from emails.
    path('invite/<str:token>/', accept_invitation, name='accept_invitation'),
    path('invite/<str:token>/sign-out/', accept_invitation_signout, name='accept_invitation_signout'),
    path('invite/<str:token>/complete/', accept_invitation_complete, name='accept_invitation_complete'),

    # Notification flow & routing
    path('notifications/flow/', notifications_admin.notification_flow, name='notification_flow'),
    path('notifications/flow/update/', notifications_admin.update_notification_type, name='notification_update'),

    # Tools (test suite, UI audit)
    path('tools/', tools.tools_dashboard, name='tools_dashboard'),
    path('tools/run/', tools.run_tool, name='tools_run'),
    path('tools/run/<str:run_id>/', tools.run_detail, name='tools_run_detail'),

    # Cross-product audit log
    path('audit/', AuditLogListView.as_view(), name='audit'),

    # Cross-product operations console — scheduling / system events / canary
    path('ops/', OpsConsoleView.as_view(), name='ops'),

    # Django admin (fallback)
    path('admin/', admin.site.urls),
]
