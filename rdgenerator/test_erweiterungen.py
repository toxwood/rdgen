"""Tests fuer die eigenen Erweiterungen (Zugriff, Versionen, API-Token, CSRF, Plattformen, Vorgaben)."""
import json
import os
import tempfile

from django.conf import settings
from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings

from unittest import mock

from rdgenerator import versions
from rdgenerator.forms import GenerateForm
from rdgenerator.models import AccessSetting, ConfigTemplate


@override_settings(REQUIRE_2FA_FOR_ADMINS=False)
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


class TwoFactorTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user('admin', password='geheim-12345', is_staff=True)
        self.user = User.objects.create_user('kunde', password='geheim-12345')

    def _totp(self, device):
        from django_otp.oath import totp
        return '%06d' % totp(device.bin_key, step=device.step, digits=device.digits, drift=device.drift)

    def _login_pw(self, name):
        return self.client.post('/login/', {'username': name, 'password': 'geheim-12345', 'next': '/'})

    def _setup_2fa(self, name):
        from django_otp.plugins.otp_totp.models import TOTPDevice
        self._login_pw(name)
        resp = self.client.get('/2fa/')
        self.assertContains(resp, 'data:image/png;base64,')
        device = TOTPDevice.objects.get(user__username=name, confirmed=False)
        resp = self.client.post('/2fa/', {'action': 'confirm', 'code': self._totp(device)})
        self.assertContains(resp, '2FA ist eingerichtet')
        codes = resp.context['backup_codes']
        self.assertEqual(len(codes), 10)
        self.client.post('/logout/')
        device.refresh_from_db()
        return device, codes

    @override_settings(REQUIRE_2FA_FOR_ADMINS=True)
    def test_admin_without_2fa_forced_to_setup(self):
        resp = self._login_pw('admin')
        self.assertEqual(resp['Location'], '/2fa/')
        resp = self.client.get('/')
        self.assertEqual(resp['Location'], '/2fa/')
        self.assertContains(self.client.get('/2fa/'), 'Pflicht')

    @override_settings(REQUIRE_2FA_FOR_ADMINS=True)
    def test_full_login_with_totp(self):
        device, _ = self._setup_2fa('admin')
        resp = self._login_pw('admin')
        self.assertEqual(resp['Location'], '/login/2fa/')
        # Nach dem Passwort noch nicht angemeldet
        self.assertEqual(self.client.get('/')['Location'][:7], '/login/')
        resp = self.client.post('/login/2fa/', {'code': '000000'})
        self.assertContains(resp, 'Code ungültig')
        device.refresh_from_db()
        # Zeitfenster weiterschalten, damit derselbe Code nicht als wiederverwendet gilt
        device.last_t = -1
        device.throttling_failure_count = 0
        device.throttling_failure_timestamp = None
        device.save()
        resp = self.client.post('/login/2fa/', {'code': self._totp(device)})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.client.get('/').status_code, 200)

    @override_settings(REQUIRE_2FA_FOR_ADMINS=True)
    def test_backup_code_only_once(self):
        _, codes = self._setup_2fa('admin')
        self._login_pw('admin')
        resp = self.client.post('/login/2fa/', {'code': codes[0]})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.client.get('/').status_code, 200)
        self.client.post('/logout/')
        self._login_pw('admin')
        resp = self.client.post('/login/2fa/', {'code': codes[0]})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Code ungültig')

    @override_settings(REQUIRE_2FA_FOR_ADMINS=True)
    def test_pending_login_expires(self):
        self._setup_2fa('admin')
        self._login_pw('admin')
        session = self.client.session
        session['_2fa_pending_ts'] = 0
        session.save()
        self.assertEqual(self.client.get('/login/2fa/')['Location'], '/login/')

    @override_settings(REQUIRE_2FA_FOR_ADMINS=True)
    def test_normal_user_2fa_optional(self):
        AccessSetting.set_mode('users')
        resp = self._login_pw('kunde')
        self.assertEqual(resp['Location'], '/')
        self.assertEqual(self.client.get('/').status_code, 200)
        self.assertNotContains(self.client.get('/2fa/'), 'Pflicht')

    @override_settings(REQUIRE_2FA_FOR_ADMINS=True)
    def test_admin_cannot_disable_when_required(self):
        device, _ = self._setup_2fa('admin')
        self._login_pw('admin')
        device.last_t = -1
        device.save()
        self.client.post('/login/2fa/', {'code': self._totp(device)})
        resp = self.client.get('/2fa/')
        self.assertNotContains(resp, '2FA abschalten')

    @override_settings(REQUIRE_2FA_FOR_ADMINS=True)
    def test_access_switch_requires_verified_admin(self):
        self._login_pw('admin')  # angemeldet, aber ohne 2FA
        self.assertEqual(self.client.post('/access_mode', {'mode': 'public'}).status_code, 403)

    @override_settings(REQUIRE_2FA_FOR_ADMINS=True, RDGEN_API_TOKEN='abc123')
    def test_api_unaffected_by_2fa(self):
        resp = self.client.post('/api/generate', data='{}', content_type='application/json',
                                HTTP_AUTHORIZATION='Bearer abc123')
        self.assertEqual(resp.status_code, 400)  # Validierung, kein Login/2FA noetig

    def test_admin_site_redirects_to_login(self):
        resp = self.client.get('/admin/')
        self.assertEqual(resp.status_code, 302)
        resp = self.client.get(resp['Location'])
        self.assertTrue(resp['Location'].startswith('/login/'))


