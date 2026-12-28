"""Пароли, JWT-токены и проверка прав."""

from datetime import timedelta

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.database import get_db
from app.models import Role, User, utcnow

pwd_context = CryptContext(
    schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=config.BCRYPT_ROUNDS
)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")
optional_oauth2 = OAuth2PasswordBearer(tokenUrl="login", auto_error=False)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    if len(password.encode()) > 72 or "\x00" in password:
        return False
    return pwd_context.verify(password, hashed_password)


# Хеш для несуществующих пользователей: ответ занимает столько же времени,
# поэтому по задержке нельзя узнать, есть ли такой логин.
_DUMMY_HASH = get_password_hash("dummy-password")


def authenticate(db: Session, username: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.username == username))
    if user is None or not user.hashed_password:
        verify_password(password, _DUMMY_HASH)
        return None
    return user if verify_password(password, user.hashed_password) else None


def _create_token(user: User, kind: str, lifetime: timedelta) -> str:
    payload = {
        "sub": user.username,
        "role": user.role.value,
        "type": kind,
        "exp": utcnow() + lifetime,
    }
    return jwt.encode(payload, config.SECRET_KEY, algorithm=config.ALGORITHM)


def create_access_token(user: User, lifetime: timedelta | None = None) -> str:
    lifetime = lifetime or timedelta(minutes=config.ACCESS_TOKEN_MINUTES)
    return _create_token(user, "access", lifetime)


def create_refresh_token(user: User) -> str:
    return _create_token(user, "refresh", timedelta(days=config.REFRESH_TOKEN_DAYS))


def user_from_token(db: Session, token: str, kind: str = "access") -> User:
    error = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Токен недействителен или истёк",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, config.SECRET_KEY, algorithms=[config.ALGORITHM])
    except JWTError:
        raise error
    if payload.get("type") != kind:
        raise error
    user = db.scalar(select(User).where(User.username == payload.get("sub")))
    if user is None:
        raise error
    return user


def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> User:
    return user_from_token(db, token)


def get_optional_user(
    token: str | None = Depends(optional_oauth2), db: Session = Depends(get_db)
) -> User | None:
    """Для открытых страниц: гость тоже получает ответ, но видит меньше."""
    return user_from_token(db, token) if token else None


LEVELS = {Role.USER: 0, Role.MODERATOR: 1, Role.ADMIN: 2}


def has_role(user: User | None, role: Role) -> bool:
    return user is not None and LEVELS[user.role] >= LEVELS[role]


def require_role(role: Role):
    """Фабрика зависимостей: пускает указанную роль и все роли выше.

    Роль берётся из базы, а не из токена: если админ понизил пользователя,
    старый токен уже не даёт прежних прав.
    """

    def dependency(user: User = Depends(get_current_user)) -> User:
        if not has_role(user, role):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Недостаточно прав")
        return user

    return dependency
