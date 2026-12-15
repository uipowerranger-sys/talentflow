"""Career paths, learning suggestions and mentoring for employees."""

from collections import Counter
from urllib.parse import quote

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app import notifications
from app import skills_taxonomy as taxonomy
from app.core.config import settings
from app.models import Candidate, CandidateSkill, Job, JobSkill, LearningResource, MentorshipRequest, Skill, User, utcnow

READY_CREDIT = 0.7
STRETCH_CREDIT = 0.3


def employee_skill_names(candidate: Candidate) -> list[str]:
    return [link.skill.name for link in candidate.skills if link.source in ("resume", "inferred")]


def career_paths(db: Session, candidate: Candidate, limit: int = 8) -> list[dict]:
    held = employee_skill_names(candidate)
    if not held:
        return []
    jobs = db.scalars(select(Job).where(Job.is_active.is_(True), Job.created_by_user_id.is_not(None))
                      .options(selectinload(Job.required_skills).selectinload(JobSkill.skill))).all()
    paths = []
    for job in jobs:
        required = [link.skill.name for link in job.required_skills if link.required]
        matched, related, missing, credit = taxonomy.compare(held, required)
        if credit < STRETCH_CREDIT:
            continue
        experience_gap = max(0.0, job.experience_min - candidate.years_experience)
        stage = "ready" if credit >= READY_CREDIT and experience_gap == 0 else "next_step"
        paths.append({"job_id": job.id, "title": job.title, "category": job.category, "employment_type": job.employment_type,
                      "fit_percent": round(100 * credit), "stage": stage, "matched_skills": matched, "related_skills": related,
                      "missing_skills": missing, "experience_gap_years": experience_gap})
    paths.sort(key=lambda item: (item["stage"] != "ready", -item["fit_percent"], len(item["missing_skills"])))
    return paths[:limit]


def _resources_by_skill(db: Session) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for resource in db.scalars(select(LearningResource).options(selectinload(LearningResource.skill))).all():
        grouped.setdefault(taxonomy.canonical(resource.skill.name), []).append(
            {"id": resource.id, "title": resource.title, "url": resource.url, "provider": resource.provider, "duration_hours": resource.duration_hours})
    return grouped


def _mentors_by_skill(db: Session, exclude_candidate_id: int) -> dict[str, list[dict]]:
    mentors = db.scalars(select(Candidate).join(User, Candidate.user_id == User.id)
                         .where(Candidate.is_mentor.is_(True), User.is_active.is_(True), Candidate.id != exclude_candidate_id)
                         .options(selectinload(Candidate.skills).selectinload(CandidateSkill.skill), selectinload(Candidate.user))).all()
    grouped: dict[str, list[dict]] = {}
    for mentor in mentors:
        for key in {taxonomy.canonical(name) for name in employee_skill_names(mentor)}:
            grouped.setdefault(key, []).append({"candidate_id": mentor.id, "name": mentor.full_name, "department": mentor.user.department,
                                                "years_experience": mentor.years_experience, "bio": mentor.mentor_bio})
    return grouped


def growth_plan(db: Session, candidate: Candidate) -> dict:
    paths = career_paths(db, candidate)
    demand = Counter()
    for path in paths:
        for skill in path["missing_skills"] + path["related_skills"]:
            demand[skill] += 1
    resources = _resources_by_skill(db)
    mentors = _mentors_by_skill(db, candidate.id)
    requested = {(item.mentor_id, item.skill.casefold()) for item in db.scalars(select(MentorshipRequest).where(
        MentorshipRequest.mentee_id == candidate.id, MentorshipRequest.status.in_(("PENDING", "ACCEPTED")))).all()}
    skills_to_learn = []
    for skill, roles in demand.most_common(8):
        key = taxonomy.canonical(skill)
        suggestions = list(resources.get(key, []))
        if not suggestions and settings.learning_search_url:
            suggestions.append({"id": None, "title": f"Find {skill} courses", "url": settings.learning_search_url.replace("{skill}", quote(skill)),
                                "provider": "Learning platform", "duration_hours": None})
        skill_mentors = [dict(mentor, requested=(mentor["candidate_id"], skill.casefold()) in requested) for mentor in mentors.get(key, [])[:3]]
        skills_to_learn.append({"skill": skill, "roles_needing_it": roles, "learning": suggestions, "mentors": skill_mentors})
    return {"skills": sorted(set(employee_skill_names(candidate)), key=str.casefold), "career_paths": paths, "skills_to_learn": skills_to_learn,
            "mentor_profile": {"is_mentor": candidate.is_mentor, "bio": candidate.mentor_bio},
            "has_resume": bool(employee_skill_names(candidate))}


