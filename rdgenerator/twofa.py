"""Zwei-Faktor-Anmeldung (TOTP) fuer den Generator auf Basis von django-otp.

Ablauf:
  1. /login/       Benutzername + Passwort. Hat das Konto eine eingerichtete 2FA,
                   wird der Nutzer noch NICHT angemeldet, sondern nach /login/2fa/ geschickt.
  2. /login/2fa/   6-stelliger Code aus der Authenticator-App oder ein Backup-Code.
  3. /2fa/         Einrichtung per QR-Code, Backup-Codes neu erzeugen, 2FA abschalten.

Kompatibel mit allen TOTP-Apps (Aegis, Google Authenticator, 2FAS, Bitwarden ...):
SHA1, 6 Stellen, 30 Sekunden. Die API (/api/generate mit RDGEN_API_TOKEN) ist davon
nicht betroffen.
"""
import base64
import time
from urllib.parse import quote

import segno
from django import forms
from django.conf import settings as _settings
from django.contrib.auth import authenticate, get_user_model, login as auth_login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django_otp import devices_for_user, login as otp_login, user_has_device
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice

PENDING_KEY = '_2fa_pending_user'
PENDING_TS_KEY = '_2fa_pending_ts'
PENDING_BACKEND_KEY = '_2fa_pending_backend'
PENDING_NEXT_KEY = '_2fa_pending_next'
PENDING_MAX_AGE = 300  # Sekunden zwischen Passwort und Code
BACKUP_CODE_COUNT = 10
DEVICE_NAME = 'Authenticator'


def requires_2fa(user):
    """True, wenn fuer dieses Konto 2FA Pflicht ist (Admins bei REQUIRE_2FA_FOR_ADMINS)."""
    return bool(user.is_authenticated and user.is_staff and _settings.REQUIRE_2FA_FOR_ADMINS)


def has_confirmed_totp(user):
    return TOTPDevice.objects.filter(user=user, confirmed=True).exists()


def _safe_next(request, value):
    if value and url_has_allowed_host_and_scheme(value, allowed_hosts={request.get_host()},
                                                 require_https=request.is_secure()):
        return value
    return _settings.LOGIN_REDIRECT_URL


def _clean_code(value):
    return (value or '').replace(' ', '').replace('-', '').strip()


def _verify_any_device(user, code):
    """Prueft den Code gegen alle bestaetigten Geraete (TOTP und Backup-Codes)."""
    code = _clean_code(code)
    if not code:
        return None
    for device in devices_for_user(user, confirmed=True):
        allowed, _ = device.verify_is_allowed()
        if not allowed:
            continue  # gedrosselt nach Fehlversuchen
        if device.verify_token(code):
            return device
    return None


class PasswordForm(forms.Form):
    username = forms.CharField(max_length=150)
    password = forms.CharField(widget=forms.PasswordInput)


class CodeForm(forms.Form):
    code = forms.CharField(max_length=16)


@sensitive_post_parameters('password')
@never_cache
def login_view(request):
    next_url = request.POST.get('next') or request.GET.get('next') or ''
    error = None
    if request.method == 'POST':
        form = PasswordForm(request.POST)
        if form.is_valid():
            user = authenticate(request, username=form.cleaned_data['username'],
                                password=form.cleaned_data['password'])
            if user is None or not user.is_active:
                error = 'Benutzername oder Passwort falsch.'
            elif user_has_device(user, confirmed=True):
                request.session.cycle_key()
                request.session[PENDING_KEY] = user.pk
                request.session[PENDING_BACKEND_KEY] = user.backend
                request.session[PENDING_TS_KEY] = int(time.time())
                request.session[PENDING_NEXT_KEY] = next_url
                return redirect('login_2fa')
            else:
                auth_login(request, user)
                if requires_2fa(user):
                    return redirect('twofa_setup')
                return redirect(_safe_next(request, next_url))
        else:
            error = 'Benutzername oder Passwort falsch.'
    return render(request, 'registration/login.html', {'error': error, 'next': next_url})


