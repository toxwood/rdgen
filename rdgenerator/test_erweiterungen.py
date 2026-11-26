"""Tests fuer die eigenen Erweiterungen (Zugriff, Versionen, API-Token, CSRF, Plattformen, Vorgaben)."""
import json

from django.conf import settings
from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings

from unittest import mock

from rdgenerator import versions
from rdgenerator.forms import GenerateForm
from rdgenerator.models import AccessSetting


class AccessModeTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user('admin', password='geheim-12345', is_staff=True)
        self.user = User.objects.create_user('kunde', password='geheim-12345')

    def test_default_mode_is_admin(self):
        self.assertEqual(AccessSetting.current_mode(), 'admin')

    def test_admin_mode_anonymous_redirected(self):
        resp = self.client.get('/')
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp['Location'].startswith('/login/'))

    def test_admin_mode_normal_user_forbidden(self):
        self.client.login(username='kunde', password='geheim-12345')
        self.assertEqual(self.client.get('/').status_code, 403)

    def test_admin_mode_admin_allowed_with_defaults(self):
        self.client.login(username='admin', password='geheim-12345')
        with self.settings(DEFAULT_SERVER='mein.server', DEFAULT_KEY='MEINKEY'):
            resp = self.client.get('/')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Abmelden')
        self.assertContains(resp, 'Freigabe:')
        self.assertContains(resp, 'value="mein.server"')
        self.assertContains(resp, 'value="MEINKEY"')

    def test_users_mode_normal_user_without_defaults(self):
        AccessSetting.set_mode('users')
        self.client.login(username='kunde', password='geheim-12345')
        with self.settings(DEFAULT_SERVER='mein.server', DEFAULT_KEY='MEINKEY'):
            resp = self.client.get('/')
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'mein.server')
        self.assertNotContains(resp, 'MEINKEY')
        self.assertNotContains(resp, 'Freigabe:')

    def test_users_mode_anonymous_redirected(self):
        AccessSetting.set_mode('users')
        self.assertEqual(self.client.get('/').status_code, 302)

    def test_public_mode_anonymous_without_defaults(self):
        AccessSetting.set_mode('public')
        with self.settings(DEFAULT_SERVER='mein.server', DEFAULT_KEY='MEINKEY'):
            resp = self.client.get('/')
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'MEINKEY')
        self.assertContains(resp, 'Anmelden')

    def test_only_admin_can_switch_mode(self):
        self.client.login(username='kunde', password='geheim-12345')
        self.assertEqual(self.client.post('/access_mode', {'mode': 'public'}).status_code, 403)
        self.assertEqual(AccessSetting.current_mode(), 'admin')
        self.client.login(username='admin', password='geheim-12345')
        self.assertEqual(self.client.post('/access_mode', {'mode': 'public'}).status_code, 302)
        self.assertEqual(AccessSetting.current_mode(), 'public')
        self.assertEqual(self.client.post('/access_mode', {'mode': 'quatsch'}).status_code, 400)

    def test_login_page_renders(self):
        resp = self.client.get('/login/')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'csrfmiddlewaretoken')


class VersionTests(TestCase):
    def setUp(self):
        versions.reset_cache()

    def tearDown(self):
        versions.reset_cache()

    def _fake(self, tags):
        return mock.patch.object(versions, '_fetch_releases', return_value=tags)

    @override_settings(RUSTDESK_VERSIONS_OFFLINE=False, RUSTDESK_VERSION_COUNT=4)
    def test_latest_plus_three(self):
        with self._fake(['1.6.0', '1.5.4', '1.5.3', '1.5.2', '1.5.1']):
            values = [v for v, _ in GenerateForm().fields['version'].choices]
            self.assertEqual(values, ['master', '1.6.0', '1.5.4', '1.5.3', '1.5.2'])
            self.assertEqual(GenerateForm().fields['version'].initial, '1.6.0')

    @override_settings(RUSTDESK_VERSIONS_OFFLINE=False)
    def test_fetch_filters_and_sorts(self):
        class Resp:
            def raise_for_status(self): pass
            def json(self):
                return [{'tag_name': 'nightly', 'prerelease': True},
                        {'tag_name': '1.5.10'}, {'tag_name': '1.5.9'},
                        {'tag_name': '1.6.0-beta', 'prerelease': True},
                        {'tag_name': '1.4.6', 'draft': True}, {'tag_name': '1.5.2'}]
        with mock.patch.object(versions.requests, 'get', return_value=Resp()):
            self.assertEqual(versions._fetch_releases(), ['1.5.10', '1.5.9', '1.5.2'])

    @override_settings(RUSTDESK_VERSIONS_OFFLINE=False, RUSTDESK_FALLBACK_VERSIONS=['1.5.0', '1.5.3'])
    def test_fallback_when_github_unreachable(self):
        with mock.patch.object(versions, '_fetch_releases', side_effect=OSError('offline')):
            self.assertEqual(versions.selectable_versions(), ['1.5.3', '1.5.0'])

    @override_settings(RUSTDESK_VERSIONS_OFFLINE=False)
    def test_api_accepts_older_known_release(self):
        with self._fake(['1.6.0', '1.5.4', '1.5.3', '1.5.2', '1.4.6']):
            self.assertIn('1.4.6', versions.api_version_values())
            self.assertNotIn('1.4.6', versions.selectable_versions())


