"""Workforce and hiring insights, trends and CSV exports for HR."""

import csv
import io
from collections import Counter
from datetime import date, datetime, timezone
from statistics import mean, median

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app import skills_taxonomy as taxonomy
from app.models import Application, Candidate, CandidateSkill, Job, JobSkill, User
from app.workflow import LABELS

FUNNEL = ["APPLIED", "SHORTLISTED", "INTERVIEW", "SELECTED"]


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _days(start: datetime, end: datetime) -> float:
    return max(0.0, (_aware(end) - _aware(start)).total_seconds() / 86400)


def _in_range(value: datetime | None, start: date | None, end: date | None) -> bool:
    if value is None:
        return False
    day = _aware(value).date()
    return (start is None or day >= start) and (end is None or day <= end)


def _month_keys(end: date, months: int) -> list[str]:
    keys, year, month = [], end.year, end.month
    for _ in range(months):
        keys.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return list(reversed(keys))


class Dataset:
    """Loads the records behind the reports once, with the filters applied."""

    def __init__(self, db: Session, start: date | None = None, end: date | None = None, department: str | None = None):
        self.start, self.end, self.department = start, end, (department or "").strip() or None
        self.jobs = db.scalars(select(Job).where(Job.created_by_user_id.is_not(None))
                               .options(selectinload(Job.required_skills).selectinload(JobSkill.skill))).all()
        self.jobs_by_id = {job.id: job for job in self.jobs}
        candidates = db.scalars(select(Candidate).join(User, Candidate.user_id == User.id)
                                .options(selectinload(Candidate.skills).selectinload(CandidateSkill.skill),
                                         selectinload(Candidate.resumes), selectinload(Candidate.user))).all()
        if self.department:
            candidates = [c for c in candidates if (c.user.department or "Unassigned").casefold() == self.department.casefold()]
        self.all_candidates = candidates
        self.candidates = [c for c in candidates if c.user.is_active]
        candidate_ids = {c.id for c in candidates}
        applications = db.scalars(select(Application).options(selectinload(Application.history))).all()
        self.all_applications = [a for a in applications if a.candidate_id in candidate_ids and a.job_id in self.jobs_by_id]
        self.applications = [a for a in self.all_applications if _in_range(a.created_at, start, end)]
        self.departments = sorted({(c.user.department or "Unassigned") for c in db.scalars(
            select(Candidate).options(selectinload(Candidate.user))).all()})

    def selected_at(self, application: Application) -> datetime | None:
        return next((item.created_at for item in application.history if item.status == "SELECTED"), None)

    def resume_keys(self, candidate: Candidate) -> set[str]:
        return {taxonomy.canonical(link.skill.name) for link in candidate.skills if link.source in ("resume", "inferred")}

    def analysed(self) -> list[Candidate]:
        return [c for c in self.candidates if any(r.status == "completed" for r in c.resumes) and self.resume_keys(c)]


def hr_insights(db: Session, start: date | None = None, end: date | None = None, department: str | None = None) -> dict:
    data = Dataset(db, start, end, department)
    applications, candidates = data.applications, data.candidates
    open_jobs = [job for job in data.jobs if job.is_active]
    status_counts = Counter(application.status for application in applications)
    moves = [a for a in data.all_applications if _in_range(data.selected_at(a), start, end)]
    fill_days = [_days(data.jobs_by_id[a.job_id].posted_at, data.selected_at(a)) for a in moves]
    analysed = data.analysed()

    reached = Counter()
    for application in applications:
        stages = {item.status for item in application.history}
        for stage in FUNNEL:
            if stage in stages:
                reached[stage] += 1
    funnel = [{"status": stage, "label": LABELS[stage], "count": reached[stage],
               "percent": round(100 * reached[stage] / reached["APPLIED"]) if reached["APPLIED"] else 0} for stage in FUNNEL]

    labels: dict[str, str] = {taxonomy.canonical(link.skill.name): link.skill.name for job in data.jobs for link in job.required_skills}
    workforce = Counter()
    for candidate in analysed:
        for link in candidate.skills:
            labels.setdefault(taxonomy.canonical(link.skill.name), link.skill.name)
        workforce.update(data.resume_keys(candidate))

    per_job = Counter(a.job_id for a in data.all_applications)
    applicants = {a.candidate_id for a in applications}
    moved_people = {a.candidate_id for a in moves}
    scores = [a.match_score for a in applications]
    now = datetime.now(timezone.utc)
    return {
        "filters": {"start": start, "end": end, "department": data.department, "departments": data.departments},
        "summary": {
            "open_jobs": len(open_jobs),
            "closed_jobs": len(data.jobs) - len(open_jobs),
            "active_employees": len(candidates),
            "employees_with_resume": len(analysed),
            "applications": len(applications),
            "applications_pending": sum(status_counts.get(s, 0) for s in ("APPLIED", "SHORTLISTED", "INTERVIEW")),
            "internal_moves": len(moves),
            "average_days_to_fill": round(mean(fill_days), 1) if fill_days else None,
            "median_days_to_fill": round(median(fill_days), 1) if fill_days else None,
            "average_applicant_match": round(mean(scores)) if scores else None,
            "employee_participation_percent": round(100 * len(applicants) / len(candidates)) if candidates else 0,
            "internal_mobility_percent": round(100 * len(moved_people) / len(candidates), 1) if candidates else 0,
            "mentors": sum(1 for c in candidates if c.is_mentor),
        },
        "applications_by_status": {LABELS.get(key, key): value for key, value in status_counts.items()},
        "funnel": funnel,
        "trends": trends(data, end or now.date()),
        "applications_per_open_job": sorted(
            [{"job_id": job.id, "title": job.title, "applications": per_job.get(job.id, 0), "days_open": round(_days(job.posted_at, now), 1)}
             for job in open_jobs], key=lambda item: (item["applications"], -item["days_open"])),
        "skill_gaps": skill_gaps(data)[:15],
        "top_workforce_skills": [{"skill": labels[key], "employees": count} for key, count in workforce.most_common(15)],
        "employees_by_department": [{"department": name, "employees": count}
                                    for name, count in Counter((c.user.department or "Unassigned") for c in candidates).most_common()],
    }


