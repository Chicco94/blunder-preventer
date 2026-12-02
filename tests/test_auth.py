from __future__ import annotations

import pytest

from blunder_preventer.auth import AuthenticationError, authenticated_user


def test_authenticated_user_requires_login_and_allowlisted_verified_email() -> None:
    claims = {
        "iss": "https://accounts.google.com",
        "sub": "google-subject",
        "email": "Alice@example.com",
        "email_verified": True,
        "name": "Alice",
    }

    identity = authenticated_user(claims, "alice@example.com", True)

    assert identity.account_id == "https://accounts.google.com|google-subject"
    assert identity.email == "alice@example.com"
    assert identity.display_name == "Alice"

    with pytest.raises(AuthenticationError, match="non è autorizzato"):
        authenticated_user(claims, "bob@example.com", True)
    with pytest.raises(AuthenticationError, match="Accedi con Google"):
        authenticated_user(claims, "alice@example.com", False)
    with pytest.raises(AuthenticationError, match="non è verificata"):
        authenticated_user(
            {**claims, "email_verified": False}, "alice@example.com", True
        )


def test_authenticated_user_fails_closed_without_allowlist_or_stable_subject() -> None:
    claims = {
        "iss": "https://accounts.google.com",
        "sub": "google-subject",
        "email": "alice@example.com",
        "email_verified": True,
    }

    with pytest.raises(AuthenticationError, match="non è ancora configurato"):
        authenticated_user(claims, "", True)
    with pytest.raises(AuthenticationError, match="identità valida"):
        authenticated_user({**claims, "sub": ""}, "alice@example.com", True)
