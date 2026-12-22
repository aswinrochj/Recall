"""Admin: list users and change roles."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import AdminUser, UserOut
from app.db import get_db
from app.models import Role, User

router = APIRouter(prefix="/admin/users", tags=["admin"])
DB = Annotated[Session, Depends(get_db)]


class RoleIn(BaseModel):
    role: Role


@router.get("", response_model=list[UserOut])
def list_users(db: DB, _admin: AdminUser) -> list[User]:
    return list(db.scalars(select(User).order_by(User.created_at.desc())).all())


@router.patch("/{user_id}", response_model=UserOut)
def set_role(user_id: int, body: RoleIn, db: DB, admin: AdminUser) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if user.id == admin.id and body.role != Role.admin:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You can't remove your own admin role")
    user.role = body.role
    db.commit()
    db.refresh(user)
    return user
