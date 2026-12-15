import { EmployeeHeader } from './EmployeeHeader';
export function AppHeader({ activeView, onNavigate }: { name?: string; activeView: 'jobs' | 'saved'; onNavigate: (view: 'jobs' | 'saved') => void; onSignOut?: () => void }) {
  return <EmployeeHeader active={activeView} onJobsView={onNavigate} />;
}