@override_settings(REQUIRE_2FA_FOR_ADMINS=False, DEFAULT_SERVER='example.com', DEFAULT_KEY='MEINKEY',
                   DEFAULT_API='https://rustdesk.example.com', DEFAULT_COMPNAME='', DEFAULT_APPNAME='')
class TemplateTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user('admin', password='geheim-12345', is_staff=True)
        self.user = User.objects.create_user('kunde', password='geheim-12345')

    def _admin(self):
        self.client.login(username='admin', password='geheim-12345')

    def _save(self, name, data):
        return self.client.post('/templates/save', data=json.dumps({'name': name, 'data': data}),
                                content_type='application/json')

    def test_builtin_profile_listed_and_partial(self):
        self._admin()
        items = self.client.get('/templates/list').json()['templates']
        self.assertEqual(items[0]['id'], 'builtin')
        self.assertIn('example.com', items[0]['name'])
        tpl = self.client.get('/templates/get?id=builtin').json()
        self.assertTrue(tpl['partial'])
        self.assertEqual(tpl['data'], {'serverIP': 'example.com', 'key': 'MEINKEY',
                                       'apiServer': 'https://rustdesk.example.com'})

    @override_settings(DEFAULT_SERVER='', DEFAULT_KEY='', DEFAULT_API='')
    def test_no_builtin_without_defaults(self):
        self._admin()
        self.assertEqual(self.client.get('/templates/list').json()['templates'], [])

    def test_save_load_update_delete(self):
        self._admin()
        resp = self._save('Kunde A', {'serverIP': 'a.example', 'enableAudio': True,
                                      'csrfmiddlewaretoken': 'x', 'sh_secret_field': 'geheim',
                                      'kaputt': {'obj': 1}})
        self.assertTrue(resp.json()['created'])
        tid = resp.json()['id']
        data = self.client.get('/templates/get?id=%d' % tid).json()['data']
        self.assertEqual(data, {'serverIP': 'a.example', 'enableAudio': True})
        self.assertFalse(self._save('Kunde A', {'serverIP': 'b.example'}).json()['created'])
        self.assertEqual(ConfigTemplate.objects.get(pk=tid).data, {'serverIP': 'b.example'})
        resp = self.client.post('/templates/delete', data=json.dumps({'id': tid}), content_type='application/json')
        self.assertTrue(resp.json()['deleted'])
        self.assertFalse(ConfigTemplate.objects.exists())

    def test_validation(self):
        self._admin()
        self.assertEqual(self._save('', {'a': '1'}).status_code, 400)
        self.assertEqual(self._save('x', 'kein dict').status_code, 400)
        self.assertEqual(self.client.get('/templates/get?id=999').status_code, 404)

    def test_non_admin_and_anonymous_blocked(self):
        for path in ['/templates/list', '/templates/get?id=builtin']:
            self.assertEqual(self.client.get(path).status_code, 403)
        self.client.login(username='kunde', password='geheim-12345')
        for path in ['/templates/list', '/templates/get?id=builtin']:
            self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(self._save('x', {'a': '1'}).status_code, 403)

    @override_settings(REQUIRE_2FA_FOR_ADMINS=True)
    def test_admin_without_2fa_blocked(self):
        self._admin()
        self.assertEqual(self.client.get('/templates/list').status_code, 403)

    def test_save_requires_csrf(self):
        c = Client(enforce_csrf_checks=True)
        c.login(username='admin', password='geheim-12345')
        resp = c.post('/templates/save', data=json.dumps({'name': 'x', 'data': {}}), content_type='application/json')
        self.assertEqual(resp.status_code, 403)

    def test_ui_only_for_admin(self):
        AccessSetting.set_mode('users')
        self._admin()
        self.assertContains(self.client.get('/'), 'id="tplSelect"')
        self.client.logout()
        self.client.login(username='kunde', password='geheim-12345')
        resp = self.client.get('/')
        self.assertNotContains(resp, 'id="tplSelect"')
        self.assertNotContains(resp, 'MEINKEY')


