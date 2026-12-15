import { useState, type FormEvent } from 'react';
import { api } from '../../lib/api';

type ImportResult = { created: number; updated: number; deactivated: number; skipped: number; errors: { row: number; error: string }[] };

export function EmployeeImport() {
  const [result, setResult] = useState<ImportResult | null>(null);
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setNotice(''); setResult(null);
    const form = event.currentTarget;
    const file = (new FormData(form)).get('file');
    if (!(file instanceof File) || !file.size) { setNotice('Choose a CSV file first.'); return; }
    const body = new FormData(); body.append('file', file);
    setBusy(true);
    try { setResult(await api<ImportResult>('/admin/employees/import', { method: 'POST', body })); form.reset(); }
    catch (error) { setNotice(error instanceof Error ? error.message : 'Import failed.'); }
    finally { setBusy(false); }
  }

  return <section className="staff-panel">
    <h2>Import employees from your HR system</h2>
    <p>Upload a CSV export from Workday, BambooHR, SAP SuccessFactors or a spreadsheet. Columns: <b>email</b> (required), full name, employee ID, department, years of experience, education, and status. Rows marked <i>inactive</i> or <i>terminated</i> deactivate the account. Imported employees sign in with your company account.</p>
    <form className="staff-form" onSubmit={upload}>
      <label>Employee CSV<input name="file" type="file" accept=".csv,text/csv" required /></label>
      <button className="button" type="submit" disabled={busy}>{busy ? 'Importing…' : 'Import employees'}</button>
    </form>
    {notice && <p role="alert" className="staff-notice">{notice}</p>}
    {result && <div role="status" className="staff-notice">
      <b>{result.created}</b> created · <b>{result.updated}</b> updated · <b>{result.deactivated}</b> deactivated · <b>{result.skipped}</b> skipped
      {result.errors.length > 0 && <ul className="import-errors">{result.errors.slice(0, 20).map((item) => <li key={item.row}>Row {item.row}: {item.error}</li>)}{result.errors.length > 20 && <li>…and {result.errors.length - 20} more</li>}</ul>}
    </div>}
    <p className="muted-note">HR systems can also push changes automatically to <code>POST /api/integrations/hris/employees</code> with the <code>X-Api-Key</code> header once <code>HRIS_SYNC_TOKEN</code> is set.</p>
  </section>;
}
