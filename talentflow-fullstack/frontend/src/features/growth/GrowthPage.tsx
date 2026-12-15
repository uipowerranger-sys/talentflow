import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../lib/api';
import { EmployeeHeader } from '../../components/EmployeeHeader';

type Path = { job_id: number; title: string; category: string; employment_type: string; fit_percent: number; stage: 'ready' | 'next_step';
  matched_skills: string[]; related_skills: string[]; missing_skills: string[]; experience_gap_years: number };
type Mentor = { candidate_id: number; name: string; department: string | null; years_experience: number; bio: string | null; requested: boolean };
type Learn = { skill: string; roles_needing_it: number; learning: { id: number | null; title: string; url: string; provider: string | null; duration_hours: number | null }[]; mentors: Mentor[] };
type Plan = { skills: string[]; career_paths: Path[]; skills_to_learn: Learn[]; mentor_profile: { is_mentor: boolean; bio: string | null }; has_resume: boolean };
type MentorRequest = { id: number; skill: string; message: string; status: string; created_at: string; person: string; department: string | null; email: string | null };

export function GrowthPage() {
  const client = useQueryClient();
  const [notice, setNotice] = useState('');
  const plan = useQuery({ queryKey: ['growth'], queryFn: () => api<Plan>('/growth/me') });
  const mentoring = useQuery({ queryKey: ['mentoring'], queryFn: () => api<{ incoming: MentorRequest[]; outgoing: MentorRequest[] }>('/mentoring'), refetchInterval: 20000 });
  useEffect(() => { if (window.location.hash === '#mentoring' && mentoring.data) document.getElementById('mentoring')?.scrollIntoView(); }, [mentoring.data]);

  async function refresh() { await Promise.all([client.invalidateQueries({ queryKey: ['growth'] }), client.invalidateQueries({ queryKey: ['mentoring'] })]); }
  async function askMentor(mentor: Mentor, skill: string) {
    const message = window.prompt(`What would you like help with in ${skill}? ${mentor.name} will see this message.`, `Hi ${mentor.name.split(' ')[0]}, could you help me get started with ${skill}?`);
    if (message === null) return;
    try { await api('/mentoring/requests', { method: 'POST', body: JSON.stringify({ mentor_id: mentor.candidate_id, skill, message }) }); setNotice(`Request sent to ${mentor.name}.`); await refresh(); }
    catch (error) { setNotice(error instanceof Error ? error.message : 'Could not send the request.'); }
  }
  async function answer(request: MentorRequest, accept: boolean) {
    try { await api(`/mentoring/requests/${request.id}/respond`, { method: 'POST', body: JSON.stringify({ accept }) }); setNotice(accept ? `You're now mentoring ${request.person}.` : 'Request declined.'); await refresh(); }
    catch (error) { setNotice(error instanceof Error ? error.message : 'Could not answer the request.'); }
  }
  async function saveMentor(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    try { await api('/growth/me/mentor', { method: 'PUT', body: JSON.stringify({ is_mentor: data.get('is_mentor') === 'on', bio: data.get('bio') }) }); setNotice('Mentor profile saved.'); await refresh(); }
    catch (error) { setNotice(error instanceof Error ? error.message : 'Could not save.'); }
  }

  const data = plan.data;
  return <div className="app-page"><EmployeeHeader active="growth" />
    <main className="page-shell"><section className="page-intro"><div><div className="eyebrow light-eyebrow">Your career</div><h1>My <span>growth.</span></h1><p>Roles you could move into, the skills that would get you there, and colleagues who can help.</p></div></section>
      {notice && <p role="status" className="staff-notice">{notice}</p>}
      {plan.isLoading ? <p>Loading…</p> : !data?.has_resume ? <section className="staff-panel"><div className="empty-state"><strong>Upload your resume to see your growth plan</strong><p>We use the skills in your resume to find roles you could move into. <Link to="/jobs">Upload it from job search.</Link></p></div></section> : <div className="growth-grid">
        <section className="staff-panel">
          <h2>Career paths <span>({data.career_paths.length})</span></h2>
          <p>Open roles ranked by how close your skills already are. <b>Ready now</b> means you meet most requirements today.</p>
          {!data.career_paths.length ? <p className="muted-note">No open roles are close to your current skills yet. The skills below will widen your options.</p> :
            <ol className="path-list">{data.career_paths.map((path) => <li key={path.job_id} className="path-card">
              <div className="path-head"><div><strong>{path.title}</strong><small>{path.category} · {path.employment_type}</small></div><span className={`stage-pill ${path.stage === 'ready' ? 'stage-selected' : 'stage-shortlisted'}`}>{path.stage === 'ready' ? 'Ready now' : 'Next step'}</span></div>
              <div className="fit-meter" aria-label={`Skill fit ${path.fit_percent}%`}><span style={{ width: `${path.fit_percent}%` }} /></div><small>{path.fit_percent}% skill fit{path.experience_gap_years > 0 ? ` · ${path.experience_gap_years} more years of experience needed` : ''}</small>
              {path.missing_skills.length > 0 && <div className="job-skills">{path.missing_skills.map((skill) => <span className="skill-tag" key={skill}>Learn: {skill}</span>)}</div>}
            </li>)}</ol>}
        </section>
        <section className="staff-panel">
          <h2>Skills to learn</h2>
          <p>The skills that would open the most roles for you, with courses and colleagues who can mentor you.</p>
          {!data.skills_to_learn.length ? <p className="muted-note">You already have the skills your closest roles need.</p> : data.skills_to_learn.map((item) => <article className="learn-card" key={item.skill}>
            <div className="path-head"><strong>{item.skill}</strong><small>needed by {item.roles_needing_it} role{item.roles_needing_it === 1 ? '' : 's'}</small></div>
            {item.learning.length ? <ul className="learn-links">{item.learning.map((course) => <li key={course.url}><a href={course.url} target="_blank" rel="noreferrer">{course.title}</a>{course.provider && <small> · {course.provider}</small>}{course.duration_hours ? <small> · {course.duration_hours} h</small> : null}</li>)}</ul> : <p className="muted-note">No course added yet. Ask HR to suggest one.</p>}
            {item.mentors.length > 0 && <div className="mentor-list">{item.mentors.map((mentor) => <div className="mentor" key={mentor.candidate_id}><span><b>{mentor.name}</b><small>{mentor.department || 'Colleague'} · {mentor.years_experience} yrs{mentor.bio ? ` · ${mentor.bio}` : ''}</small></span>
              <button type="button" className="button secondary" disabled={mentor.requested} onClick={() => void askMentor(mentor, item.skill)}>{mentor.requested ? 'Requested' : 'Ask to mentor'}</button></div>)}</div>}
          </article>)}
        </section>
        <section className="staff-panel" id="mentoring">
          <h2>Mentoring</h2>
          <form className="staff-form mentor-form" onSubmit={saveMentor} key={String(data.mentor_profile.is_mentor) + (data.mentor_profile.bio || '')}>
            <label className="check-label"><input type="checkbox" name="is_mentor" defaultChecked={data.mentor_profile.is_mentor} /> I'm happy to mentor colleagues in my skills</label>
            <label>Short intro for mentees<textarea name="bio" rows={2} maxLength={1000} defaultValue={data.mentor_profile.bio || ''} placeholder="For example: 8 years in platform engineering, happy to pair on Kubernetes." /></label>
            <button className="button" type="submit">Save mentor profile</button>
          </form>
          <h3>Requests to you</h3>
          {!mentoring.data?.incoming.length ? <p className="muted-note">None yet.</p> : <ul className="request-list">{mentoring.data.incoming.map((request) => <li key={request.id}><div><b>{request.person}</b> · {request.skill} <span className={`stage-pill stage-${request.status === 'ACCEPTED' ? 'selected' : request.status === 'DECLINED' ? 'rejected' : 'shortlisted'}`}>{request.status.toLowerCase()}</span>{request.message && <p>{request.message}</p>}{request.email && <small>Contact: {request.email}</small>}</div>
            {request.status === 'PENDING' && <div className="job-actions"><button className="button" type="button" onClick={() => void answer(request, true)}>Accept</button><button className="button secondary" type="button" onClick={() => void answer(request, false)}>Decline</button></div>}</li>)}</ul>}
          <h3>Your requests</h3>
          {!mentoring.data?.outgoing.length ? <p className="muted-note">Ask a mentor from the skills list.</p> : <ul className="request-list">{mentoring.data.outgoing.map((request) => <li key={request.id}><div><b>{request.person}</b> · {request.skill} <span className={`stage-pill stage-${request.status === 'ACCEPTED' ? 'selected' : request.status === 'DECLINED' ? 'rejected' : 'shortlisted'}`}>{request.status.toLowerCase()}</span>{request.email && <small> Contact: {request.email}</small>}</div></li>)}</ul>}
        </section>
      </div>}
    </main></div>;
}
