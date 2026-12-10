from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy import select

from backend.database import get_engine, users
from backend.tokens import verified_account_id


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())],
):
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid access token.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        account_id = verified_account_id(credentials.credentials)
    except (InvalidTokenError, ValueError, TypeError, OverflowError) as error:
        raise unauthorized from error

    statement = select(users.c.id, users.c.email, users.c.role).where(users.c.id == account_id)
    with get_engine().connect() as connection:
        account = connection.execute(statement).one_or_none()
    if account is None:
        raise unauthorized
    return account


def require_admin(account=Depends(get_current_user)):
    if account.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )
    return account
