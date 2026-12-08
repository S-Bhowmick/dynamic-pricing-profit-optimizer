"""Authorise dashboard sessions using Streamlit's verified OIDC claims."""

import hashlib
import json
import math
import os
import time
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Access:
    role: str
    claims: Mapping[str, object] | None
    reviewer_id: str | None = None


def access_settings(env: Mapping[str, str]) -> tuple[str, dict[str, str]] | None:
    mode = env.get("PRICING_ACCESS_MODE", "demo")
    if mode == "demo":
        return None
    if mode != "oidc":
        raise ValueError("Set PRICING_ACCESS_MODE to demo or oidc.")
    issuer = env.get("PRICING_OIDC_ISSUER", "").strip()
    try:
        roles = json.loads(env.get("PRICING_OIDC_ROLES", "{}"))
    except json.JSONDecodeError as error:
        raise ValueError("Set PRICING_OIDC_ROLES to a JSON object.") from error
    if not issuer or not isinstance(roles, dict) or not roles or any(
        not subject.strip() or role not in ("viewer", "reviewer")
        for subject, role in roles.items()
    ):
        raise ValueError("Configure the OIDC issuer and assign subjects a viewer or reviewer role.")
    return issuer, roles


def authorise(
    settings: tuple[str, dict[str, str]] | None,
    claims: Mapping[str, object] | None,
    now: float,
) -> Access:
    if settings is None:
        return Access("reviewer", None)
    if not claims:
        raise PermissionError("Sign in to open this workspace.")
    issuer, roles = settings
    subject, expiration = claims.get("sub"), claims.get("exp")
    if claims.get("iss") != issuer or not isinstance(subject, str) or subject not in roles:
        raise PermissionError("Your account does not have access to this workspace.")
    if (type(expiration) not in (float, int) or expiration <= now
            or (isinstance(expiration, float) and not math.isfinite(expiration))):
        raise PermissionError("Your login has expired. Sign out and sign back in.")
    source = json.dumps([issuer, subject], separators=(",", ":")).encode()
    identity = "oidc:" + hashlib.sha256(source).hexdigest()
    return Access(roles[subject], claims, identity)


def require_reviewer(access: Access) -> Access:
    """Recheck the server role and token expiry at the time of a review or download."""
    current = authorise(access_settings(os.environ), access.claims, time.time())
    if current.role != "reviewer":
        raise PermissionError("Reviewer access is required.")
    return current
