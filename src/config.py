# -*- coding: utf-8 -*-
"""Application configuration and user-provided source endpoints."""

import json
import sys
from pathlib import Path
from urllib.parse import urlsplit


APP_NAME = "CPC\u96fb\u8166\u4f30\u50f9"
APP_VERSION = "1.0.2"

if getattr(sys, "frozen", False):
    BASE = Path(sys.executable).resolve().parent
else:
    BASE = Path(__file__).resolve().parent.parent
DATA_DIR = BASE / "data"
SETTINGS_PATH = DATA_DIR / "settings.json"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

CACHE_HTML = DATA_DIR / "catalog_cache.html"
CACHE_AJAX = DATA_DIR / "prices_cache.txt"
CACHE_JSON = DATA_DIR / "products.json"

SPECIAL = {99999, 99998}

SYMBOLS = {
    "\u2764": "\u5c08\u696d",
    "\u2197": "\u7570\u52d5",
    "\u2198": "\u7570\u52d5",
    "\u71b1\u8ce3": "\u71b1\u8ce3",
    "\u25c6": "\u63a8\u85a6",
    "\u2605": "\u71b1\u9580",
}


def read_urls():
    """Read the two source endpoints saved by the Settings dialog."""
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return "", ""
    except (OSError, ValueError):
        return "", ""
    if not isinstance(data, dict):
        return "", ""
    values = (data.get("catalog_url"), data.get("prices_url"))
    return tuple(value.strip() if isinstance(value, str) else "" for value in values)


def valid_url(value):
    """Accept only complete HTTP(S) URLs for a source endpoint."""
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = urlsplit(value.strip())
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def save_urls(catalog_url, prices_url):
    """Validate and save both source endpoints."""
    if not valid_url(catalog_url) or not valid_url(prices_url):
        raise ValueError("\u5169\u500b\u7db2\u5740\u90fd\u5fc5\u9808\u662f\u6709\u6548\u7684 HTTP \u6216 HTTPS \u7db2\u5740\u3002")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(
        json.dumps(
            {"catalog_url": catalog_url.strip(), "prices_url": prices_url.strip()},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
