import { useEffect, useState } from 'react';
import { AccountWorkspace } from '../components/AccountWorkspace';
import App from '../App';
import AuthPage from '../features/auth/pages/AuthPage';
import { isAuthRoute, extractAuthToken } from './authRoutes';

function normalizePath(value: string): string {
  return value.replace(/\/+$/, '') || '/';
}
const initialPath = normalizePath(window.location.pathname);
let initialToken: string | null = null;
if (initialPath === '/verify-email' || initialPath === '/reset-password') {
  initialToken = extractAuthToken(window.location.hash);
  window.history.replaceState(window.history.state, '', window.location.pathname);
}
function workspacePage(path: string): 'account' | 'moderation' | 'admin' | null {
  if (path === '/account') return 'account';
  if (path === '/moderation') return 'moderation';
  if (path === '/admin') return 'admin';
  return null;
}

export default function AppRouter() {
  const [path, setPath] = useState(() => normalizePath(window.location.pathname));

  useEffect(() => {
    const sync = () => setPath(normalizePath(window.location.pathname));
    const navigate = (event: MouseEvent) => {
      if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      const target = event.target;
      if (!(target instanceof Element)) return;
      const link = target.closest('a[href]');
      if (!(link instanceof HTMLAnchorElement) || link.hasAttribute('download') || (link.target && link.target !== '_self')) return;
      const url = new URL(link.href, window.location.href);
      if (url.origin !== window.location.origin || url.search || url.hash) return;
      const next = normalizePath(url.pathname);
      const current = normalizePath(window.location.pathname);
      // Auth links remain normal full-page links, including email token routes.
      if (!workspacePage(next) && !(next === '/' && workspacePage(current))) return;
      event.preventDefault();
      if (next !== current) window.history.pushState(null, '', next);
      setPath(next);
      window.scrollTo(0, 0);
    };
    document.addEventListener('click', navigate, true);
    window.addEventListener('popstate', sync);
    sync();
    return () => {
      document.removeEventListener('click', navigate, true);
      window.removeEventListener('popstate', sync);
    };
  }, []);

  const page = workspacePage(path);
  if (page) return <AccountWorkspace key={page} page={page} />;
  if (isAuthRoute(path)) return <AuthPage key={path} route={path} token={path === initialPath ? initialToken : null} />;
  return <App />;
}
