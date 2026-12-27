"""Shared item API protocol for performance and relevance tests."""

import http.client
import json
import math
from contextlib import closing
from urllib.parse import urlsplit


def finite_number(value):
    return type(value) in (float, int) and math.isfinite(value)


def decode(status, raw, mode, top_k):
    """Return mutually exclusive response outcomes and the returned list items."""
    if status != 200:
        return f"http_{status}", []
    try:
        result = json.loads(raw)
        if result["code"] != 200 or result["status"] is not True:
            return "business_error", []
        items = result["data"]["results"]
        if not isinstance(items, list) or len(items) > top_k:
            return "malformed", []
        if not items:
            return "empty", []
        if any(
            not isinstance(item["id"], str) or not item["id"] or not finite_number(item["score"])
            for item in items
        ):
            return "malformed", []
        if len({item["id"] for item in items}) != len(items):
            return "duplicate_items", items
        scores = [item.get("rankScore") for item in items]
        if mode == "cluster" and not all(finite_number(score) for score in scores):
            return "rank_missing", items
        if mode == "standalone" and any(score is not None for score in scores):
            return "unexpected_rank", items
        return "ok", items
    except (ValueError, TypeError, KeyError, OverflowError):
        return "malformed", []


def connection(url, timeout):
    target = urlsplit(url)
    if (
        target.scheme not in ("http", "https")
        or not target.hostname
        or target.username is not None
        or target.path not in ("", "/")
        or target.query
        or target.fragment
    ):
        raise ValueError("Use an HTTP(S) origin without credentials, path or query")
    cls = http.client.HTTPSConnection if target.scheme == "https" else http.client.HTTPConnection
    return cls(target.hostname, target.port, timeout=timeout)


def get(url, path, timeout):
    with closing(connection(url, timeout)) as client:
        client.request("GET", path)
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError(f"{path} returned HTTP {response.status}")
        return response.read()
