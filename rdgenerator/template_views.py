"""Vorlagen fuer das Generator-Formular (nur fuer Admins).

- Eingebaute Vorlage "builtin": das eigene Serverprofil aus DEFAULT_SERVER, DEFAULT_KEY,
  DEFAULT_API, DEFAULT_COMPNAME, DEFAULT_APPNAME (Umgebungsvariablen, nicht in der Datenbank).
- Gespeicherte Vorlagen: komplette Formularwerte, wie beim Export ("Save Configuration").
"""
import json

from django.conf import settings as _settings
from django.http import JsonResponse

from .models import ConfigTemplate
from .twofa import requires_2fa

# Felder, die nie in einer Vorlage landen sollen
EXCLUDED_KEYS = {'csrfmiddlewaretoken', 'sh_secret_field'}
MAX_NAME = 100


def _admin_only(view):
    def wrapper(request, *args, **kwargs):
        user = request.user
        if not (user.is_authenticated and user.is_staff):
            return JsonResponse({'error': 'Nur für Administratoren.'}, status=403)
        if requires_2fa(user) and not user.is_verified():
            return JsonResponse({'error': 'Bitte zuerst mit 2FA anmelden.'}, status=403)
        return view(request, *args, **kwargs)
    wrapper.__name__ = view.__name__
    return wrapper


def builtin_template():
    data = {
        'serverIP': _settings.DEFAULT_SERVER,
        'key': _settings.DEFAULT_KEY,
        'apiServer': _settings.DEFAULT_API,
        'compname': _settings.DEFAULT_COMPNAME,
        'appname': _settings.DEFAULT_APPNAME,
    }
    data = {k: v for k, v in data.items() if v}
    if not data:
        return None
    label = 'Mein Server' + (' (%s)' % _settings.DEFAULT_SERVER if _settings.DEFAULT_SERVER else '')
    return {'id': 'builtin', 'name': label, 'partial': True, 'data': data}


@_admin_only
def list_templates(request):
    items = []
    builtin = builtin_template()
    if builtin:
        items.append({'id': 'builtin', 'name': builtin['name'], 'builtin': True})
    for t in ConfigTemplate.objects.all():
        items.append({'id': t.pk, 'name': t.name, 'builtin': False})
    return JsonResponse({'templates': items})


@_admin_only
def get_template(request):
    tid = request.GET.get('id', '')
    if tid == 'builtin':
        builtin = builtin_template()
        if builtin is None:
            return JsonResponse({'error': 'Keine Vorgaben gesetzt.'}, status=404)
        return JsonResponse(builtin)
    t = ConfigTemplate.objects.filter(pk=tid).first() if tid.isdigit() else None
    if t is None:
        return JsonResponse({'error': 'Vorlage nicht gefunden.'}, status=404)
    return JsonResponse({'id': t.pk, 'name': t.name, 'partial': False, 'data': t.data})


@_admin_only
def save_template(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST erwartet.'}, status=405)
    try:
        body = json.loads(request.body)
    except (ValueError, TypeError):
        return JsonResponse({'error': 'Ungültiges JSON.'}, status=400)
    name = str(body.get('name', '')).strip()[:MAX_NAME]
    data = body.get('data')
    if not name:
        return JsonResponse({'error': 'Name fehlt.'}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({'error': 'Daten fehlen.'}, status=400)
    data = {k: v for k, v in data.items()
            if k not in EXCLUDED_KEYS and isinstance(v, (str, int, float, bool))}
    t, created = ConfigTemplate.objects.update_or_create(name=name, defaults={'data': data})
    return JsonResponse({'id': t.pk, 'name': t.name, 'created': created})


@_admin_only
def delete_template(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST erwartet.'}, status=405)
    try:
        tid = int(json.loads(request.body).get('id'))
    except (ValueError, TypeError, AttributeError):
        return JsonResponse({'error': 'Ungültige ID.'}, status=400)
    deleted, _ = ConfigTemplate.objects.filter(pk=tid).delete()
    if not deleted:
        return JsonResponse({'error': 'Vorlage nicht gefunden.'}, status=404)
    return JsonResponse({'deleted': True})
