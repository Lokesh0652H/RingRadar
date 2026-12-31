"""Deterministic HMAC-SHA256 pseudonymisation for cross-bank account tokens."""

from __future__ import annotations

import hashlib
import hmac


def make_account_token(secret: str, bank_id: str, account_id: str) -> str:
    """Compute a 16-byte (32-hex-char) HMAC-SHA256 token for (bank_id, account_id)."""
    msg = f"{bank_id}:{account_id}".encode()
    digest = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).digest()
    return digest[:16].hex()


def make_key_token(secret: str, account_key: str) -> str:
    """Compute a 16-byte (32-hex-char) HMAC-SHA256 token from 'bank_id:account_id'."""
    digest = hmac.new(secret.encode("utf-8"), account_key.encode("utf-8"), hashlib.sha256).digest()
    return digest[:16].hex()
