"""Точка входа приложения POSTER."""

import os

from dotenv import load_dotenv
from fastapi import FastAPI
from pydantic import BaseModel

from app.team import TEAM

load_dotenv()
APP_NAME = os.getenv("APP_NAME", "POSTER API")

app = FastAPI(title=APP_NAME, version="0.2.0")


class Item(BaseModel):
    name: str
    price: float
    tax: float | None = None


@app.get("/")
def read_root():
    return {"message": "Hello World"}


@app.get("/about")
def about():
    return TEAM


@app.get("/status")
def status():
    return {"status": "ok", "app_name": APP_NAME}


@app.get("/items/{item_id}")
def read_item(item_id: int):
    return {"item_id": item_id}


@app.post("/items/")
def create_item(item: Item):
    return {**item.model_dump(), "total": item.price + (item.tax or 0)}


@app.get("/users/")
def read_users(name: str | None = None, age: int | None = None):
    return {"name": name, "age": age, "app_name": APP_NAME}
