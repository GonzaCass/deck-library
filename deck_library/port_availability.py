"""Ports whose latest release has nothing to install on a Deck, and what can be done instead.

The facts come from catalog/port-availability.json, written by tools/port_availability.py. They stop counting for
a project as soon as the catalogue lists a newer release of it or a check finds a package."""
import functools
import json
import pathlib

FILE = pathlib.Path(__file__).resolve().parents[1] / 'catalog' / 'port-availability.json'


@functools.lru_cache(maxsize=1)
def facts() -> dict:
    try:
        found = json.loads(FILE.read_text(encoding='utf-8'))['ports']
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def of(item: dict, cleared=()) -> dict | None:
    """What stands in the way of installing this port, or None when nothing is known to."""
    key = str(item.get('repository', '')).lower()
    value = facts().get(key)
    if not value or key in cleared or item.get('web'):
        return None
    if value.get('seen_at') and float(item.get('release_at') or 0) > value['seen_at'] + 1:
        return None
    return value


def published(item: dict, store) -> bool:
    """Whether the latest release can be installed now. Asks GitHub."""
    from . import ports
    return any(row['latest'] for row in ports.versions(item, store))
