from celery import Celery
from celery.schedules import crontab
from backend.config import REDIS_URL

celery = Celery("emp", broker=REDIS_URL, backend=REDIS_URL, include=["backend.tasks.jobs"])
celery.conf.update(
    task_serializer="json", accept_content=["json"], result_serializer="json",
    timezone="Asia/Kolkata", enable_utc=True,
    beat_schedule={
        "daily-exam-reminders": {"task": "backend.tasks.jobs.daily_exam_reminders", "schedule": crontab(hour=8, minute=0)},
        "monthly-exam-report": {"task": "backend.tasks.jobs.monthly_exam_report", "schedule": crontab(day_of_month=1, hour=8, minute=0)},
    },
)
