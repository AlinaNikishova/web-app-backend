# POSTER API

Серверная часть системы для медиаотдела IT-сообщества. Собирает в одном месте
контент-план, задачи исполнителям, правки к материалам и отчёты по публикациям.

**Стек:** Python 3.14, FastAPI, SQLAlchemy 2, Pydantic 2, Alembic, PostgreSQL или SQLite,
Docker, pytest.

## Возможности

- регистрация, вход по JWT, обновление токена;
- роли: исполнитель (`user`), SMM-редактор (`moderator`), руководитель (`admin`);
- публикации: черновик, выход, мягкое удаление и восстановление;
- рубрики, задачи со статусами, правки;
- страницы, фильтры, сортировка, поиск, лента с курсором;
- фоновые письма (имитация, пишутся в лог) и отчёты в файл.

## Запуск на Windows

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env
alembic upgrade head
python seed.py
uvicorn app.main:app --reload
```

На Linux и macOS окружение включается командой `source .venv/bin/activate`,
а файл копируется командой `cp .env.example .env`.

`seed.py` добавляет пользователей `admin`, `editor`, `designer` и печатает их общий пароль.
Свой пароль можно задать переменной `SEED_PASSWORD`.

- Swagger: http://localhost:8000/docs (кнопка **Authorize** для входа)
- ReDoc: http://localhost:8000/redoc

## Запуск в Docker

В `.env` заполните `SECRET_KEY` и `POSTGRES_PASSWORD` (буквы и цифры), затем:

```powershell
docker compose up --build
docker compose exec api python seed.py
```

Миграции применяются сами. Для сервера есть `docker-compose.prod.yml`.

## Примеры запросов

```bash
# Вход
curl -X POST localhost:8000/login -d "username=editor&password=ПАРОЛЬ"

# Новый черновик
curl -X POST localhost:8000/publications/ \
  -H "Authorization: Bearer ТОКЕН" -H "Content-Type: application/json" \
  -d '{"title": "Анонс лекции", "content": "Ждём вас в среду", "tags": ["анонс"]}'

# Вышедшие публикации по алфавиту
curl "localhost:8000/publications/?status=published&sort_by=title&order=asc&page=1&size=10"
```

## Основные эндпоинты

| Метод и путь | Что делает | Кому доступно |
|---|---|---|
| `POST /users/` | регистрация | всем |
| `POST /login`, `POST /refresh` | выдача токенов | всем |
| `GET /users/me` | текущий пользователь | после входа |
| `GET /publications/` | список с фильтрами | гостю только вышедшие |
| `GET /publications/search?q=` | поиск | гостю только вышедшие |
| `POST /publications/` | создать черновик, не больше 10 | после входа |
| `PUT`, `PATCH /publications/{id}` | изменить черновик | автору, админу |
| `PATCH /publications/{id}/publish` | опубликовать | редактору, админу |
| `DELETE /publications/{id}` | мягко удалить | автору черновика, редактору, админу |
| `POST /publications/{id}/restore` | восстановить | админу |
| `POST /publications/{id}/tasks` | поставить задачу | редактору, админу |
| `PATCH /tasks/{id}/status` | сменить статус | исполнителю задачи, редактору |
| `POST /publications/{id}/comments` | оставить правку | после входа |
| `POST /publications/{id}/report` | отчёт в фоне | автору, редактору, админу |
| `GET /users/`, `PATCH /users/{id}/role` | пользователи и роли | админу |
| `GET /admin/stats` | статистика | админу |

## Схема базы данных

```mermaid
erDiagram
    USERS ||--o{ PUBLICATIONS : "пишет"
    USERS ||--o{ TASKS : "выполняет"
    USERS ||--o{ COMMENTS : "оставляет"
    PUBLICATIONS ||--o{ TASKS : "содержит"
    PUBLICATIONS ||--o{ COMMENTS : "получает"
    PUBLICATIONS ||--o{ PUBLICATION_TAGS : ""
    TAGS ||--o{ PUBLICATION_TAGS : ""
```

## Структура

```
app/main.py          приложение, CORS, журнал запросов
app/config.py        настройки из .env
app/database.py      подключение к базе
app/models.py        таблицы SQLAlchemy
app/schemas.py       схемы и проверки Pydantic
app/auth.py          пароли, JWT, роли
app/crud.py          запросы и правила публикаций
app/background.py    письма, отчёты, очистка
app/routers/         эндпоинты
migrations/          миграции Alembic
tests/               тесты
docs/                отчёт, вопросы к защите, проверка CORS
```

## Тесты

```powershell
pytest --cov=app
flake8 app tests migrations seed.py
black --check app tests migrations seed.py
```

Те же проверки и запуск в Docker с PostgreSQL выполняет GitHub Actions.

## Проверка CORS

При работающем API запустите `python -m http.server 5500 --directory docs`
и откройте http://localhost:5500/test_cors.html

## Деплой на Render

1. Render → **New** → **Blueprint** → выберите репозиторий. Настройки лежат в `render.yaml`.
2. После этого каждый успешно проверенный коммит в `main` разворачивается сам.
