import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';

type Notice = { id: number; kind: string; title: string; body: string; link: string | null; read: boolean; created_at: string };

export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();
  const client = useQueryClient();
  const { data } = useQuery({ queryKey: ['notifications'], queryFn: () => api<{ unread: number; notifications: Notice[] }>('/notifications'), refetchInterval: 20000 });
  useEffect(() => {
    if (!open) return;
    const close = (event: MouseEvent) => { if (ref.current && !ref.current.contains(event.target as Node)) setOpen(false); };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [open]);
  async function markRead(ids?: number[]) {
    await api('/notifications/read', { method: 'POST', body: JSON.stringify({ ids: ids || null }) });
    await client.invalidateQueries({ queryKey: ['notifications'] });
  }
  function openNotice(item: Notice) {
    void markRead([item.id]); setOpen(false);
    if (!item.link) return;
    const [path, hash] = item.link.split('#');
    navigate(path + (hash ? `#${hash}` : ''));
    if (hash) window.setTimeout(() => window.dispatchEvent(new HashChangeEvent('hashchange')), 0);
  }
  const unread = data?.unread || 0;
  return <div className="bell" ref={ref}>
    <button type="button" className="bell-button" aria-label={`Notifications${unread ? `, ${unread} unread` : ''}`} aria-expanded={open} onClick={() => setOpen(!open)}>
      <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.94 1.94 0 0 0 3.4 0" /></svg>
      {unread > 0 && <b className="bell-count">{unread > 9 ? '9+' : unread}</b>}
    </button>
    {open && <div className="bell-panel" role="dialog" aria-label="Notifications">
      <div className="bell-head"><strong>Notifications</strong>{unread > 0 && <button type="button" onClick={() => void markRead()}>Mark all read</button>}</div>
      {!data?.notifications.length ? <p className="muted-note">You're all caught up.</p> : <ul>{data.notifications.map((item) => <li key={item.id} className={item.read ? '' : 'unread'}>
        <button type="button" onClick={() => openNotice(item)}><strong>{item.title}</strong><span>{item.body}</span><small>{new Date(item.created_at).toLocaleString()}</small></button>
      </li>)}</ul>}
    </div>}
  </div>;
}
