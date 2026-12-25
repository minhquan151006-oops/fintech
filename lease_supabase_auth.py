"""Per-Streamlit-session Supabase Auth helpers using a publishable/anon key."""
from __future__ import annotations

from typing import Any


class SupabaseAuthError(RuntimeError):
    pass


def create_auth_client(supabase_url: str, publishable_key: str):
    if not supabase_url or not publishable_key:
        raise SupabaseAuthError("Configure SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY.")
    try:
        from supabase import create_client
    except ImportError as exc:
        raise SupabaseAuthError(
            "The Supabase Python SDK could not be imported in this Streamlit runtime. "
            "Confirm that the app is using the repository-root requirements.txt, "
            "then reboot the app to reinstall dependencies. "
            f"Import detail: {type(exc).__name__}: {exc}"
        ) from exc
    # Do not cache this client globally: each Streamlit browser session has its own JWT.
    return create_client(supabase_url.rstrip("/"), publishable_key)


def session_tokens(session: Any) -> dict[str, str]:
    if session is None:
        return {}
    return {
        "access_token": str(getattr(session, "access_token", "") or ""),
        "refresh_token": str(getattr(session, "refresh_token", "") or ""),
    }


def sign_in_with_password(supabase_url: str, publishable_key: str, email: str, password: str):
    client = create_auth_client(supabase_url, publishable_key)
    try:
        response = client.auth.sign_in_with_password({
            "email": email.strip(),
            "password": password,
        })
    except Exception as exc:
        raise SupabaseAuthError("Email or password was not accepted. Check the credentials and email confirmation.") from exc
    if not response.session or not response.user:
        raise SupabaseAuthError("Supabase did not return an authenticated session.")
    return client, response.user, session_tokens(response.session)


def sign_up_with_password(
    supabase_url: str,
    publishable_key: str,
    email: str,
    password: str,
    email_redirect_to: str | None = None,
):
    client = create_auth_client(supabase_url, publishable_key)
    credentials = {
        "email": email.strip(),
        "password": password,
    }
    if email_redirect_to:
        credentials["options"] = {"email_redirect_to": email_redirect_to}
    try:
        response = client.auth.sign_up(credentials)
    except Exception as exc:
        raise SupabaseAuthError(
            "Could not create the account. Check the email, password and Supabase Auth settings."
        ) from exc
    if response.session and response.user:
        return client, response.user, session_tokens(response.session), True
    return client, response.user, {}, False


def resend_signup_confirmation(
    supabase_url: str,
    publishable_key: str,
    email: str,
    email_redirect_to: str | None = None,
):
    """Request a fresh signup-confirmation email using the app's current URL."""
    client = create_auth_client(supabase_url, publishable_key)
    credentials = {
        "type": "signup",
        "email": email.strip(),
    }
    if email_redirect_to:
        credentials["options"] = {"email_redirect_to": email_redirect_to}
    try:
        return client.auth.resend(credentials)
    except Exception as exc:
        raise SupabaseAuthError(
            "Could not resend the confirmation email. Check that this address has a pending signup and try again."
        ) from exc


def restore_session(
    supabase_url: str,
    publishable_key: str,
    access_token: str,
    refresh_token: str,
):
    client = create_auth_client(supabase_url, publishable_key)
    try:
        response = client.auth.set_session(access_token, refresh_token)
        session = getattr(response, "session", None)
        if session is None:
            session = client.auth.get_session()
        user_response = client.auth.get_user()
        user = getattr(user_response, "user", None)
        if not user:
            raise SupabaseAuthError("The saved session is no longer valid. Please sign in again.")
        return client, user, session_tokens(session)
    except SupabaseAuthError:
        raise
    except Exception as exc:
        raise SupabaseAuthError("Your Supabase session expired. Please sign in again.") from exc


def sign_out(client) -> None:
    try:
        client.auth.sign_out()
    except Exception:
        # Clearing the browser session is still required even if the remote sign-out fails.
        pass
