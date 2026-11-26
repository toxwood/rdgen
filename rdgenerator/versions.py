"""Ermittelt die waehlbaren RustDesk-Versionen aus den GitHub-Releases.

Im Formular erscheinen "nightly" (master) sowie die aktuellste stabile Version
und die davor liegenden (Anzahl per RUSTDESK_VERSION_COUNT, Standard 4 = aktuellste + 3).
Die Liste wird zwischengespeichert. Ist GitHub nicht erreichbar, gilt die
zuletzt erfolgreich geladene Liste bzw. RUSTDESK_FALLBACK_VERSIONS.
"""
import logging
import re
import threading
import time

import requests
from django.conf import settings as _settings

logger = logging.getLogger(__name__)

RELEASES_URL = 'https://api.github.com/repos/rustdesk/rustdesk/releases?per_page=50'
_STABLE_TAG = re.compile(r'^\d+\.\d+\.\d+$')

_lock = threading.Lock()
_cache = {'versions': None, 'fetched': 0.0}


def _version_key(tag):
    return tuple(int(p) for p in tag.split('.'))


def _fetch_releases():
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'rdgen'}
    if _settings.GHBEARER:
        headers['Authorization'] = 'Bearer ' + _settings.GHBEARER
    resp = requests.get(RELEASES_URL, headers=headers, timeout=10)
    resp.raise_for_status()
    tags = []
    for rel in resp.json():
        tag = str(rel.get('tag_name', ''))
        if rel.get('draft') or rel.get('prerelease') or not _STABLE_TAG.match(tag):
            continue
        tags.append(tag)
    tags = sorted(set(tags), key=_version_key, reverse=True)
    if not tags:
        raise ValueError('keine stabilen Releases gefunden')
    return tags


def all_stable_versions():
    """Alle bekannten stabilen Versionen, neueste zuerst."""
    if _settings.RUSTDESK_VERSIONS_OFFLINE:
        return sorted(_settings.RUSTDESK_FALLBACK_VERSIONS, key=_version_key, reverse=True)
    now = time.time()
    with _lock:
        cached = _cache['versions']
        if cached and now - _cache['fetched'] < _settings.RUSTDESK_VERSION_CACHE_SECONDS:
            return list(cached)
    try:
        tags = _fetch_releases()
        with _lock:
            _cache['versions'] = tags
            _cache['fetched'] = now
        return list(tags)
    except Exception as exc:  # Netzwerkfehler, Rate-Limit, unerwartete Antwort
        logger.warning('RustDesk-Releases nicht abrufbar, nutze Ersatzliste: %s', exc)
        with _lock:
            if _cache['versions']:
                # alte Liste weiterverwenden, in 5 Minuten erneut versuchen
                _cache['fetched'] = now - _settings.RUSTDESK_VERSION_CACHE_SECONDS + 300
                return list(_cache['versions'])
        return sorted(_settings.RUSTDESK_FALLBACK_VERSIONS, key=_version_key, reverse=True)


def selectable_versions():
    """Stabile Versionen fuer das Formular: aktuellste + die letzten (COUNT-1)."""
    return all_stable_versions()[:_settings.RUSTDESK_VERSION_COUNT]


def version_choices():
    """Choices fuer das Formularfeld: nightly plus die waehlbaren Versionen."""
    return [('master', 'nightly')] + [(v, v) for v in selectable_versions()]


def latest_version():
    versions = selectable_versions()
    return versions[0] if versions else 'master'


def api_version_values():
    """Fuer die API: nightly und alle bekannten stabilen Versionen."""
    return ['master'] + all_stable_versions()


def reset_cache():
    with _lock:
        _cache['versions'] = None
        _cache['fetched'] = 0.0
