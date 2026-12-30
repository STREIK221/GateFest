# GateFest · GateInc

Планирование фестиваля технологий и цифрового творчества. Промежуточная серверная версия для разработки на macOS с Python 3.15 и uv.

    uv venv
    uv pip install -r requirements.txt
    source .venv/bin/activate
    alembic upgrade head
    alembic check
    python -m pytest -q
    ruff check backend
    uvicorn backend.main:app --host 127.0.0.1

Проверка http://127.0.0.1:8000/api/health, остановка Ctrl+C. Для POST, PUT, DELETE передавайте заголовок X-GateFest со значением 1. Учетные записи тестов создаются только во временной БД. Публичная регистрация выдаёт роль посетителя.

[Матрица](docs/requirements.md) · [План и ограничения](docs/PLAN.md). Установщик, агентная сборка, видео и экспериментальные результаты ещё не готовы.
