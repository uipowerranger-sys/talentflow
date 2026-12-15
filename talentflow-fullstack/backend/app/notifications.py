"""In-app notifications, with optional email and Slack/Teams delivery."""

import logging
import smtplib
from email.message import EmailMessage

import httpx
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Notification, User, utcnow

logger = logging.getLogger(__name__)


def notify(db: Session, user: User, kind: str, title: str, body: str = "", link: str | None = None, email: bool = True) -> Notification:
    """Record an in-app notification and queue an email when SMTP is configured. The caller commits."""
    notification = Notification(user_id=user.id, kind=kind, title=title[:200], body=body, link=link)
    db.add(notification)
    if email and settings.smtp_host and user.is_active:
        _enqueue(send_email, user.email, title, body)
    return notification


def alert_hr(text: str) -> None:
    if settings.hr_alert_webhook_url:
        _enqueue(post_webhook, text)


def _enqueue(func, *args) -> None:
    try:
        from redis import Redis
        from rq import Queue
        Queue("talentflow-resumes", connection=Redis.from_url(settings.redis_url)).enqueue(func, *args, job_timeout=60)
    except Exception:  # Delivery is best-effort; the in-app notification is the record.
        logger.warning("Could not queue %s; delivering inline", func.__name__)
        try:
            func(*args)
        except Exception:
            logger.exception("Notification delivery failed")


def send_email(to: str, subject: str, body: str) -> None:
    message = EmailMessage()
    message["From"] = settings.smtp_from or settings.smtp_username
    message["To"] = to
    message["Subject"] = f"TalentFlow: {subject}"
    link = settings.frontend_url.rstrip("/")
    message.set_content(f"{body}\n\nOpen TalentFlow: {link}\n")
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        if settings.smtp_starttls:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)


def post_webhook(text: str) -> None:
    httpx.post(settings.hr_alert_webhook_url, json={"text": text}, timeout=10).raise_for_status()


def list_for(db: Session, user: User, limit: int = 50) -> dict:
    items = db.scalars(select(Notification).where(Notification.user_id == user.id)
                       .order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit)).all()
    unread = sum(1 for item in items if item.read_at is None)
    return {"unread": unread, "notifications": [
        {"id": item.id, "kind": item.kind, "title": item.title, "body": item.body, "link": item.link,
         "read": item.read_at is not None, "created_at": item.created_at} for item in items]}


def mark_read(db: Session, user: User, ids: list[int] | None) -> None:
    statement = update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    if ids:
        statement = statement.where(Notification.id.in_(ids))
    db.execute(statement.values(read_at=utcnow()))
    db.commit()