class ApiTokenTests(TestCase):
    def _post(self, **headers):
        return self.client.post('/api/generate', data=json.dumps({}),
                                content_type='application/json', **headers)

    @override_settings(RDGEN_API_TOKEN='abc123')
    def test_missing_token_rejected(self):
        self.assertEqual(self._post().status_code, 401)

    @override_settings(RDGEN_API_TOKEN='abc123')
    def test_wrong_token_rejected(self):
        self.assertEqual(self._post(HTTP_AUTHORIZATION='Bearer falsch').status_code, 401)

    @override_settings(RDGEN_API_TOKEN='abc123')
    def test_correct_token_passes_auth(self):
        # Leerer Body -> Validierungsfehler 400, aber kein 401
        self.assertEqual(self._post(HTTP_AUTHORIZATION='Bearer abc123').status_code, 400)

    @override_settings(RDGEN_API_TOKEN='')
    def test_no_token_configured_keeps_old_behaviour(self):
        self.assertEqual(self._post().status_code, 400)


class CsrfTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def test_generator_post_without_token_rejected(self):
        self.assertEqual(self.client.post('/generator', {}).status_code, 403)

    def test_runner_status_update_is_exempt(self):
        resp = self.client.post('/updategh', data=json.dumps({'uuid': 'x', 'status': 'ok'}),
                                content_type='application/json')
        self.assertEqual(resp.status_code, 200)

    def test_api_generate_is_exempt(self):
        resp = self.client.post('/api/generate', data='{}', content_type='application/json')
        self.assertNotEqual(resp.status_code, 403)

    def test_form_contains_csrf_token(self):
        AccessSetting.set_mode('public')
        self.assertContains(Client().get('/'), 'csrfmiddlewaretoken')


class StartghDisabledTests(TestCase):
    def test_startgh_not_routed(self):
        self.assertEqual(self.client.post('/startgh', data='{}', content_type='application/json').status_code, 404)


class PlatformAndDefaultsTests(TestCase):
    def test_form_platforms_match_setting(self):
        values = [v for v, _ in GenerateForm().fields['platform'].choices]
        self.assertEqual(values, [p for p in ['windows', 'windows-x86', 'linux', 'android', 'macos']
                                  if p in settings.ALLOWED_PLATFORMS])

    def test_page_shows_only_allowed_platforms(self):
        AccessSetting.set_mode('public')
        html = self.client.get('/').content.decode()
        for p in settings.ALL_PLATFORMS:
            marker = 'data-platform="%s"' % p
            if p in settings.ALLOWED_PLATFORMS:
                self.assertIn(marker, html)
            else:
                self.assertNotIn(marker, html)

    def test_defaults_only_with_flag(self):
        self.assertIsNone(GenerateForm().fields['key'].initial)
        form = GenerateForm(with_defaults=True)
        self.assertEqual(form.fields['serverIP'].initial, settings.DEFAULT_SERVER)
        self.assertEqual(form.fields['apiServer'].initial, settings.DEFAULT_API)
        self.assertEqual(form.fields['key'].initial, settings.DEFAULT_KEY)


class ProxyHostTests(TestCase):
    @override_settings(USE_X_FORWARDED_HOST=False, ALLOWED_HOSTS=['rdgen.example.com'])
    def test_duplicate_forwarded_host_ignored(self):
        AccessSetting.set_mode('public')
        resp = self.client.get('/', HTTP_HOST='rdgen.example.com',
                               HTTP_X_FORWARDED_HOST='rdgen.example.com, rdgen.example.com')
        self.assertEqual(resp.status_code, 200)
