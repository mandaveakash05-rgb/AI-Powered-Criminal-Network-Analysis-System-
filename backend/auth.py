# backend/auth.py
"""Authentication & RBAC utilities for CRIMENEX FastAPI and Streamlit."""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Dict, Optional, Set

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
import httpx
from pydantic import BaseModel

try:
    from jose import JWTError, jwt as jose_jwt  # type: ignore
    HAS_JOSE = True
except ImportError:
    HAS_JOSE = False
    JWTError = Exception  # type: ignore
    jose_jwt = None

# Configuration
IDP_ISSUER_URL = os.getenv("IDP_ISSUER_URL", "https://your-idp.example.com")
CLIENT_ID = os.getenv("CLIENT_ID", "your-client-id")
LOCAL_JWT_SECRET = os.getenv("CRIMENEX_SECRET_KEY", "crimenex-local-intel-secret-2026")
TOKEN_TTL_SECONDS = 8 * 3600

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token", auto_error=False)

ROLE_PERMISSIONS: Dict[str, Set[str]] = {
    "Admin": {
        "view",
        "create_case",
        "edit_case",
        "delete_case",
        "edit_person",
        "upload_evidence",
        "review_evidence",
        "review_ai",
        "verify_nlp",
        "export_report",
        "manage_users",
        "backup_db",
    },
    "Lead Investigator": {
        "view",
        "create_case",
        "edit_case",
        "delete_case",
        "edit_person",
        "upload_evidence",
        "review_evidence",
        "review_ai",
        "verify_nlp",
        "export_report",
        "backup_db",
    },
    "Analyst": {
        "view",
        "create_case",
        "edit_case",
        "edit_person",
        "upload_evidence",
        "review_ai",
        "verify_nlp",
        "export_report",
    },
    "Reviewer": {
        "view",
        "review_evidence",
        "review_ai",
        "verify_nlp",
        "export_report",
    },
}


class TokenData(BaseModel):
    email: Optional[str] = None
    sub: Optional[str] = None
    username: Optional[str] = None
    role: str = "Analyst"


def has_permission(role: str, permission: str) -> bool:
    """Check whether a given role holds the requested permission."""
    return permission in ROLE_PERMISSIONS.get(role, set())


def hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
    """Hash a password with PBKDF2-HMAC-SHA256 and a random 16-byte hex salt."""
    used_salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        used_salt.encode("utf-8"),
        120_000,
    ).hex()
    return digest, used_salt


def verify_password(password: str, password_hash: str, salt: str) -> bool:
    """Constant-time verification of a password against stored PBKDF2 hash."""
    computed, _ = hash_password(password, salt=salt)
    return hmac.compare_digest(computed, password_hash)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_local_token(username: str, role: str, email: Optional[str] = None) -> str:
    """Create a signed HMAC-SHA256 JWT token for local CRIMENEX sessions."""
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    payload = _b64url_encode(
        json.dumps(
            {
                "sub": username,
                "username": username,
                "role": role,
                "email": email or f"{username}@crimenex.local",
                "exp": int(time.time()) + TOKEN_TTL_SECONDS,
            }
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(LOCAL_JWT_SECRET.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def verify_local_token(token: str) -> Optional[TokenData]:
    """Verify a locally issued HMAC-SHA256 JWT token."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(
            LOCAL_JWT_SECRET.encode("utf-8"), signing_input, hashlib.sha256
        ).digest()
        if not hmac.compare_digest(_b64url_decode(sig_b64), expected_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return TokenData(
            email=payload.get("email"),
            sub=payload.get("sub"),
            username=payload.get("username"),
            role=payload.get("role", "Analyst"),
        )
    except Exception:
        return None


_JWKS = None


async def get_jwks() -> dict:
    """Fetch the JSON Web Key Set from the configured external IdP."""
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{IDP_ISSUER_URL}/.well-known/jwks.json", timeout=5)
        resp.raise_for_status()
        return resp.json()


async def verify_token(token: str) -> TokenData:
    """Validate local HMAC token first, then optional external IdP OIDC token."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    local_data = verify_local_token(token)
    if local_data is not None:
        return local_data

    if HAS_JOSE and jose_jwt is not None:
        global _JWKS
        try:
            if _JWKS is None:
                _JWKS = await get_jwks()
            unverified_header = jose_jwt.get_unverified_header(token)
            kid = unverified_header.get("kid")
            key = next((k for k in _JWKS["keys"] if k["kid"] == kid), None)
            if key is None:
                raise JWTError("Unable to find matching JWK")
            payload = jose_jwt.decode(
                token,
                key,
                algorithms=key["alg"],
                audience=CLIENT_ID,
                issuer=IDP_ISSUER_URL,
            )
            return TokenData(
                email=payload.get("email"),
                sub=payload.get("sub"),
                username=payload.get("preferred_username") or payload.get("sub"),
                role=payload.get("role", "Analyst"),
            )
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(token: Optional[str] = Depends(oauth2_scheme)) -> TokenData:
    """FastAPI dependency returning authenticated user details."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return await verify_token(token)
