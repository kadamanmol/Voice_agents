"""Sign in through a hosted login service that supports OpenID Connect."""

import logging
import os

import httpx2
import voice_store as store
from authlib.integrations.base_client import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from joserfc.errors import JoseError
from voice_store import accounts

from voice_api.access import Db, cookie_name, public_url, secure

log = logging.getLogger("login")
router = APIRouter(prefix="/api/auth")
NEEDED = (
    "PUBLIC_URL",
    "SECRET_KEY",
    "OIDC_ISSUER",
    "OIDC_CLIENT_ID",
    "OIDC_CLIENT_SECRET",
)


def check_settings() -> None:
    """Refuse to start half set up, rather than run without a login."""
    if accounts.local_mode():
        return
    missing = [name for name in NEEDED if not os.environ.get(name)]
    if missing:
        raise RuntimeError(
            f"Missing settings: {', '.join(missing)}. To run on your own computer without a "
            "login, set LOCAL_MODE=1."
        )
    accounts.cipher()  # fails now if SECRET_KEY is not a valid key


def service():
    issuer = os.environ["OIDC_ISSUER"].rstrip("/")
    return OAuth().register(
        "login",
        client_id=os.environ["OIDC_CLIENT_ID"],
        client_secret=os.environ["OIDC_CLIENT_SECRET"],
        server_metadata_url=f"{issuer}/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
    )


@router.get("/login")
async def login(request: Request):
    if accounts.local_mode():
        return RedirectResponse(public_url())
    try:
        return await service().authorize_redirect(request, f"{public_url()}/api/auth/callback")
    except (httpx2.HTTPError, OAuthError):
        log.exception("The login service could not be reached")
        return RedirectResponse(f"{public_url()}/login?problem=service")


@router.get("/callback")
async def callback(request: Request):
    if accounts.local_mode():
        raise HTTPException(404)
    try:
        client = service()
        token = await client.authorize_access_token(request)
        claims = token.get("userinfo")
        if not claims:
            raise OAuthError("missing_id_token")
        if not claims.get("email"):
            claims = dict(claims) | dict(await client.userinfo(token=token))
    except (OAuthError, JoseError, httpx2.HTTPError, ValueError, KeyError):
        log.exception("A sign-in failed")
        return RedirectResponse(f"{public_url()}/login?problem=failed")
    email = claims.get("email")
    if not email:
        return RedirectResponse(f"{public_url()}/login?problem=email")

    with store.connect() as db:
        secret = accounts.sign_in(
            db,
            claims["iss"],
            claims["sub"],
            (claims.get("name") or email)[:100],
            email,
            claims.get("email_verified") is True,
        )
    request.session.clear()
    response = RedirectResponse(public_url())
    response.set_cookie(
        cookie_name(),
        secret,
        max_age=accounts.SESSION_DAYS * 86400,
        httponly=True,
        samesite="lax",
        secure=secure(),
    )
    return response


@router.post("/logout", status_code=204)
def logout(request: Request, db: Db) -> Response:
    if token := request.cookies.get(cookie_name()):
        accounts.sign_out(db, token)
    response = Response(status_code=204)
    response.delete_cookie(cookie_name(), secure=secure(), httponly=True, samesite="lax")
    return response
