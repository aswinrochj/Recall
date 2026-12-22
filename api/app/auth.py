"""Sign-in with a college Google account, sessions, and roles.

Flow: /auth/login -> Google -> /auth/callback. We check the email domain, create or update
the user, and keep only the user id in a signed session cookie (Starlette SessionMiddleware).
"""

from datetime import UTC, datetime
from typing import Annotated

from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.models import Role, User
from app.observability import LOGIN_LIMIT

router = APIRouter(prefix="/auth", tags=["auth"])

oauth = OAuth()
_settings = get_settings()
oauth.register(
    name="google",
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_id=_settings.google_client_id,
    client_secret=_settings.google_client_secret,
    client_kwargs={"scope": "openid email profile"},
)


# ---------- Pure rules (unit-tested without a database) ----------


def is_allowed_email(email: str, email_verified: bool, allowed_domain: str) -> bool:
    """Only verified addresses on exactly the college domain (no look-alike subdomains)."""
    if not (email and email_verified and allowed_domain):
        return False
    local, _, domain = email.strip().lower().rpartition("@")
    return bool(local) and domain == allowed_domain.strip().lower()


def role_for(email: str, admin_emails: list[str]) -> Role:
    return Role.admin if email.strip().lower() in admin_emails else Role.student


# ---------- Helpers ----------


def upsert_user(db: Session, email: str, name: str, settings: Settings) -> User:
    email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email, name=name, role=role_for(email, settings.admin_emails))
        db.add(user)
    else:
        user.name = name or user.name
        # Emails listed in ADMIN_EMAILS are always admins; other roles are managed in the app.
        if role_for(email, settings.admin_emails) == Role.admin:
            user.role = Role.admin
    user.last_login_at = datetime.now(UTC)
    db.commit()
    db.refresh(user)
    return user


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: str


# ---------- Dependencies ----------


def get_current_user(request: Request, db: Annotated[Session, Depends(get_db)]) -> User:
    user_id = request.session.get("uid")
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in")
    return user


def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    if user.role != Role.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admins only")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
AdminUser = Annotated[User, Depends(require_admin)]


# ---------- Routes ----------


@router.get("/login", dependencies=[Depends(LOGIN_LIMIT)])
async def login(request: Request, settings: Annotated[Settings, Depends(get_settings)]):
    if not settings.google_enabled:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Google sign-in not configured")
    # `hd` makes Google show only accounts of the college domain (a hint, not a check).
    return await oauth.google.authorize_redirect(
        request, settings.oauth_redirect_url, hd=settings.allowed_email_domain
    )


@router.get("/callback", name="auth_callback")
async def callback(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    try:
        token = await oauth.google.authorize_access_token(request)
    except OAuthError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Google sign-in failed") from exc
    info = token.get("userinfo") or {}
    email = info.get("email", "")
    if not is_allowed_email(email, bool(info.get("email_verified")), settings.allowed_email_domain):
        return RedirectResponse(f"{settings.web_url}/?error=domain", status_code=303)
    user = upsert_user(db, email, info.get("name", ""), settings)
    request.session.clear()
    request.session["uid"] = user.id
    return RedirectResponse(f"{settings.web_url}/dashboard", status_code=303)


class DevLoginIn(BaseModel):
    email: str = Field(max_length=320)
    name: str = Field(default="", max_length=200)


@router.post("/dev-login", response_model=UserOut, dependencies=[Depends(LOGIN_LIMIT)])
def dev_login(
    body: DevLoginIn,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    """Local development only: sign in as any email on the allowed domain without Google."""
    if not settings.dev_login_enabled or settings.environment == "production":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    if not is_allowed_email(body.email, True, settings.allowed_email_domain):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Use your college email")
    user = upsert_user(db, body.email, body.name, settings)
    request.session.clear()
    request.session["uid"] = user.id
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request) -> None:
    request.session.clear()


@router.get("/config")
def auth_config(settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    """Which sign-in options the web app should show (public, no secrets)."""
    return {
        "google_enabled": settings.google_enabled,
        "dev_login_enabled": settings.dev_login_enabled and settings.environment != "production",
        "email_domain": settings.allowed_email_domain,
    }


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    return user