def trends(data: Dataset, end: date, months: int = 12) -> list[dict]:
    keys = _month_keys(end, months)
    applications, moves, posted = Counter(), Counter(), Counter()
    for application in data.all_applications:
        applications[_aware(application.created_at).strftime("%Y-%m")] += 1
        selected = data.selected_at(application)
        if selected:
            moves[_aware(selected).strftime("%Y-%m")] += 1
    for job in data.jobs:
        posted[_aware(job.posted_at).strftime("%Y-%m")] += 1
    return [{"month": key, "applications": applications[key], "internal_moves": moves[key], "jobs_posted": posted[key]} for key in keys]


def skill_gaps(data: Dataset) -> list[dict]:
    analysed = data.analysed()
    demand = Counter()
    for job in data.jobs:
        if job.is_active:
            for link in job.required_skills:
                demand[link.skill.name] += 1
    gaps = []
    for skill, job_count in demand.items():
        key = taxonomy.canonical(skill)
        holders = sum(1 for candidate in analysed if key in data.resume_keys(candidate))
        gaps.append({"skill": skill, "open_jobs": job_count, "employees_with_skill": holders,
                     "coverage_percent": round(100 * holders / len(analysed)) if analysed else 0})
    return sorted(gaps, key=lambda item: (item["coverage_percent"], -item["open_jobs"], item["skill"]))


def _csv(header: list[str], rows: list[list]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    for row in rows:
        # Neutralise spreadsheet formulas in user-provided text.
        writer.writerow([f"'{value}" if isinstance(value, str) and value[:1] in ("=", "+", "-", "@") else value for value in row])
    return buffer.getvalue()


REPORTS = {"applications", "employees", "skill-gaps", "trends"}


def export(db: Session, report: str, start: date | None = None, end: date | None = None, department: str | None = None) -> str:
    data = Dataset(db, start, end, department)
    by_candidate = {c.id: c for c in data.all_candidates}
    if report == "applications":
        rows = []
        for a in sorted(data.applications, key=lambda item: item.created_at):
            candidate, job = by_candidate[a.candidate_id], data.jobs_by_id[a.job_id]
            selected = data.selected_at(a)
            rows.append([a.id, candidate.full_name, candidate.user.email, candidate.user.department or "", job.title, job.category,
                         LABELS.get(a.status, a.status), a.match_score, _aware(a.created_at).date().isoformat(),
                         _aware(selected).date().isoformat() if selected else "", a.hr_note or ""])
        return _csv(["application_id", "employee", "email", "department", "job", "category", "status", "match_percent",
                     "applied_on", "selected_on", "note"], rows)
    if report == "employees":
        counts = Counter(a.candidate_id for a in data.all_applications)
        rows = [[c.full_name, c.user.email, c.user.employee_number or "", c.user.department or "", "active" if c.user.is_active else "inactive",
                 c.years_experience, c.highest_education or "", "; ".join(sorted(link.skill.name for link in c.skills)),
                 "yes" if c.is_mentor else "no", counts.get(c.id, 0)] for c in sorted(data.all_candidates, key=lambda item: item.full_name)]
        return _csv(["name", "email", "employee_number", "department", "status", "years_experience", "education", "skills",
                     "mentor", "applications"], rows)
    if report == "skill-gaps":
        return _csv(["skill", "open_jobs", "employees_with_skill", "coverage_percent"],
                    [[g["skill"], g["open_jobs"], g["employees_with_skill"], g["coverage_percent"]] for g in skill_gaps(data)])
    if report == "trends":
        series = trends(data, end or datetime.now(timezone.utc).date(), months=24)
        return _csv(["month", "applications", "internal_moves", "jobs_posted"],
                    [[t["month"], t["applications"], t["internal_moves"], t["jobs_posted"]] for t in series])
    raise ValueError("Unknown report")

