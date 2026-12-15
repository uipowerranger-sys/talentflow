import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../lib/api';

type PipelineItem = { application_id: number; job_id: number; job_title: string; job_open: boolean; employee_name: string; employee_email: string;
  department: string | null; match_score: number; status: string; label: string; note: string | null; created_at: string };
type Pipeline = { stages: { status: string; label: string }[]; transitions: Record<string, string[]>; applications: PipelineItem[] };

const PAST: Record<string, string> = { SHORTLISTED: 'shortlisted', INTERVIEW: 'invited to interview', SELECTED: 'selected', REJECTED: 'declined' };
const ACTION_LABELS: Record<string, string> = { SHORTLISTED: 'Shortlist', INTERVIEW: 'Invite to interview', SELECTED: 'Select', REJECTED: 'Reject' };

export function PipelineBoard({ jobs }: { jobs: { job_id: number; title: string }[] }) {
  const client = useQueryClient();
  const [jobId, setJobId] = useState('');
  const [showClosed, setShowClosed] = useState(false);
  const [notice, setNotice] = useState('');
  const { data } = useQuery({ queryKey: ['hr-pipeline', jobId], queryFn: () => api<Pipeline>(`/hr/applications${jobId ? `?job_id=${jobId}` : ''}`), refetchInterval: 15000 });

  async function move(item: PipelineItem, status: string) {
    let note: string | null = null;
    if (status === 'REJECTED' || status === 'INTERVIEW' || status === 'SELECTED') {
      const prompt = status === 'REJECTED' ? 'Optional message to the employee (for example, feedback):' : status === 'INTERVIEW' ? 'Optional interview details for the employee:' : 'Optional message to the employee:';
      const answer = window.prompt(prompt, '');
      if (answer === null) return;
      note = answer;
    }
    if (status === 'SELECTED' && !window.confirm(`Select ${item.employee_name} for ${item.job_title}? The job closes and other open applications are declined automatically.`)) return;
    try {
      const result = await api<{ other_applications_closed: number }>(`/hr/applications/${item.application_id}/status`, { method: 'PUT', body: JSON.stringify({ status, note }) });
      setNotice(`${item.employee_name} ${PAST[status]} for ${item.job_title}.${result.other_applications_closed ? ` ${result.other_applications_closed} other applicant(s) were told the role is filled.` : ''}`);
      await Promise.all([client.invalidateQueries({ queryKey: ['hr-pipeline'] }), client.invalidateQueries({ queryKey: ['hr-jobs'] }), client.invalidateQueries({ queryKey: ['hr-employees'] }), client.invalidateQueries({ queryKey: ['hr-insights'] })]);
    } catch (error) { setNotice(error instanceof Error ? error.message : 'Could not update the application.'); }
  }

  const stages = (data?.stages || []).filter((stage) => showClosed || ['APPLIED', 'SHORTLISTED', 'INTERVIEW'].includes(stage.status));
  const items = data?.applications || [];
  return <section className="staff-panel pipeline-panel" id="hr-pipeline">
    <div className="panel-head"><div><h2>Hiring pipeline</h2><p>Move applicants through each stage. Employees are notified at every step.</p></div>
      <div className="filter-row"><label>Job<select value={jobId} onChange={(event) => setJobId(event.target.value)}><option value="">All my jobs</option>{jobs.map((job) => <option key={job.job_id} value={job.job_id}>{job.title}</option>)}</select></label>
        <label className="check-label"><input type="checkbox" checked={showClosed} onChange={(event) => setShowClosed(event.target.checked)} /> Show decided</label></div></div>
    {notice && <p role="status" className="staff-notice">{notice}</p>}
    <div className="pipeline-board" style={{ gridTemplateColumns: `repeat(${stages.length || 1}, minmax(200px, 1fr))` }}>
      {stages.map((stage) => { const column = items.filter((item) => item.status === stage.status); return <div className="pipeline-column" key={stage.status}>
        <h3>{stage.label} <span>{column.length}</span></h3>
        {column.length === 0 ? <p className="muted-note">None</p> : column.map((item) => <article className="pipeline-card" key={item.application_id}>
          <strong>{item.employee_name}</strong><small>{item.job_title}</small><small>{item.department || 'No department'} · {item.match_score}% match</small>
          {item.note && <small className="muted-note">“{item.note}”</small>}
          {item.job_open && <div className="pipeline-actions">{(data?.transitions[item.status] || []).map((next) => <button key={next} type="button" className={`button ${next === 'REJECTED' ? 'secondary danger' : next === 'SELECTED' ? '' : 'secondary'}`} onClick={() => void move(item, next)}>{ACTION_LABELS[next]}</button>)}</div>}
        </article>)}
      </div>; })}
    </div>
  </section>;
}
