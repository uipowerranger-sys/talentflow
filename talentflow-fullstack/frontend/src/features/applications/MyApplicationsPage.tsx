import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../lib/api';
import { EmployeeHeader } from '../../components/EmployeeHeader';

type Step = { status: string; label: string; note: string | null; at: string };
type MyApplication = { application_id: number; job_title: string; category: string; employment_type: string; status: string; label: string;
  match_score: number; note: string | null; created_at: string; can_withdraw: boolean; history: Step[] };

const PATH = ['APPLIED', 'SHORTLISTED', 'INTERVIEW', 'SELECTED'];
const PATH_LABELS: Record<string, string> = { APPLIED: 'Applied', SHORTLISTED: 'Shortlisted', INTERVIEW: 'Interview', SELECTED: 'Selected' };

function Progress({ application }: { application: MyApplication }) {
  const reached = new Set(application.history.map((step) => step.status));
  const ended = application.status === 'REJECTED' || application.status === 'WITHDRAWN';
  return <ol className="stage-track" aria-label="Application progress">{PATH.map((stage) => {
    const done = reached.has(stage);
    const current = application.status === stage;
    return <li key={stage} className={`${done ? 'done' : ''} ${current ? 'current' : ''}`}><span aria-hidden="true">{done ? '✓' : ''}</span>{PATH_LABELS[stage]}{current && <span className="sr-only"> (current stage)</span>}</li>;
  })}{ended && <li className="ended"><span aria-hidden="true">×</span>{application.label}</li>}</ol>;
}

export function MyApplicationsPage() {
  const client = useQueryClient();
  const [notice, setNotice] = useState('');
  const { data, isLoading } = useQuery({ queryKey: ['my-applications'], queryFn: async () => (await api<{ applications: MyApplication[] }>('/applications/me')).applications, refetchInterval: 20000 });
  async function withdraw(item: MyApplication) {
    if (!window.confirm(`Withdraw your application for “${item.job_title}”? You can't undo this.`)) return;
    try { await api(`/applications/${item.application_id}/withdraw`, { method: 'POST' }); setNotice(`You withdrew from ${item.job_title}.`); await client.invalidateQueries({ queryKey: ['my-applications'] }); }
    catch (error) { setNotice(error instanceof Error ? error.message : 'Could not withdraw.'); }
  }
  const applications = data || [];
  const active = applications.filter((item) => item.can_withdraw).length;
  return <div className="app-page"><EmployeeHeader active="applications" />
    <main className="page-shell"><section className="page-intro"><div><div className="eyebrow light-eyebrow">Your moves</div><h1>My <span>applications.</span></h1><p>Track where each application stands. You'll get a notification whenever HR moves it forward.</p></div></section>
      <section className="staff-panel">
        <h2>Applications <span>({applications.length}, {active} in progress)</span></h2>
        {notice && <p role="status" className="staff-notice">{notice}</p>}
        {isLoading ? <p>Loading…</p> : !applications.length ? <div className="empty-state"><strong>No applications yet</strong><p>Find a role that fits and apply from the job search.</p></div> :
          <div className="application-cards">{applications.map((item) => <article className="application-card" key={item.application_id}>
            <header><div><h3>{item.job_title}</h3><small>{item.category} · {item.employment_type} · applied {new Date(item.created_at).toLocaleDateString()} · {item.match_score}% match</small></div><span className={`stage-pill stage-${item.status.toLowerCase()}`}>{item.label}</span></header>
            <Progress application={item} />
            {item.note && <p className="hr-note"><b>Message from HR:</b> {item.note}</p>}
            <details><summary>History</summary><ul className="history-list">{item.history.map((step, index) => <li key={index}><b>{step.label}</b> · {new Date(step.at).toLocaleString()}{step.note && <> — {step.note}</>}</li>)}</ul></details>
            {item.can_withdraw && <button className="button secondary" type="button" onClick={() => void withdraw(item)}>Withdraw</button>}
          </article>)}</div>}
      </section></main></div>;
}