@sensitive_post_parameters('code')
@never_cache
def login_2fa_view(request):
    user_pk = request.session.get(PENDING_KEY)
    started = request.session.get(PENDING_TS_KEY, 0)
    if not user_pk or time.time() - started > PENDING_MAX_AGE:
        for key in (PENDING_KEY, PENDING_TS_KEY, PENDING_BACKEND_KEY, PENDING_NEXT_KEY):
            request.session.pop(key, None)
        return redirect('login')
    user = get_user_model().objects.filter(pk=user_pk, is_active=True).first()
    if user is None:
        return redirect('login')
    error = None
    if request.method == 'POST':
        device = _verify_any_device(user, request.POST.get('code'))
        if device is not None:
            next_url = request.session.get(PENDING_NEXT_KEY, '')
            backend = request.session.get(PENDING_BACKEND_KEY)
            for key in (PENDING_KEY, PENDING_TS_KEY, PENDING_BACKEND_KEY, PENDING_NEXT_KEY):
                request.session.pop(key, None)
            auth_login(request, user, backend=backend)
            otp_login(request, device)
            return redirect(_safe_next(request, next_url))
        error = 'Code ungültig oder abgelaufen. Nach mehreren Fehlversuchen kurz warten.'
    return render(request, 'registration/login_2fa.html', {'error': error})


def _otpauth_uri(user, device):
    secret = base64.b32encode(device.bin_key).decode().rstrip('=')
    issuer = _settings.TWOFA_ISSUER
    label = quote('%s:%s' % (issuer, user.get_username()))
    return ('otpauth://totp/%s?secret=%s&issuer=%s&algorithm=SHA1&digits=%d&period=%d'
            % (label, secret, quote(issuer), device.digits, device.step)), secret


def _new_backup_codes(user):
    static, _ = StaticDevice.objects.get_or_create(user=user, name='Backup-Codes',
                                                   defaults={'confirmed': True})
    static.confirmed = True
    static.save()
    static.token_set.all().delete()
    codes = [StaticToken.random_token() for _ in range(BACKUP_CODE_COUNT)]
    for code in codes:
        static.token_set.create(token=code)
    return codes


@login_required
@never_cache
def setup_view(request):
    """Status, Einrichtung per QR-Code, Backup-Codes neu erzeugen, 2FA abschalten."""
    user = request.user
    context = {'forced': requires_2fa(user) and not has_confirmed_totp(user),
               'require_admin_2fa': _settings.REQUIRE_2FA_FOR_ADMINS}
    action = request.POST.get('action') if request.method == 'POST' else None

    if has_confirmed_totp(user):
        if action in ('backup', 'disable'):
            if not request.user.is_verified() or _verify_any_device(user, request.POST.get('code')) is None:
                context['error'] = 'Code ungültig.'
            elif action == 'backup':
                context['backup_codes'] = _new_backup_codes(user)
            elif requires_2fa(user):
                context['error'] = 'Für Admin-Konten ist 2FA Pflicht und kann nicht abgeschaltet werden.'
            else:
                TOTPDevice.objects.filter(user=user).delete()
                StaticDevice.objects.filter(user=user).delete()
                return redirect('twofa_setup')
        context['enabled'] = True
        context['remaining_backup'] = StaticToken.objects.filter(device__user=user).count()
        return render(request, 'registration/twofa_setup.html', context)

    # Noch keine bestaetigte 2FA: unbestaetigtes Geraet anlegen bzw. wiederverwenden
    device = TOTPDevice.objects.filter(user=user, confirmed=False).first()
    if device is None:
        device = TOTPDevice.objects.create(user=user, name=DEVICE_NAME, confirmed=False)
    if action == 'confirm':
        if device.verify_token(_clean_code(request.POST.get('code'))):
            device.confirmed = True
            device.save()
            otp_login(request, device)
            context['enabled'] = True
            context['just_enabled'] = True
            context['backup_codes'] = _new_backup_codes(user)
            context['forced'] = False
            return render(request, 'registration/twofa_setup.html', context)
        context['error'] = 'Code stimmt nicht. Uhrzeit von Handy und Server prüfen und erneut versuchen.'
    uri, secret = _otpauth_uri(user, device)
    # PNG mit fester Pixelgroesse und weissem Rand (Ruhezone 4 Module); wird nicht per CSS verkleinert
    context['qr_png'] = segno.make(uri, error='m').png_data_uri(scale=6, border=4, dark='#000', light='#fff')
    context['otpauth_uri'] = uri
    context['secret'] = ' '.join(secret[i:i + 4] for i in range(0, len(secret), 4))
    return render(request, 'registration/twofa_setup.html', context)
