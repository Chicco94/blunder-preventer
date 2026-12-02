"""Authentication identity helpers for the Streamlit OIDC login."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


class AuthenticationError(ValueError):
    """Raised when an OIDC identity is missing or not authorized."""


@dataclass(frozen=True)
class AuthenticatedUser:
    account_id: str
    email: str
    display_name: str


def authenticated_user(
    claims: Mapping[str, object],
    allowed_emails: str,
    is_logged_in: bool,
) -> AuthenticatedUser:
    if not is_logged_in:
        raise AuthenticationError("Accedi con Google per continuare.")

    allowlist = {
        email.strip().casefold()
        for email in allowed_emails.split(",")
        if email.strip()
    }
    if not allowlist:
        raise AuthenticationError("L'accesso non è ancora configurato dall'amministratore.")

    email = str(claims.get("email", "")).strip().casefold()
    if claims.get("email_verified") is not True:
        raise AuthenticationError("L'email dell'account Google non è verificata.")
    if email not in allowlist:
        raise AuthenticationError("Questo account Google non è autorizzato.")

    issuer = str(claims.get("iss", "")).strip().rstrip("/")
    subject = str(claims.get("sub", "")).strip()
    if not issuer or not subject:
        raise AuthenticationError("Google non ha restituito un'identità valida.")

    display_name = str(claims.get("name", "")).strip() or email
    return AuthenticatedUser(
        account_id=f"{issuer}|{subject}",
        email=email,
        display_name=display_name,
    )
