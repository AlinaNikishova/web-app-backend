"""Регистрация, вход и управление пользователями."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import auth, background, crud, schemas
from app.database import get_db
from app.models import Comment, Publication, PublicationStatus, Role, Task, User

router = APIRouter()
admin_only = auth.require_role(Role.ADMIN)


@router.post(
    "/users/",
    response_model=schemas.UserOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Пользователи"],
    summary="Зарегистрироваться",
)
def register(
    data: schemas.UserCreate,
    tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Создаёт исполнителя. Пароль хранится только в виде хеша."""
    taken = HTTPException(status.HTTP_400_BAD_REQUEST, "Логин или почта уже заняты")
    exists = db.scalar(
        select(User.id).where(
            or_(User.username == data.username, User.email == data.email)
        )
    )
    if exists:
        raise taken
    user = User(
        username=data.username,
        email=data.email,
        hashed_password=auth.get_password_hash(data.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # тот же логин успели занять одновременно с нами
        db.rollback()
        raise taken
    tasks.add_task(background.send_welcome_email, user.email)
    return user


@router.post("/login", response_model=schemas.TokenPair, tags=["Вход"], summary="Войти")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """Проверяет логин и пароль, выдаёт access- и refresh-токены."""
    user = auth.authenticate(db, form.username, form.password)
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Неверный логин или пароль",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return {
        "access_token": auth.create_access_token(user),
        "refresh_token": auth.create_refresh_token(user),
    }


@router.post(
    "/refresh", response_model=schemas.Token, tags=["Вход"], summary="Обновить токен"
)
def refresh(data: schemas.RefreshRequest, db: Session = Depends(get_db)):
    user = auth.user_from_token(db, data.refresh_token, kind="refresh")
    return {"access_token": auth.create_access_token(user)}


@router.get(
    "/users/me", response_model=schemas.UserOut, tags=["Пользователи"], summary="Я"
)
def me(user: User = Depends(auth.get_current_user)):
    return user


@router.get(
    "/users/",
    response_model=list[schemas.UserOut],
    tags=["Администратор"],
    summary="Все пользователи",
    dependencies=[Depends(admin_only)],
)
def list_users(
    name: str | None = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = select(User).order_by(User.id)
    if name:
        query = query.where(
            func.lower(User.username).contains(name.lower(), autoescape=True)
        )
    return db.scalars(query.offset(skip).limit(limit)).all()


@router.patch(
    "/users/{user_id}/role",
    response_model=schemas.UserOut,
    tags=["Администратор"],
    summary="Изменить роль",
)
def change_role(
    user_id: int,
    data: schemas.RoleUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_only),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
    if user.id == admin.id and data.role != Role.ADMIN:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Нельзя снять права администратора с себя"
        )
    user.role = data.role
    db.commit()
    return user


@router.get(
    "/users/{user_id}/publications",
    response_model=schemas.PublicationPage,
    tags=["Пользователи"],
    summary="Публикации пользователя",
)
def user_publications(
    user_id: int,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User | None = Depends(auth.get_optional_user),
):
    if db.get(User, user_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
    query = crud.filter_publications(crud.visible_publications(user), author_id=user_id)
    return crud.paginate(db, query, page, size)


@router.get(
    "/admin/stats",
    response_model=schemas.Stats,
    tags=["Администратор"],
    summary="Статистика",
    dependencies=[Depends(admin_only)],
)
def stats(db: Session = Depends(get_db)):
    def count(model, *conditions):
        return db.scalar(select(func.count()).select_from(model).where(*conditions))

    active = Publication.is_active
    return {
        "users": count(User),
        "publications": count(Publication, active),
        "drafts": count(
            Publication, active, Publication.status == PublicationStatus.DRAFT
        ),
        "published": count(
            Publication, active, Publication.status == PublicationStatus.PUBLISHED
        ),
        "tasks": count(Task),
        "comments": count(Comment),
        "views": db.scalar(select(func.coalesce(func.sum(Publication.views), 0))),
    }
