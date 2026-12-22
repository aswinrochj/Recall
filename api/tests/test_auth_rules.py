"""Pure sign-in rules: no database needed."""

import pytest

from app.auth import is_allowed_email, role_for
from app.config import DEV_SECRET, Settings
from app.models import Role


@pytest.mark.parametrize(
    ("email", "verified", "allowed"),
    [
        ("student@college.edu", True, True),
        ("Student@College.EDU", True, True),  # case-insensitive
        ("student@college.edu", False, False),  # unverified email
        ("student@gmail.com", True, False),  # other domain
        ("student@evil.college.edu", True, False),  # subdomain is not the college
        ("student@college.edu.evil.com", True, False),  # look-alike suffix
        ("@college.edu", True, False),  # no local part
        ("", True, False),
    ],
)
def test_is_allowed_email(email: str, verified: bool, allowed: bool) -> None:
    assert is_allowed_email(email, verified, "college.edu") is allowed


def test_sign_in_disabled_when_no_domain_configured() -> None:
    assert is_allowed_email("student@college.edu", True, "") is False


def test_role_for_admin_list() -> None:
    admins = ["admin@college.edu"]
    assert role_for("ADMIN@college.edu", admins) == Role.admin
    assert role_for("student@college.edu", admins) == Role.student


def test_admin_emails_parsed_from_comma_string() -> None:
    s = Settings(admin_emails=" A@college.edu, b@college.edu ,")
    assert s.admin_emails == ["a@college.edu", "b@college.edu"]


def test_production_refuses_default_secret() -> None:
    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(environment="production", secret_key=DEV_SECRET)


def test_production_refuses_dev_login() -> None:
    with pytest.raises(ValueError, match="DEV_LOGIN_ENABLED"):
        Settings(environment="production", secret_key="x" * 40, dev_login_enabled=True)


def test_sqlalchemy_url_adds_psycopg_driver() -> None:
    s = Settings(database_url="postgres://u:p@h:5432/d")
    assert s.sqlalchemy_url == "postgresql+psycopg://u:p@h:5432/d"
