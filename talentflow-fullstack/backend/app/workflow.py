"""Application pipeline: stages, decisions, withdrawals and the notifications they trigger."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app import notifications
from app.models import Application, ApplicationStatusHistory, Candidate, Job, User, utcnow

STAGES = ["APPLIED", "SHORTLISTED", "INTERVIEW", "SELECTED", "REJECTED", "WITHDRAWN"]
OPEN_STAGES = {"APPLIED", "SHORTLISTED", "INTERVIEW"}
TRANSITIONS = {
    "APPLIED": {"SHORTLISTED", "INTERVIEW", "SELECTED", "REJECTED"},
    "SHORTLISTED": {"INTERVIEW", "SELECTED", "REJECTED"},
    "INTERVIEW": {"SELECTED", "REJECTED", "SHORTLISTED"},
}
LABELS = {"APPLIED": "Applied", "SHORTLISTED": "Shortlisted", "INTERVIEW": "Interview", "SELECTED": "Selected",
          "REJECTED": "Not selected", "WITHDRAWN": "Withdrawn"}
EMPLOYEE_MESSAGES = {
    "SHORTLISTED": "Good news: you have been shortlisted for {title}.",
    "INTERVIEW": "You have been invited to interview for {title}. HR will contact you with details.",
    "SELECTED": "Congratulations! You have been selected for {title}.",
    "REJECTED": "Your application for {title} was not taken forward this time.",
}


def _record(db: Session, application: Application, status: str, actor: User | None, note: str | None) -> None:
    application.status = status
    application.updated_at = utcnow()
    if note is not None:
        application.hr_note = note
    db.add(ApplicationStatusHistory(application_id=application.id, status=status, note=note,
                                    changed_by_user_id=actor.id if actor else None))


def _notify_employee(db: Session, application: Application, job: Job, status: str, note: str | None) -> None:
    candidate = db.get(Candidate, application.candidate_id)
    user = db.get(User, candidate.user_id) if candidate else None
    if user is None or status not in EMPLOYEE_MESSAGES:
        return
    body = EMPLOYEE_MESSAGES[status].format(title=job.title)
    if note:
        body += f"\n\nMessage from HR: {note}"
    notifications.notify(db, user, f"application_{status.lower()}", f"{job.title}: {LABELS[status]}", body, link="/applications")


def change_status(db: Session, hr: User, application_id: int, status: str, note: str | None = None) -> dict:
    application = db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    job = db.scalar(select(Job).where(Job.id == application.job_id, Job.created_by_user_id == hr.id))
    if job is None:
        raise HTTPException(status_code=404, detail="Application not found")
    if status not in TRANSITIONS.get(application.status, set()):
        raise HTTPException(status_code=409, detail=f"An application that is {LABELS.get(application.status, application.status).lower()} cannot move to {LABELS[status].lower()}")
    if status == "SELECTED" and not job.is_active:
        raise HTTPException(status_code=409, detail="This job is already closed")
    note = (note or "").strip() or None
    _record(db, application, status, hr, note)
    _notify_employee(db, application, job, status, note)
    closed_others = 0
    if status == "SELECTED":
        job.is_active = False
        closed_others = close_open_applications(db, job, hr, "The position has been filled.", exclude_id=application.id)
    db.commit()
    return {"application_id": application.id, "status": application.status, "job_id": job.id,
            "job_closed": not job.is_active, "other_applications_closed": closed_others}


def close_open_applications(db: Session, job: Job, actor: User | None, note: str, exclude_id: int | None = None) -> int:
    others = db.scalars(select(Application).where(Application.job_id == job.id, Application.status.in_(OPEN_STAGES))).all()
    count = 0
    for other in others:
        if other.id == exclude_id:
            continue
        _record(db, other, "REJECTED", actor, note)
        _notify_employee(db, other, job, "REJECTED", note)
        count += 1
    return count


def withdraw(db: Session, candidate: Candidate, application_id: int) -> dict:
    application = db.scalar(select(Application).where(Application.id == application_id, Application.candidate_id == candidate.id))
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    if application.status not in OPEN_STAGES:
        raise HTTPException(status_code=409, detail="Only applications in progress can be withdrawn")
    _record(db, application, "WITHDRAWN", candidate.user, None)
    job = db.get(Job, application.job_id)
    hr = db.get(User, job.created_by_user_id) if job and job.created_by_user_id else None
    if hr:
        notifications.notify(db, hr, "application_withdrawn", f"{candidate.full_name} withdrew from {job.title}",
                             f"{candidate.full_name} withdrew their application for {job.title}.", link="/staff#hr-pipeline", email=False)
    db.commit()
    return {"application_id": application.id, "status": application.status}


def notify_new_application(db: Session, application: Application, candidate: Candidate, job: Job) -> None:
    hr = db.get(User, job.created_by_user_id) if job.created_by_user_id else None
    if hr:
        notifications.notify(db, hr, "application_new", f"New application: {job.title}",
                             f"{candidate.full_name} applied for {job.title} with a {application.match_score}% match.", link="/staff#hr-pipeline")
    notifications.alert_hr(f"New TalentFlow application: {candidate.full_name} applied for {job.title} ({application.match_score}% match).")


def _history(application: Application) -> list[dict]:
    return [{"status": item.status, "label": LABELS.get(item.status, item.status), "note": item.note, "at": item.created_at}
            for item in sorted(application.history, key=lambda entry: (entry.created_at, entry.id))]


def employee_applications(db: Session, candidate: Candidate) -> list[dict]:
    rows = db.scalars(select(Application).where(Application.candidate_id == candidate.id)
                      .options(selectinload(Application.history), selectinload(Application.job))
                      .order_by(Application.created_at.desc())).all()
    return [{"application_id": item.id, "job_id": item.job_id, "job_title": item.job.title if item.job else "Removed job",
             "category": item.job.category if item.job else "", "employment_type": item.job.employment_type if item.job else "",
             "status": item.status, "label": LABELS.get(item.status, item.status), "match_score": item.match_score,
             "note": item.hr_note, "created_at": item.created_at, "updated_at": item.updated_at,
             "can_withdraw": item.status in OPEN_STAGES, "history": _history(item)} for item in rows]


def hr_pipeline(db: Session, hr: User, job_id: int | None = None) -> dict:
    statement = (select(Application).join(Job, Application.job_id == Job.id).where(Job.created_by_user_id == hr.id)
                 .options(selectinload(Application.history), selectinload(Application.job),
                          selectinload(Application.candidate).selectinload(Candidate.user))
                 .order_by(Application.match_score.desc(), Application.created_at))
    if job_id:
        statement = statement.where(Application.job_id == job_id)
    rows = db.scalars(statement).all()
    return {"stages": [{"status": status, "label": LABELS[status]} for status in STAGES],
            "transitions": {key: sorted(value) for key, value in TRANSITIONS.items()},
            "applications": [{"application_id": item.id, "job_id": item.job_id, "job_title": item.job.title,
                              "job_open": item.job.is_active, "candidate_id": item.candidate_id,
                              "employee_name": item.candidate.full_name, "employee_email": item.candidate.user.email,
                              "department": item.candidate.user.department, "match_score": item.match_score,
                              "status": item.status, "label": LABELS.get(item.status, item.status), "note": item.hr_note,
                              "created_at": item.created_at, "history": _history(item)} for item in rows]}
