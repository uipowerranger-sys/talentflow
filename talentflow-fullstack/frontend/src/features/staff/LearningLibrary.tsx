import { useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../lib/api';

type Resource = { id: number; skill: string; title: string; url: string; provider: string | null; duration_hours: number | null };

export function LearningLibrary({ skills }: { skills: { id: number; name: string }[] }) {
  const [notice, setNotice] = useState('');
  const query = useQuery({ queryKey: ['learning-resources'], queryFn: () => api<Resource[]>('/hr/learning-resources') });
  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setNotice('');
    const form = event.currentTarget; const data = new FormData(form);
    const duration = String(data.get('duration_hours') || '');
    try {
      await api('/hr/learning-resources', { method: 'POST', body: JSON.stringify({ skill: data.get('skill'), title: data.get('title'), url: data.get('url'), provider: data.get('provider') || null, duration_hours: duration ? Number(duration) : null }) });
      form.reset(); setNotice('Course added. Employees missing this skill will see it on their growth page.'); await query.refetch();
    } catch (error) { setNotice(error instanceof Error ? error.message : 'Could not add the course.'); }
  }
  async function remove(resource: Resource) {
    if (!window.confirm(`Remove “${resource.title}”?`)) return;
    try { await api(`/hr/learning-resources/${resource.id}`, { method: 'DELETE' }); await query.refetch(); }
    catch (error) { setNotice(error instanceof Error ? error.message : 'Could not remove the course.'); }
  }
  return <section className="staff-panel" id="hr-learning">
    <h2>Learning library <span>({query.data?.length || 0})</span></h2>
    <p>Link courses to skills. Employees see them as suggestions for the skills their next roles need.</p>
    <form className="staff-form" onSubmit={add}>
      <label>Skill<select name="skill" required defaultValue=""><option value="" disabled>Select a skill</option>{skills.map((skill) => <option key={skill.id}>{skill.name}</option>)}</select></label>
      <label>Course title<input name="title" required minLength={2} maxLength={200} /></label>
      <label>Link<input name="url" type="url" required placeholder="https://" /></label>
      <div className="staff-form-row"><label>Provider<input name="provider" maxLength={120} placeholder="e.g. LinkedIn Learning" /></label><label>Hours<input name="duration_hours" type="number" min="0" step="0.5" /></label></div>
      <button className="button" type="submit">Add course</button>
    </form>
    {notice && <p role="status" className="staff-notice">{notice}</p>}
    {!!query.data?.length && <ul className="learn-links library">{query.data.map((resource) => <li key={resource.id}><span><b>{resource.skill}</b> · <a href={resource.url} target="_blank" rel="noreferrer">{resource.title}</a>{resource.provider && <small> · {resource.provider}</small>}</span><button type="button" className="text-link" onClick={() => void remove(resource)}>Remove</button></li>)}</ul>}
  </section>;
}
