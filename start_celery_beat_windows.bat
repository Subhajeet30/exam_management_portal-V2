@echo off
cd /d %~dp0
call .venv\Scripts\activate
celery -A backend.celery_app.celery beat --loglevel=info
