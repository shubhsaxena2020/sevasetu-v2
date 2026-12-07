"""Bearer tokens: base64url(JSON claims) + '.' + HMAC-SHA256. Roles decide what a caller may do.

person     a young person (applicant); sub = people.id
poster     a reviewer at an organisation; org_id says which postings they own
organiser  runs drives/hackathons: issues credentials, forms teams; org_id as for poster
admin      ops console, ledger checks

SEVASETU_SECRET signs tokens. Without it a random per-process secret is used (tokens die on restart).
The demo login route exists only while SEVASETU_DEMO_AUTH is not "0".
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Literal

from pydantic import BaseModel

Role = Literal["person", "poster", "organiser", "admin"]
_SECRET = (os.environ.get("SEVASETU_SECRET") or secrets.token_hex(32)).encode()


class Principal(BaseModel):
    sub: str
    role: Role
    org_id: str | None = None
    exp: int


class AuthError(Exception):
    pass


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def sign(p: Principal) -> str:
    body = _b64(json.dumps(p.model_dump(), sort_keys=True, separators=(",", ":")).encode())
    mac = _b64(hmac.new(_SECRET, body.encode(), hashlib.sha256).digest())
    return f"{body}.{mac}"


def issue(sub: str, role: Role, org_id: str | None = None, ttl_s: int = 12 * 3600) -> str:
    return sign(Principal(sub=sub, role=role, org_id=org_id, exp=int(time.time()) + ttl_s))


def verify(token: str) -> Principal:
    try:
        body, mac = token.split(".")
        good = _b64(hmac.new(_SECRET, body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(mac, good):
            raise AuthError("bad signature")
        p = Principal.model_validate_json(_unb64(body))
    except (ValueError, TypeError) as e:
        raise AuthError("malformed token") from e
    if p.exp < time.time():
        raise AuthError("token expired")
    return p


def demo_auth_enabled() -> bool:
    return os.environ.get("SEVASETU_DEMO_AUTH", "1") != "0"
