"""Точка входа приложения POSTER."""

from fastapi import FastAPI

app = FastAPI(
    title="POSTER API",
    description="Контент-план и задачи медиаотдела IT-сообщества",
    version="0.1.0",
)


@app.get("/")
def read_root():
    return {"message": "Hello World"}
