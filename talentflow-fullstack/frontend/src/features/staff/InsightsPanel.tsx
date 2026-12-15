import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api, apiBase } from '../../lib/api';

type Trend = { month: string; applications: number; internal_moves: number; jobs_posted: number };
type Insights = {
  filters: { start: string | null; end: string | null; department: string | null; departments: string[] };
  funnel: { status: string; label: string; count: number; percent: number }[];
  trends: Trend[];
  summary: { open_jobs: number; closed_jobs: number; active_employees: number; employees_with_resume: number; applications: number;
    applications_pending: number; internal_moves: number; average_days_to_fill: number | null; median_days_to_fill: number | null;
    average_applicant_match: number | null; employee_participation_percent: number; internal_mobility_percent: number; mentors: number };
  applications_by_status: Record<string, number>;
  applications_per_open_job: { job_id: number; title: string; applications: number; days_open: number }[];
  skill_gaps: { skill: string; open_jobs: number; employees_with_skill: number; coverage_percent: number }[];
  top_workforce_skills: { skill: string; employees: number }[];
  employees_by_department: { department: string; employees: number }[];
};

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return <div className="stat-tile"><span>{label}</span><strong>{value}</strong>{note && <small>{note}</small>}</div>;
}

function BarList({ rows, max, unit, empty }: { rows: { label: string; value: number; detail: string }[]; max: number; unit?: string; empty: string }) {
  if (!rows.length) return <p className="muted-note">{empty}</p>;
  return <table className="bar-list"><tbody>{rows.map((row) => <tr key={row.label} title={row.detail}>
    <th scope="row">{row.label}</th>
    <td className="bar-cell"><span className="bar-track"><span className="bar-fill" style={{ width: `${max ? Math.max(2, (100 * row.value) / max) : 0}%` }} /></span></td>
    <td className="bar-value">{row.value}{unit}</td>
  </tr>)}</tbody></table>;
}

function monthLabel(key: string) { const [year, month] = key.split('-').map(Number); return new Date(year, month - 1, 1).toLocaleDateString(undefined, { month: 'short' }); }

function TrendColumns({ title, series, field }: { title: string; series: Trend[]; field: keyof Omit<Trend, 'month'> }) {
  const max = Math.max(1, ...series.map((item) => item[field]));
  const total = series.reduce((sum, item) => sum + item[field], 0);
  return <figure className="trend"><figcaption><span>{title}</span><strong>{total}</strong><small>last 12 months</small></figcaption>
    <div className="trend-plot" role="img" aria-label={`${title} per month: ${series.map((item) => `${monthLabel(item.month)} ${item[field]}`).join(', ')}`}>
      {series.map((item) => <div className="trend-col" key={item.month} tabIndex={0}>
        <span className="trend-tip">{monthLabel(item.month)} {item.month.slice(0, 4)}: <b>{item[field]}</b></span>
        <span className="trend-bar" style={{ height: `${item[field] ? Math.max(4, (100 * item[field]) / max) : 0}%` }} />
      </div>)}
    </div>
    <div className="trend-axis"><span>{monthLabel(series[0]?.month || '2000-01')}</span><span>{monthLabel(series[series.length - 1]?.month || '2000-01')}</span></div>
  </figure>;
}

