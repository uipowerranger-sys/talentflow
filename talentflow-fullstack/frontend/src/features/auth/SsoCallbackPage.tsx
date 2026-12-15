import { useEffect, useRef, useState } from 'react';
import { useDispatch } from 'react-redux';
import { Link, useNavigate } from 'react-router-dom';
import { AuthLayout } from '../../components/AuthLayout';
import { api } from '../../lib/api';
import { signIn, type AppDispatch } from '../../store';

export function SsoCallbackPage() {
  const dispatch = useDispatch<AppDispatch>();
  const navigate = useNavigate();
  const [error, setError] = useState('');
  const handled = useRef(false);

  useEffect(() => {
    if (handled.current) return;
    handled.current = true;
    const params = new URLSearchParams(window.location.hash.slice(1));
    window.history.replaceState(null, '', window.location.pathname);
    const token = params.get('token');
    if (!token) { setError(params.get('error') || 'Sign-in did not complete. Please try again.'); return; }
    sessionStorage.setItem('talentflow-token', token);
    api<{ full_name: string; role: 'employee' | 'hr' | 'admin' }>('/auth/me')
      .then((user) => {
        dispatch(signIn({ name: user.full_name, role: user.role, token }));
        navigate(user.role === 'employee' ? '/jobs' : '/staff', { replace: true });
      })
      .catch((failure: unknown) => {
        sessionStorage.removeItem('talentflow-token');
        setError(failure instanceof Error ? failure.message : 'Sign-in did not complete.');
      });
  }, [dispatch, navigate]);

  return <AuthLayout>{error ? <><div role="alert" className="form-message">{error}</div><Link className="submit-button sso-button" to="/login">Back to sign in</Link></> : <p className="form-subtitle">Signing you in…</p>}</AuthLayout>;
}
