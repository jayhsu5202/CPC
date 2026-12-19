# -*- coding: utf-8 -*-
"""Fetch the configured catalog page and live-price endpoint."""

import time

import requests


from . import config


def _decode_site(body: bytes) -> str:
    """Decode the source page using the original CP950-compatible format."""
    try:
        return body.decode("cp950")
    except UnicodeDecodeError:
        pass
    text = body.decode("cp950", errors="replace")
    replaced = text.count("\ufffd")
    if replaced and replaced / max(len(text), 1) > 0.02:
        raise ValueError("\u4f86\u6e90\u8cc7\u6599\u7de8\u78bc\u7570\u5e38\uff0c\u672a\u5957\u7528\u8cc7\u6599\uff1b\u8acb\u91cd\u65b0\u66f4\u65b0\u3002") from None
    return text


def _get(url, params=None, timeout=30, use_cache=False, cache=None, headers=None):
    """GET a source endpoint, with the existing UTF-8 cache behavior."""
    if use_cache and cache is not None and cache.exists():
        return cache.read_text(encoding="utf-8")
    request_headers = {"User-Agent": config.UA, "Accept-Language": "zh-TW,zh;q=0.9"}
    if headers:
        request_headers.update(headers)
    response = requests.get(url, params=params, headers=request_headers, timeout=timeout)
    response.raise_for_status()
    text = _decode_site(response.content)
    if cache is not None:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        cache.write_text(text, encoding="utf-8")
    return text


def fetch_catalog(url, timeout=30, use_cache=False):
    """Fetch the configured catalog HTML."""
    return _get(url, use_cache=use_cache, cache=config.CACHE_HTML, timeout=timeout)


def fetch_prices(url, catalog_url, html, timeout=30, use_cache=False):
    """Fetch live prices using the catalog page timestamp and Referer."""
    import re

    match = re.search(r"Itime\s+value='(\d+)'", html)
    ftime = match.group(1) if match else str(int(time.time()))
    return _get(
        url,
        params={"Duty": 1, "ftime": ftime},
        use_cache=use_cache,
        cache=config.CACHE_AJAX,
        timeout=timeout,
        headers={"X-Requested-With": "XMLHttpRequest", "Referer": catalog_url},
    )