async function download(report: string, query: string) {
  const token = sessionStorage.getItem('talentflow-token');
  const response = await fetch(`${apiBase}/hr/reports/${report}.csv${query}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!response.ok) throw new Error(`Export failed (${response.status})`);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url; link.download = `talentflow-${report}.csv`; link.click();
  URL.revokeObjectURL(url);
}

const days = (value: number | null) => value === null ? '—' : `${value} d`;

export function InsightsPanel() {
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [department, setDepartment] = useState('');
  const [exportError, setExportError] = useState('');
  const params = new URLSearchParams();
  if (start) params.set('start', start);
  if (end) params.set('end', end);
  if (department) params.set('department', department);
  const query = params.toString() ? `?${params}` : '';
  const { data, isLoading, error } = useQuery({ queryKey: ['hr-insights', query], queryFn: () => api<Insights>(`/hr/insights${query}`), refetchInterval: 30000, placeholderData: (previous) => previous });
  if (isLoading) return <section className="staff-panel insights-panel"><p>Loading insights…</p></section>;
  if (error || !data) return <section className="staff-panel insights-panel"><p role="alert">{error instanceof Error ? error.message : 'Insights are unavailable.'}</p></section>;
  const s = data.summary;
  const maxApplications = Math.max(0, ...data.applications_per_open_job.map((item) => item.applications));
  const maxSkill = Math.max(0, ...data.top_workforce_skills.map((item) => item.employees));
  const maxDept = Math.max(0, ...data.employees_by_department.map((item) => item.employees));
  return <section className="staff-panel insights-panel" id="hr-insights">
    <div className="panel-head"><div><h2>Talent insights</h2>
    <p>How internal hiring is going and where the workforce has skill gaps. Updates every 30 seconds.</p></div>
      <div className="filter-row">
        <label>From<input type="date" value={start} max={end || undefined} onChange={(event) => setStart(event.target.value)} /></label>
        <label>To<input type="date" value={end} min={start || undefined} onChange={(event) => setEnd(event.target.value)} /></label>
        <label>Department<select value={department} onChange={(event) => setDepartment(event.target.value)}><option value="">All departments</option>{data.filters.departments.map((name) => <option key={name}>{name}</option>)}</select></label>
        {(start || end || department) && <button type="button" className="button secondary" onClick={() => { setStart(''); setEnd(''); setDepartment(''); }}>Clear</button>}
      </div></div>
    <div className="export-row"><span>Export CSV:</span>{[['applications', 'Applications'], ['employees', 'Employees & skills'], ['skill-gaps', 'Skill gaps'], ['trends', 'Monthly trends']].map(([report, label]) =>
      <button key={report} type="button" className="text-link" onClick={() => { setExportError(''); download(report, query).catch((failure: unknown) => setExportError(failure instanceof Error ? failure.message : 'Export failed')); }}>{label}</button>)}
      {exportError && <span role="alert" className="export-error">{exportError}</span>}</div>
    <div className="stat-grid">
      <Stat label="Open roles" value={String(s.open_jobs)} note={`${s.closed_jobs} closed`} />
      <Stat label="Applications" value={String(s.applications)} note={`${s.applications_pending} awaiting review`} />
      <Stat label="Internal moves" value={String(s.internal_moves)} note={`${s.internal_mobility_percent}% of employees`} />
      <Stat label="Average time to fill" value={days(s.average_days_to_fill)} note={s.median_days_to_fill === null ? 'No roles filled yet' : `median ${days(s.median_days_to_fill)}`} />
      <Stat label="Average applicant match" value={s.average_applicant_match === null ? '—' : `${s.average_applicant_match}%`} />
      <Stat label="Employees taking part" value={`${s.employee_participation_percent}%`} note={`${s.employees_with_resume} of ${s.active_employees} have an analysed resume`} />
    </div>
    <div className="trend-grid">
      <TrendColumns title="Applications" series={data.trends} field="applications" />
      <TrendColumns title="Internal moves" series={data.trends} field="internal_moves" />
      <TrendColumns title="Roles posted" series={data.trends} field="jobs_posted" />
    </div>
    <div className="insights-grid">
      <div>
        <h3>Hiring funnel</h3>
        <p className="muted-note">How many applications in the selected period reached each stage.</p>
        <BarList rows={data.funnel.map((step) => ({ label: step.label, value: step.count, detail: `${step.count} applications reached ${step.label} (${step.percent}% of applied)` }))} max={Math.max(0, ...data.funnel.map((step) => step.count))} empty="No applications in this period." />
      </div>
      <div>
        <h3>Skill gaps for open roles</h3>
        <p className="muted-note">Share of employees with an analysed resume who hold each skill your open roles need. Lowest coverage first.</p>
        {data.skill_gaps.length ? <table className="gap-table"><thead><tr><th scope="col">Skill</th><th scope="col">Open roles</th><th scope="col">Employees</th><th scope="col">Coverage</th></tr></thead><tbody>
          {data.skill_gaps.map((gap) => <tr key={gap.skill}><th scope="row">{gap.skill}</th><td>{gap.open_jobs}</td><td>{gap.employees_with_skill}</td>
            <td><span className={`coverage ${gap.coverage_percent < 20 ? 'low' : gap.coverage_percent < 50 ? 'medium' : 'good'}`}>{gap.coverage_percent < 20 ? '▲ ' : ''}{gap.coverage_percent}%</span></td></tr>)}
        </tbody></table> : <p className="muted-note">Post a role to see skill gaps.</p>}
      </div>
      <div>
        <h3>Applications per open role</h3>
        <p className="muted-note">Roles with few applications may need a wider pool or a review of required skills.</p>
        <BarList rows={data.applications_per_open_job.map((job) => ({ label: job.title, value: job.applications, detail: `${job.title}: ${job.applications} applications, open ${job.days_open} days` }))} max={maxApplications} empty="No open roles." />
      </div>
      <div>
        <h3>Most common skills in the workforce</h3>
        <BarList rows={data.top_workforce_skills.map((item) => ({ label: item.skill, value: item.employees, detail: `${item.employees} employees list ${item.skill}` }))} max={maxSkill} empty="No analysed resumes yet." />
      </div>
      <div>
        <h3>Employees by department</h3>
        <BarList rows={data.employees_by_department.map((item) => ({ label: item.department, value: item.employees, detail: `${item.department}: ${item.employees} employees` }))} max={maxDept} empty="No employees yet." />
      </div>
    </div>
  </section>;
}
