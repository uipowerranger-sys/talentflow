import { useDispatch, useSelector } from 'react-redux';
import { Link, useNavigate } from 'react-router-dom';
import { signOut, type AppDispatch, type RootState } from '../store';
import { NotificationBell } from './NotificationBell';

export type EmployeeSection = 'jobs' | 'saved' | 'applications' | 'growth' | 'messages';

export function EmployeeHeader({ active, onJobsView }: { active: EmployeeSection; onJobsView?: (view: 'jobs' | 'saved') => void }) {
  const dispatch = useDispatch<AppDispatch>();
  const navigate = useNavigate();
  const name = useSelector((state: RootState) => state.auth.name);
  function jobs(view: 'jobs' | 'saved') { if (onJobsView) onJobsView(view); else navigate(view === 'saved' ? '/jobs?view=saved' : '/jobs'); }
  function logout() { dispatch(signOut()); navigate('/login', { replace: true }); }
  return <header className="topbar"><Link className="brand" to="/jobs"><span className="brand-mark" /><span>Talent<span className="brand-purple">Flow</span></span></Link>
    <nav className="top-nav">
      <button className={active === 'jobs' ? 'selected' : ''} onClick={() => jobs('jobs')}>Find jobs</button>
      <button className={active === 'saved' ? 'selected' : ''} onClick={() => jobs('saved')}>Saved jobs</button>
      <Link className={active === 'applications' ? 'selected' : ''} to="/applications">My applications</Link>
      <Link className={active === 'growth' ? 'selected' : ''} to="/growth">My growth</Link>
      <Link className={active === 'messages' ? 'selected' : ''} to="/messages">Messages to HR</Link>
    </nav>
    <div className="user-menu"><NotificationBell /><span className="avatar">{name.slice(0, 2).toUpperCase()}</span><span className="user-name">{name}</span><button onClick={logout}>Sign out</button></div></header>;
}
