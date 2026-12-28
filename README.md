# POSTER API

Серверная часть системы для медиаотдела IT-сообщества.

## Запуск (Windows)

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Документация: http://127.0.0.1:8000/docs
