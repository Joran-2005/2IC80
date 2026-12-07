#!/usr/bin/env python3
"""
Shared helpers for the SupportHub PoCs.
2IC80 penetration test | authorized self-assessment

The SupportHub server is always running (the group's Pi, published on its
Tailscale address per source/compose.yaml). These PoCs target it over HTTP by
default; pass --url to point at a different instance, e.g. a local Docker one
at http://127.0.0.1:3001.

    from poc_common import DEFAULT_URL, req, login, register, whoami
"""
import json
import urllib.error, urllib.request

DEFAULT_URL = "http://100.99.139.41:3001"  # the Pi, from source/compose.yaml
DEMO_PASSWORD = "Demo123!"


def req(method, url, token=None, body=None):
    """Minimal JSON HTTP client. Returns (status_code, parsed_json_or_text)."""
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=15) as resp:
            raw, code = resp.read(), resp.status
    except urllib.error.HTTPError as e:
        raw, code = e.read(), e.code
    try:
        return code, json.loads(raw.decode() or "null")
    except Exception:
        return code, raw.decode("utf-8", "replace")


def login(base, email, password=DEMO_PASSWORD):
    code, d = req("POST", base + "/api/auth/login", body={"email": email, "password": password})
    if code != 200:
        raise RuntimeError("login failed for %s: %s %s" % (email, code, d))
    return d["token"]


def register(base, email, name, password=DEMO_PASSWORD):
    return req("POST", base + "/api/auth/register",
               body={"email": email, "name": name, "password": password})


def whoami(base, token):
    """Return the caller's own user_id (via /api/me)."""
    code, d = req("GET", base + "/api/me", token=token)
    return d["user"]["user_id"] if code == 200 else None
