"""Ready-made HR-system connectors that pull the employee directory on a schedule.

Supported: BambooHR (directory API), Workday (a Report-as-a-Service custom report in JSON),
and SAP SuccessFactors (OData v2 User entity). Each run is recorded in hris_sync_runs.
"""

import logging
from datetime import datetime, timezone

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import hris
from app.core.config import settings
from app.models import HrisSyncRun, User

logger = logging.getLogger(__name__)
PROVIDERS = {"bamboohr": "BambooHR", "workday": "Workday", "successfactors": "SAP SuccessFactors"}
TIMEOUT = httpx.Timeout(60.0, connect=15.0)


class ConnectorError(Exception):
    pass


def provider() -> str:
    return settings.hris_provider.strip().casefold()


def configured() -> bool:
    name = provider()
    if name == "bamboohr":
        return bool(settings.bamboohr_subdomain and settings.bamboohr_api_key)
    if name == "workday":
        return bool(settings.workday_report_url and settings.workday_username and settings.workday_password)
    if name == "successfactors":
        return bool(settings.successfactors_base_url and settings.successfactors_username and settings.successfactors_password)
    return False


def _get(url: str, auth: tuple[str, str], params: dict | None = None) -> dict:
    try:
        response = httpx.get(url, auth=auth, params=params, headers={"Accept": "application/json"}, timeout=TIMEOUT)
    except httpx.HTTPError as error:
        raise ConnectorError(f"Could not reach the HR system: {error.__class__.__name__}") from None
    if response.status_code in (401, 403):
        raise ConnectorError("The HR system rejected the credentials")
    if response.status_code != 200:
        raise ConnectorError(f"The HR system returned HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError:
        raise ConnectorError("The HR system did not return JSON") from None


def fetch_bamboohr() -> list[dict]:
    url = f"https://api.bamboohr.com/api/gateway.php/{settings.bamboohr_subdomain}/v1/employees/directory"
    data = _get(url, (settings.bamboohr_api_key, "x"))
    # The directory lists current employees only.
    return [{"email": e.get("workEmail"), "full_name": e.get("displayName") or " ".join(filter(None, [e.get("firstName"), e.get("lastName")])),
             "employee_number": str(e["id"]) if e.get("id") is not None else None, "department": e.get("department"),
             "job_title": e.get("jobTitle"), "status": "active"} for e in data.get("employees", [])]


def fetch_workday() -> list[dict]:
    data = _get(settings.workday_report_url, (settings.workday_username, settings.workday_password), params={"format": "json"})
    entries = data.get("Report_Entry")
    if not isinstance(entries, list):
        raise ConnectorError("The Workday report has no Report_Entry list. Publish it as a web service with JSON output.")
    return [hris.normalise_record(entry) for entry in entries]


def fetch_successfactors() -> list[dict]:
    url = settings.successfactors_base_url.rstrip("/") + "/odata/v2/User"
    params = {"$select": "userId,email,firstName,lastName,department,title,status", "$format": "json", "$top": "1000"}
    auth = (settings.successfactors_username, settings.successfactors_password)
    records: list[dict] = []
    while url:
        page = _get(url, auth, params).get("d", {})
        for u in page.get("results", []):
            status = str(u.get("status") or "active").casefold()
            records.append({"email": u.get("email"), "full_name": " ".join(filter(None, [u.get("firstName"), u.get("lastName")])),
                            "employee_number": u.get("userId"), "department": u.get("department"), "job_title": u.get("title"),
                            "status": "active" if status in ("active", "t") else "inactive"})
        url, params = page.get("__next"), None
        if len(records) > hris.MAX_ROWS:
            raise ConnectorError("More employees than one sync can handle")
    return records


FETCHERS = {"bamboohr": fetch_bamboohr, "workday": fetch_workday, "successfactors": fetch_successfactors}


def record_run(db: Session, source: str, summary: dict | None, status: str = "succeeded", message: str | None = None,
               started_at: datetime | None = None) -> HrisSyncRun:
    run = HrisSyncRun(source=source, status=status, summary=summary, message=message,
                      started_at=started_at or datetime.now(timezone.utc), finished_at=datetime.now(timezone.utc))
    db.add(run)
    db.commit()
    return run


def run_sync(db: Session) -> dict:
    name = provider()
    if name not in FETCHERS or not configured():
        raise HTTPException(status_code=409, detail="No HR-system connector is configured")
    started = datetime.now(timezone.utc)
    try:
        records = [r for r in FETCHERS[name]() if r.get("email")]
        if not records:
            raise ConnectorError("The HR system returned no employees; nothing was changed")
        summary = hris.sync_employees(db, records)
        if settings.hris_deactivate_missing:
            summary["deactivated"] += _deactivate_missing(db, records)
            db.commit()
    except ConnectorError as error:
        db.rollback()
        run = record_run(db, name, None, "failed", str(error), started)
        logger.warning("HR-system sync from %s failed: %s", name, error)
        return run_view(run)
    return run_view(record_run(db, name, summary, started_at=started))


def _deactivate_missing(db: Session, records: list[dict]) -> int:
    """Deactivate employees that came from the HR system but are no longer in its feed."""
    present_emails = {str(r["email"]).strip().lower() for r in records}
    present_numbers = {str(r["employee_number"]) for r in records if r.get("employee_number")}
    count = 0
    for user in db.scalars(select(User).where(User.role == "employee", User.is_active.is_(True), User.employee_number.is_not(None))).all():
        if user.email not in present_emails and user.employee_number not in present_numbers:
            user.is_active = False
            count += 1
    return count


def run_view(run: HrisSyncRun) -> dict:
    return {"id": run.id, "source": run.source, "status": run.status, "started_at": run.started_at,
            "finished_at": run.finished_at, "summary": run.summary, "message": run.message}


def status(db: Session) -> dict:
    runs = db.scalars(select(HrisSyncRun).order_by(HrisSyncRun.started_at.desc(), HrisSyncRun.id.desc()).limit(10)).all()
    name = provider()
    return {"provider": name or None, "provider_name": PROVIDERS.get(name), "configured": configured(),
            "deactivate_missing": settings.hris_deactivate_missing, "push_enabled": bool(settings.hris_sync_token),
            "available": [{"id": key, "name": value} for key, value in PROVIDERS.items()],
            "runs": [run_view(run) for run in runs]}
