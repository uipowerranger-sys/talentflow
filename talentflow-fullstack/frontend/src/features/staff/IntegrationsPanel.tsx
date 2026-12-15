import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../lib/api';

type Run = { id: number; source: string; status: string; started_at: string; summary: { created: number; updated: number; deactivated: number; skipped: number; errors: unknown[] } | null; message: string | null };
type Status = { provider: string | null; provider_name: string | null; configured: boolean; deactivate_missing: boolean; push_enabled: boolean; available: { id: string; name: string }[]; runs: Run[] };

const SOURCE_NAMES: Record<string, string> = { bamboohr: 'BambooHR', workday: 'Workday', successfactors: 'SAP SuccessFactors', csv: 'CSV import', push: 'API push' };

export function IntegrationsPanel() {
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const query = useQuery({ queryKey: ['integrations'], queryFn: () => api<Status>('/admin/integrations') });
  async function syncNow() {
    setBusy(true); setNotice('');
    try {
      const run = await api<Run>('/admin/integrations/sync', { method: 'POST' });
      setNotice(run.status === 'succeeded' && run.summary ? `Sync finished: ${run.summary.created} created, ${run.summary.updated} updated, ${run.summary.deactivated} deactivated.` : `Sync failed: ${run.message}`);
      await query.refetch();
    } catch (error) { setNotice(error instanceof Error ? error.message : 'Sync failed.'); }
    finally { setBusy(false); }
  }
  const data = query.data;
  return <section className="staff-panel integrations-panel">
    <h2>HR-system connection</h2>
    {!data ? <p>Loading…</p> : <>
      <div className="integration-status">
        <div><span className={`status-dot ${data.configured ? 'on' : 'off'}`} aria-hidden="true" /><b>{data.configured ? `Connected to ${data.provider_name}` : 'No connector configured'}</b>
          <small>{data.configured ? `Employees sync on your schedule${data.deactivate_missing ? '; people who leave are deactivated automatically' : ''}.` : `Available: ${data.available.map((item) => item.name).join(', ')}. Your administrator sets HRIS_PROVIDER and its credentials on the API server.`}</small></div>
        {data.configured && <button className="button" type="button" disabled={busy} onClick={() => void syncNow()}>{busy ? 'Syncing…' : 'Sync now'}</button>}
      </div>
      <p className="muted-note">Automatic push from other systems: {data.push_enabled ? 'enabled' : 'off (set HRIS_SYNC_TOKEN to enable)'}.</p>
      {notice && <p role="status" className="staff-notice">{notice}</p>}
      <h3>Recent syncs</h3>
      {!data.runs.length ? <p className="muted-note">No syncs yet.</p> : <table className="gap-table"><thead><tr><th scope="col">When</th><th scope="col">Source</th><th scope="col">Result</th></tr></thead><tbody>
        {data.runs.map((run) => <tr key={run.id}><td>{new Date(run.started_at).toLocaleString()}</td><td>{SOURCE_NAMES[run.source] || run.source}</td>
          <td>{run.status === 'succeeded' && run.summary ? `${run.summary.created} created · ${run.summary.updated} updated · ${run.summary.deactivated} deactivated${run.summary.errors.length ? ` · ${run.summary.errors.length} errors` : ''}` : <span className="coverage low">Failed: {run.message}</span>}</td></tr>)}
      </tbody></table>}
    </>}
  </section>;
}
