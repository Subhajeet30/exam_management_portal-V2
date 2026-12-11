@echo off
cd /d %~dp0
call .venv\Scripts\activate
celery -A backend.celery_app.celery worker --loglevel=info --pool=solo
