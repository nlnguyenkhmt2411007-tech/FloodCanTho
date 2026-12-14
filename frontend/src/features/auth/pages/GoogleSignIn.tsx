import { useEffect, useRef, useState } from 'react';
import { authApi } from '../../../services/authApi';
import { useAuth } from '../../../hooks/useAuth';
import { getApiErrorMessage } from '../../../utils/apiErrors';
import './FinalAuth.css';

type CredentialResponse = { credential?: string };
type GoogleId = {
  initialize(config: { client_id: string; nonce: string; callback: (response: CredentialResponse) => void; ux_mode: 'popup'; auto_select: false }): void;
  renderButton(parent: HTMLElement, options: { theme: 'outline'; size: 'large'; shape: 'pill'; type: 'standard'; text: 'continue_with' | 'signup_with'; width: number; locale: 'vi' }): void;
};
const googleId = () => (window as Window & { google?: { accounts?: { id?: GoogleId } } }).google?.accounts?.id;
const clientId = (import.meta as ImportMeta & { env?: Record<string, string | undefined> }).env?.VITE_GOOGLE_CLIENT_ID?.trim() ?? '';
let scriptPromise: Promise<GoogleId> | undefined;
function loadGoogle(): Promise<GoogleId> {
  const existing = googleId();
  if (existing) return Promise.resolve(existing);
  if (scriptPromise) return scriptPromise;
  scriptPromise = new Promise<GoogleId>((resolve, reject) => {
    const script = document.createElement('script');
    script.src = 'https://accounts.google.com/gsi/client?hl=vi';
    script.async = true;
    let timer: ReturnType<typeof setTimeout>;
    const fail = () => { clearTimeout(timer); script.remove(); reject(new Error('Google SDK unavailable')); };
    script.onload = () => { const sdk = googleId(); if (!sdk) { fail(); return; } clearTimeout(timer); resolve(sdk); };
    script.onerror = fail;
    timer = setTimeout(fail, 15000);
    document.head.append(script);
  }).catch(error => { scriptPromise = undefined; throw error; });
  return scriptPromise;
}

export function GoogleSignIn({ register, acceptTerms, rememberMe, disabled }: { register: boolean; acceptTerms: boolean; rememberMe: boolean; disabled: boolean }) {
  const auth = useAuth();
  const host = useRef<HTMLDivElement>(null);
  const [consent, setConsent] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [phase, setPhase] = useState<'loading' | 'ready' | 'busy' | 'error'>('loading');
  const [error, setError] = useState('');
  const latest = useRef({ auth, disabled, rememberMe, allowed: register ? acceptTerms : consent });
  latest.current = { auth, disabled, rememberMe, allowed: register ? acceptTerms : consent };
  useEffect(() => {
    const node = host.current;
    if (!node) return;
    const controller = new AbortController();
    let alive = true, used = false;
    let expiryTimer: ReturnType<typeof setTimeout> | undefined;
    setPhase('loading'); setError(''); node.replaceChildren();
    if (!/^[A-Za-z0-9._-]+\.apps\.googleusercontent\.com$/.test(clientId)) {
      setError('Google Login chưa được cấu hình Client ID.'); setPhase('error');
      return () => { alive = false; controller.abort(); };
    }
    void (async () => {
      try {
        const sdk = await loadGoogle();
        if (!alive) return;
        const challenge = await authApi.googleChallenge(controller.signal);
        if (!alive) return;
        const expires = Date.parse(challenge.expires_at);
        if (!Number.isFinite(expires) || expires <= Date.now()) throw new Error('Expired Google challenge');
        sdk.initialize({ client_id: clientId, nonce: challenge.nonce, ux_mode: 'popup', auto_select: false, callback: response => {
          if (!alive || used) return;
          const current = latest.current;
          if (current.disabled || current.auth.isBusy || current.auth.isAuthenticated) return;
          if (register && !current.allowed) { setError('Vui lòng đồng ý điều khoản đăng ký trước khi tiếp tục.'); return; }
          if (Date.now() >= expires || !response.credential || response.credential.length > 16384) {
            used = true; node.replaceChildren(); setError('Phiên Google đã hết hạn hoặc không hợp lệ. Hãy thử lại.'); setPhase('error'); return;
          }
          used = true; clearTimeout(expiryTimer); setPhase('busy'); setError('');
          void current.auth.googleLogin({ credential: response.credential, nonce: challenge.nonce, remember_me: current.rememberMe, accept_terms: current.allowed }).then(() => {
            // AuthProvider may switch its state before this promise resolves; navigate even if the button unmounts.
            if (window.location.pathname.replace(/\/+$/, '') === (register ? '/register' : '/login')) window.location.replace('/');
          }).catch(e => { if (alive) { node.replaceChildren(); setError(getApiErrorMessage(e)); setPhase('error'); } });
        }});
        sdk.renderButton(node, { theme: 'outline', size: 'large', shape: 'pill', type: 'standard', text: register ? 'signup_with' : 'continue_with', width: Math.max(200, Math.min(400, Math.floor(node.clientWidth || 320))), locale: 'vi' });
        setPhase('ready');
        expiryTimer = setTimeout(() => { if (alive && !used) { used = true; node.replaceChildren(); setError('Phiên Google đã hết hạn. Hãy làm mới để tiếp tục.'); setPhase('error'); } }, Math.max(0, expires - Date.now()));
      } catch (e) {
        if (alive) { setError(e instanceof Error && e.message === 'Google SDK unavailable' ? 'Không tải được dịch vụ Google. Kiểm tra kết nối mạng và thử lại.' : getApiErrorMessage(e)); setPhase('error'); }
      }
    })();
    return () => { alive = false; controller.abort(); clearTimeout(expiryTimer); node.replaceChildren(); };
  }, [attempt, register]);
  const blocked = disabled || auth.isBusy || auth.isAuthenticated || phase !== 'ready' || (register && !acceptTerms);
  return <section className="fc29-google" aria-label="Xác thực bằng Google">
    <div className="fc29-google-divider"><span/>Hoặc tiếp tục với<span/></div>
    {!register && <label className="fc29-google-consent"><input type="checkbox" checked={consent} disabled={disabled || phase === 'busy'} onChange={e => setConsent(e.target.checked)}/><span>Tôi đồng ý điều khoản đăng ký nếu Google tạo tài khoản mới. <a href="/register">Xem điều khoản</a></span></label>}
    <div className="fc29-google-host" ref={host} inert={blocked} aria-disabled={blocked}/>
    {register && !acceptTerms && <small>Đồng ý điều khoản ở biểu mẫu đăng ký để sử dụng Google.</small>}
    {phase === 'loading' && <p role="status">Đang kết nối Google…</p>}
    {phase === 'busy' && <p role="status">Đang xác thực tài khoản…</p>}
    {error && <p role="alert" className="fc29-google-error">{error}</p>}
    {phase === 'error' && <button type="button" className="fc29-google-retry" disabled={disabled || auth.isBusy} onClick={() => setAttempt(n => n + 1)}>Thử lại Google Login</button>}
  </section>;
}
