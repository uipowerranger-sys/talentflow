"""Workforce and hiring insights for the HR dashboard."""

from collections import Counter
from statistics import mean, median

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app import skills_taxonomy as taxonomy
from app.models import Application, ApplicationStatusHistory, Candidate, CandidateSkill, Job, JobSkill, User


def _days(start, end) -> float:
    if start.tzinfo is None and end.tzinfo is not None:
        end = end.replace(tzinfo=None)
    elif start.tzinfo is not None and end.tzinfo is None:
        start = start.replace(tzinfo=None)
    return max(0.0, (end - start).total_seconds() / 86400)


def hr_insights(db: Session) -> dict:
    jobs = db.scalars(select(Job).where(Job.created_by_user_id.is_not(None))
                      .options(selectinload(Job.required_skills).selectinload(JobSkill.skill))).all()
    applications = db.scalars(select(Application).options(selectinload(Application.history))).all()
    candidates = db.scalars(select(Candidate).join(User, Candidate.user_id == User.id).where(User.is_active.is_(True))
                            .options(selectinload(Candidate.skills).selectinload(CandidateSkill.skill),
                                     selectinload(Candidate.resumes), selectinload(Candidate.user))).all()
    jobs_by_id = {job.id: job for job in jobs}
    open_jobs = [job for job in jobs if job.is_active]

    status_counts = Counter(application.status for application in applications)
    per_job = Counter(application.job_id for application in applications)
    fill_days = []
    for application in applications:
        if application.status != "SELECTED" or application.job_id not in jobs_by_id:
            continue
        selected_at = next((item.created_at for item in application.history if item.status == "SELECTED"), None)
        if selected_at:
            fill_days.append(_days(jobs_by_id[application.job_id].posted_at, selected_at))

    analysed = [candidate for candidate in candidates
                if any(resume.status == "completed" for resume in candidate.resumes)
                and any(link.source == "resume" for link in candidate.skills)]
    # Count each skill once per employee, grouping aliases ("TS", "TypeScript") under one label.
    workforce_skills = Counter()
    labels: dict[str, str] = {taxonomy.canonical(link.skill.name): link.skill.name for job in jobs for link in job.required_skills}
    for candidate in analysed:
        for link in candidate.skills:
            if link.source == "resume":
                labels.setdefault(taxonomy.canonical(link.skill.name), link.skill.name)
        for key in {taxonomy.canonical(link.skill.name) for link in candidate.skills if link.source == "resume"}:
            workforce_skills[key] += 1

    demand = Counter()
    for job in open_jobs:
        for link in job.required_skills:
            demand[link.skill.name] += 1
    skill_gaps = []
    for skill, job_count in demand.items():
        holders = sum(1 for candidate in analysed
                      if taxonomy.canonical(skill) in {taxonomy.canonical(link.skill.name) for link in candidate.skills if link.source == "resume"})
        coverage = round(100 * holders / len(analysed)) if analysed else 0
        skill_gaps.append({"skill": skill, "open_jobs": job_count, "employees_with_skill": holders, "coverage_percent": coverage})
    skill_gaps.sort(key=lambda item: (item["coverage_percent"], -item["open_jobs"], item["skill"]))

    departments = Counter((candidate.user.department or "Unassigned") for candidate in candidates)
    selected_people = {application.candidate_id for application in applications if application.status == "SELECTED"}
    applicants = {application.candidate_id for application in applications}
    scores = [application.match_score for application in applications]

    return {
        "summary": {
            "open_jobs": len(open_jobs),
            "closed_jobs": len(jobs) - len(open_jobs),
            "active_employees": len(candidates),
            "employees_with_resume": len(analysed),
            "applications": len(applications),
            "applications_pending": status_counts.get("APPLIED", 0),
            "internal_moves": status_counts.get("SELECTED", 0),
            "average_days_to_fill": round(mean(fill_days), 1) if fill_days else None,
            "median_days_to_fill": round(median(fill_days), 1) if fill_days else None,
            "average_applicant_match": round(mean(scores)) if scores else None,
            "employee_participation_percent": round(100 * len(applicants) / len(candidates)) if candidates else 0,
            "internal_mobility_percent": round(100 * len(selected_people) / len(candidates), 1) if candidates else 0,
        },
        "applications_by_status": dict(status_counts),
        "applications_per_open_job": sorted(
            [{"job_id": job.id, "title": job.title, "applications": per_job.get(job.id, 0),
              "days_open": round(_days(job.posted_at, _now(job.posted_at)), 1)} for job in open_jobs],
            key=lambda item: (item["applications"], -item["days_open"])),
        "skill_gaps": skill_gaps[:15],
        "top_workforce_skills": [{"skill": labels[key], "employees": count} for key, count in workforce_skills.most_common(15)],
        "employees_by_department": [{"department": name, "employees": count} for name, count in departments.most_common()],
    }


def _now(reference):
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    return now if reference.tzinfo else now.replace(tzinfo=None)
