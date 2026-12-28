"""Служебные эндпоинты и учебные примеры из практики №2."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.config import APP_NAME
from app.team import TEAM

router = APIRouter()


class Item(BaseModel):
    name: str
    price: float
    tax: float | None = None


class ItemWithTotal(Item):
    total: float


@router.get("/", tags=["Служебное"], summary="Приветствие")
def read_root():
    return {"message": "Hello World"}


@router.get("/about", tags=["Служебное"], summary="О команде")
def about():
    return TEAM


@router.get("/status", tags=["Служебное"], summary="Состояние приложения")
def status():
    return {"status": "ok", "app_name": APP_NAME}


@router.get("/items/{item_id}", tags=["Учебные примеры"], summary="Вернуть номер")
def read_item(item_id: int):
    return {"item_id": item_id}


@router.post(
    "/items/",
    response_model=ItemWithTotal,
    tags=["Учебные примеры"],
    summary="Посчитать стоимость",
)
def create_item(item: Item):
    return {**item.model_dump(), "total": item.price + (item.tax or 0)}
