"""Employee directory sync from an HR system (Workday, BambooHR, SAP SuccessFactors, ...).

HR systems can export employees as CSV or push them as JSON. Each record creates or
updates an employee account; records marked inactive deactivate the account so the
person can no longer sign in.
"""

import csv
import io
import secrets

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import Candidate, User

FIELD_ALIASES = {
    "email": {"email", "work email", "workemail", "email address primary", "primary work email", "work_email", "email address", "email_address", "mail"},
    "full_name": {"full_name", "full name", "name", "employee name", "display name", "display_name", "displayname", "worker", "legal name", "preferred name"},
    "employee_number": {"employee_number", "employee number", "employee id", "employee_id", "emp id", "worker id", "id", "userid", "user id", "employeeid", "workerid"},
    "department": {"department", "dept", "team", "org unit", "organization", "supervisory organization", "cost center"},
    "job_title": {"job_title", "job title", "jobtitle", "title", "position", "designation", "business title"},
    "years_experience": {"years_experience", "years experience", "experience", "experience years", "total experience"},
    "highest_education": {"highest_education", "highest education", "education", "qualification"},
    "status": {"status", "employment status", "employment_status", "active", "active status", "worker status"},
}
INACTIVE_VALUES = {"inactive", "terminated", "left", "resigned", "false", "no", "0", "disabled", "deactivated", "f", "t_inactive"}
MAX_ROWS = 20000


def _normalise(text: str) -> str:
    return " ".join(text.replace("_", " ").replace("-", " ").strip().casefold().split())


_NORMALISED_ALIASES = {field: {_normalise(alias) for alias in aliases} for field, aliases in FIELD_ALIASES.items()}


def _canonical_field(header: str) -> str | None:
    key = _normalise(header)
    return next((field for field, aliases in _NORMALISED_ALIASES.items() if key in aliases), None)


def normalise_record(raw: dict) -> dict:
    """Map an HR-system record with arbitrary field names onto TalentFlow's employee fields."""
    record: dict = {}
    for name, value in raw.items():
        field = _canonical_field(str(name))
        if field and field not in record and value not in (None, ""):
            record[field] = value.get("Descriptor", value) if isinstance(value, dict) else value
    return record


def parse_csv(content: bytes) -> list[dict]:
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or "email" not in {_canonical_field(name) for name in reader.fieldnames}:
        raise ValueError("The CSV needs an email column (for example 'email' or 'Work Email')")
    rows = []
    for raw in reader:
        rows.append({field: (value or "").strip() for name, value in raw.items() if name and (field := _canonical_field(name))})
        if len(rows) > MAX_ROWS:
            raise ValueError(f"Import at most {MAX_ROWS} employees at a time")
    return rows


def sync_employees(db: Session, records: list[dict]) -> dict:
    summary = {"created": 0, "updated": 0, "deactivated": 0, "skipped": 0, "errors": []}
    seen: set[str] = set()
    for index, record in enumerate(records, start=1):
        try:
            email = validate_email(str(record.get("email") or ""), check_deliverability=False).normalized.lower()
        except EmailNotValidError:
            summary["errors"].append({"row": index, "error": "Missing or invalid email"})
            continue
        if email in seen:
            summary["errors"].append({"row": index, "error": f"Duplicate email {email}"})
            continue
        seen.add(email)
        try:
            with db.begin_nested():
                outcome = _apply(db, email, record)
            summary[outcome] += 1
        except ValueError as error:
            summary["errors"].append({"row": index, "error": str(error)})
    db.commit()
    return summary


def _apply(db: Session, email: str, record: dict) -> str:
    employee_number = str(record.get("employee_number") or "").strip() or None
    user = db.scalar(select(User).where(User.email == email))
    if user is None and employee_number:
        user = db.scalar(select(User).where(User.employee_number == employee_number))
    if user is not None and user.role not in ("employee", "candidate"):
        return "skipped"  # HR and admin accounts are managed inside TalentFlow, never by the HR system.
    if employee_number:
        owner = db.scalar(select(User.id).where(User.employee_number == employee_number))
        if owner is not None and (user is None or owner != user.id):
            raise ValueError(f"Employee number {employee_number} already belongs to another account")
    active = str(record.get("status") or "active").strip().casefold() not in INACTIVE_VALUES
    full_name = str(record.get("full_name") or "").strip()[:160] or email
    created = user is None
    if created:
        if not active:
            return "skipped"
        # Synced employees sign in with single sign-on; the random password is never shared.
        user = User(email=email, full_name=full_name, password_hash=hash_password(secrets.token_urlsafe(32)), role="employee")
        db.add(user)
        db.flush()
        db.add(Candidate(user_id=user.id, full_name=full_name))
        db.flush()
    candidate = user.candidate or db.scalar(select(Candidate).where(Candidate.user_id == user.id))
    if candidate is None:
        candidate = Candidate(user_id=user.id, full_name=full_name)
        db.add(candidate)
    if record.get("full_name"):
        user.full_name = full_name
        candidate.full_name = full_name
    if employee_number:
        user.employee_number = employee_number
    if record.get("department"):
        user.department = str(record["department"]).strip()[:120]
    if record.get("highest_education"):
        candidate.highest_education = str(record["highest_education"]).strip()[:80]
    if record.get("years_experience") not in (None, ""):
        try:
            candidate.years_experience = max(0.0, min(60.0, float(record["years_experience"])))
        except (TypeError, ValueError):
            raise ValueError("years_experience must be a number") from None
    was_active = user.is_active
    user.is_active = active
    db.flush()
    if created:
        return "created"
    return "deactivated" if was_active and not active else "updated"