@override_settings(GENURL='https://rdgen.example.com', PROTOCOL='https', ZIP_PASSWORD='zip')
class SelfHostedWindowsTests(TestCase):
    """Leeres SH_SECRET darf Windows-Builds nicht an sh-generator-windows.yml schicken."""

    def setUp(self):
        cwd = os.getcwd()
        tmp = tempfile.TemporaryDirectory()
        os.chdir(tmp.name)
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, cwd)

    def _workflow_url(self, **params):
        from rdgenerator.views import generate_custom_client
        github = mock.Mock(status_code=200)
        github.json.return_value = {'workflow_run_id': 1, 'html_url': ''}
        with mock.patch('rdgenerator.views.requests.post', return_value=github) as post:
            generate_custom_client(dict({'platform': 'windows', 'version': '1.5.3'}, **params),
                                   'https://rdgen.example.com')
        return post.call_args.args[0]

    @override_settings(SH_SECRET='')
    def test_empty_secret_uses_normal_workflow(self):
        self.assertTrue(self._workflow_url().endswith('/generator-windows.yml/dispatches'))

    @override_settings(SH_SECRET='geheim')
    def test_wrong_secret_uses_normal_workflow(self):
        self.assertTrue(self._workflow_url(sh_secret_field='falsch').endswith('/generator-windows.yml/dispatches'))

    @override_settings(SH_SECRET='geheim')
    def test_matching_secret_uses_selfhosted_workflow(self):
        self.assertTrue(self._workflow_url(sh_secret_field='geheim').endswith('/sh-generator-windows.yml/dispatches'))


@override_settings(REQUIRE_2FA_FOR_ADMINS=False, RUSTDESK_VERSIONS_OFFLINE=True)
class GeneratorFehlermeldungTests(TestCase):
    """Ungueltige Eingaben und GitHub-Ablehnungen muessen sichtbar werden."""

    def setUp(self):
        self.user = User.objects.create_user('admin', password='pw', is_staff=True)
        self.client = Client()
        self.client.force_login(self.user)

    def _daten(self, **extra):
        daten = {
            'platform': 'windows', 'version': 'master', 'exename': 'testclient',
            'direction': 'both', 'installation': 'installationY', 'settings': 'settingsY',
            'theme': 'system', 'themeDorO': 'default', 'passApproveMode': 'password-click',
            'permissionsType': 'custom', 'serverIP': 'rustdesk.example.com',
        }
        daten.update(extra)
        return daten

    def test_ungueltiges_formular_zeigt_alle_fehler(self):
        with self.assertLogs('rdgenerator.views', level='WARNING') as logs:
            resp = self.client.post('/generator', self._daten(version='9.9.9', themeColor='zz'))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        self.assertIn('id="formErrors"', html)
        self.assertIn('9.9.9 is not one of the available choices', html)
        self.assertIn('6-digit hex color', html)
        self.assertTrue(any('version' in z for z in logs.output))

    def test_github_ablehnung_nennt_status_und_meldung(self):
        antwort = mock.Mock(status_code=401)
        antwort.json.return_value = {'message': 'Bad credentials'}
        with mock.patch('rdgenerator.views.requests.post', return_value=antwort), \
                self.assertLogs('rdgenerator.views', level='ERROR'):
            resp = self.client.post('/generator', self._daten())
        self.assertEqual(resp.status_code, 500)
        self.assertIn('HTTP 401: Bad credentials', resp.json()['error'])