def update_mentor_profile(db: Session, candidate: Candidate, is_mentor: bool, bio: str | None) -> dict:
    if is_mentor and not employee_skill_names(candidate):
        raise HTTPException(status_code=409, detail="Upload your resume first so colleagues can see which skills you can mentor")
    candidate.is_mentor = is_mentor
    candidate.mentor_bio = (bio or "").strip()[:1000] or None
    db.commit()
    return {"is_mentor": candidate.is_mentor, "bio": candidate.mentor_bio}


def request_mentor(db: Session, mentee: Candidate, mentor_id: int, skill: str, message: str) -> dict:
    mentor = db.scalar(select(Candidate).where(Candidate.id == mentor_id).options(selectinload(Candidate.user)))
    if mentor is None or not mentor.is_mentor or not mentor.user.is_active or mentor.id == mentee.id:
        raise HTTPException(status_code=404, detail="Mentor not found")
    skill = skill.strip()
    existing = db.scalar(select(MentorshipRequest.id).where(MentorshipRequest.mentee_id == mentee.id, MentorshipRequest.mentor_id == mentor.id,
                                                            MentorshipRequest.status.in_(("PENDING", "ACCEPTED"))))
    if existing:
        raise HTTPException(status_code=409, detail="You already have an open mentoring request with this colleague")
    request = MentorshipRequest(mentee_id=mentee.id, mentor_id=mentor.id, skill=skill[:100], message=message.strip()[:2000], status="PENDING")
    db.add(request)
    notifications.notify(db, mentor.user, "mentoring_request", f"{mentee.full_name} asked you to mentor them in {skill}",
                         message.strip()[:1000] or f"{mentee.full_name} would like your help with {skill}.", link="/growth#mentoring")
    db.commit()
    return {"id": request.id, "status": request.status}


def respond(db: Session, mentor: Candidate, request_id: int, accept: bool) -> dict:
    request = db.scalar(select(MentorshipRequest).where(MentorshipRequest.id == request_id, MentorshipRequest.mentor_id == mentor.id)
                        .options(selectinload(MentorshipRequest.mentee).selectinload(Candidate.user)))
    if request is None:
        raise HTTPException(status_code=404, detail="Request not found")
    if request.status != "PENDING":
        raise HTTPException(status_code=409, detail="This request has already been answered")
    request.status = "ACCEPTED" if accept else "DECLINED"
    request.responded_at = utcnow()
    body = (f"{mentor.full_name} agreed to mentor you in {request.skill}. Reach them at {mentor.user.email}." if accept
            else f"{mentor.full_name} can't mentor you in {request.skill} right now. Try another mentor on your growth page.")
    notifications.notify(db, request.mentee.user, "mentoring_response", f"Mentoring request {request.status.lower()}", body, link="/growth#mentoring")
    db.commit()
    return {"id": request.id, "status": request.status}


def mentoring(db: Session, candidate: Candidate) -> dict:
    rows = db.scalars(select(MentorshipRequest).where(or_(MentorshipRequest.mentee_id == candidate.id, MentorshipRequest.mentor_id == candidate.id))
                      .options(selectinload(MentorshipRequest.mentee).selectinload(Candidate.user),
                               selectinload(MentorshipRequest.mentor).selectinload(Candidate.user))
                      .order_by(MentorshipRequest.created_at.desc())).all()

    def view(item: MentorshipRequest, other: Candidate) -> dict:
        return {"id": item.id, "skill": item.skill, "message": item.message, "status": item.status, "created_at": item.created_at,
                "person": other.full_name, "department": other.user.department,
                "email": other.user.email if item.status == "ACCEPTED" else None}

    return {"incoming": [view(item, item.mentee) for item in rows if item.mentor_id == candidate.id],
            "outgoing": [view(item, item.mentor) for item in rows if item.mentee_id == candidate.id]}


def list_resources(db: Session) -> list[dict]:
    rows = db.scalars(select(LearningResource).options(selectinload(LearningResource.skill)).order_by(LearningResource.created_at.desc())).all()
    return [{"id": r.id, "skill": r.skill.name, "title": r.title, "url": r.url, "provider": r.provider, "duration_hours": r.duration_hours} for r in rows]


def add_resource(db: Session, skill_name: str, title: str, url: str, provider: str | None, duration: float | None) -> dict:
    skill = db.scalar(select(Skill).where(Skill.name.ilike(skill_name.strip())))
    if skill is None:
        raise HTTPException(status_code=422, detail="Choose a skill from the skill list")
    resource = LearningResource(skill_id=skill.id, title=title.strip(), url=url.strip(), provider=(provider or "").strip() or None, duration_hours=duration)
    db.add(resource)
    db.commit()
    return {"id": resource.id, "skill": skill.name, "title": resource.title, "url": resource.url, "provider": resource.provider, "duration_hours": resource.duration_hours}


def delete_resource(db: Session, resource_id: int) -> None:
    resource = db.get(LearningResource, resource_id)
    if resource is None:
        raise HTTPException(status_code=404, detail="Learning resource not found")
    db.delete(resource)
    db.commit()
