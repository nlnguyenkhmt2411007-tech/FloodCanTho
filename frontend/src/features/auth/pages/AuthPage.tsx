import { GoogleSignIn } from './GoogleSignIn';
import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from 'react';

import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  LockKeyhole,
  Mail,
  ShieldCheck,
  Waves,
} from 'lucide-react';



import { authApi } from '../../../services/authApi';
import { useAuth } from '../../../hooks/useAuth';

import {
  AUTH_LIMITS,
  isValidAuthToken,
} from '../../../types/auth';

import {
  getApiErrorMessage,
} from '../../../utils/apiErrors';

import type {
  AuthRoute,
} from '../../../routes/authRoutes';

import './AuthPage.css';

const COPY = {
  '/login': {
    title: 'Chào mừng trở lại',
    description: 'Đăng nhập để kết nối và chia sẻ thông tin ngập lụt cùng cộng đồng.',
    button: 'Đăng nhập',
  },

  '/register': {
    title: 'Tham gia cùng chúng tôi',
    description: 'Tạo tài khoản để đóng góp thông tin và xây dựng cộng đồng an toàn hơn.',
    button: 'Tạo tài khoản',
  },

  '/verify-email': {
    title: 'Xác minh tài khoản',
    description: 'Thiết lập mật khẩu để hoàn tất đăng ký tài khoản FloodCanTho.',
    button: 'Xác minh tài khoản',
  },

  '/forgot-password': {
    title: 'Quên mật khẩu?',
    description: 'Nhập địa chỉ email để nhận hướng dẫn khôi phục tài khoản.',
    button: 'Gửi yêu cầu khôi phục',
  },

  '/reset-password': {
    title: 'Đặt lại mật khẩu',
    description: 'Thiết lập mật khẩu mới để tiếp tục sử dụng tài khoản.',
    button: 'Đặt lại mật khẩu',
  },
} as const;

interface Props {
  route: AuthRoute;
  token: string | null;
}

export default function AuthPage({
  route,
  token,
}: Props) {

  const auth = useAuth();

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');

  const [showPassword, setShowPassword] = useState(false);

  const [rememberMe, setRememberMe] = useState(false);
  const [acceptTerms, setAcceptTerms] = useState(false);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const locked = useRef(false);
  const mounted = useRef(true);

  const requestRef =
    useRef<AbortController | null>(null);

  useEffect(() => {
    mounted.current = true;

    return () => {
      mounted.current = false;
      requestRef.current?.abort();
    };
  }, []);

  const copy = COPY[route];

  const isLogin = route === '/login';
  const isRegister = route === '/register';

  const needsToken =
    route === '/verify-email' ||
    route === '/reset-password';

  const invalidToken =
    needsToken && !isValidAuthToken(token);

  const needsEmail =
    isLogin ||
    isRegister ||
    route === '/forgot-password';

  const needsPassword =
    isLogin || needsToken;

  const disabled = busy || auth.isBusy;

  async function submit(event: FormEvent) {

    event.preventDefault();

    if (locked.current || disabled || invalidToken) {
      return;
    }

    setError('');
    setSuccess('');

    if (
      needsToken &&
      (
        password.length < AUTH_LIMITS.PASSWORD_MIN_LENGTH ||
        password !== confirmPassword
      )
    ) {
      setError(
        'Mật khẩu cần có ít nhất 12 ký tự và hai mật khẩu phải trùng khớp.',
      );

      return;
    }

    if (isRegister && !acceptTerms) {
      setError('Bạn cần xác nhận điều khoản sử dụng.');
      return;
    }

    locked.current = true;
    setBusy(true);

    const controller = new AbortController();
    requestRef.current = controller;

    try {

      switch (route) {

        case '/login':

          await auth.login({
            email: email.trim(),
            password,
            remember_me: rememberMe,
          });

          if (mounted.current) {
            window.location.replace('/');
          }

          break;

        case '/register':

          await authApi.register({
            email: email.trim(),
            full_name: fullName.trim(),
            accept_terms: true,
          }, controller.signal);

          if (mounted.current) {
            setSuccess(
              'Nếu địa chỉ email đủ điều kiện, hướng dẫn xác minh sẽ được gửi đến hộp thư của bạn. Hãy kiểm tra cả thư rác.',
            );
          }

          break;

        case '/forgot-password':

          await authApi.forgotPassword({
            email: email.trim(),
          }, controller.signal);

          if (mounted.current) {
            setSuccess(
              'Nếu tài khoản phù hợp tồn tại, hướng dẫn đặt lại mật khẩu sẽ được gửi qua email.',
            );
          }

          break;

        case '/verify-email':

          if (!token) return;

          await authApi.verifyEmail({
            token,
            new_password: password,
            confirm_password: confirmPassword,
          }, controller.signal);

          if (mounted.current) {
            setSuccess(
              'Xác minh tài khoản thành công. Bạn có thể đăng nhập ngay.',
            );
          }

          break;

        case '/reset-password':

          if (!token) return;

          await authApi.resetPassword({
            token,
            new_password: password,
            confirm_password: confirmPassword,
          }, controller.signal);

          if (mounted.current) {
            void auth.refreshSession();

            setSuccess(
              'Mật khẩu đã được đặt lại. Vui lòng đăng nhập bằng mật khẩu mới.',
            );
          }

          break;
      }

    } catch (err) {

      if (mounted.current) {
        setError(getApiErrorMessage(err));
      }

    } finally {

      locked.current = false;

      if (mounted.current) {

        setBusy(false);
        setPassword('');
        setConfirmPassword('');
      }
    }
  }

  async function resendVerification() {

    if (!email.trim()) {
      setError('Vui lòng nhập địa chỉ email.');
      return;
    }

    if (locked.current || disabled) return;

    locked.current = true;

    setBusy(true);
    setError('');
    setSuccess('');

    const controller = new AbortController();
    requestRef.current = controller;

    try {

      await authApi.resendVerification({
        email: email.trim(),
      }, controller.signal);

      if (mounted.current) {
        setSuccess(
          'Nếu tài khoản đủ điều kiện, email xác minh sẽ được gửi lại.',
        );
      }

    } catch (err) {

      if (mounted.current) {
        setError(getApiErrorMessage(err));
      }

    } finally {

      locked.current = false;

      if (mounted.current) setBusy(false);
    }
  }

  return (

    <main className="fc-auth">

      <section className="fc-auth-story">

        <div className="fc-auth-story-content">

          <a href="/" className="fc-auth-brand">
            
            <div>
              <strong>FloodCanTho</strong>
              <small>KHÁM PHÁ MIỀN SÔNG NƯỚC</small>
            </div>
          </a>

          <div className="fc-auth-story-copy">

            <div className="fc-auth-eyebrow">
              <Waves size={18} />
              KHOA HỌC VÌ CỘNG ĐỒNG
            </div>

            <h1>
              Hiểu dòng nước.
              <br />
              <em>Chủ động tương lai.</em>
            </h1>

            <p>
              Kết nối dữ liệu khoa học với những câu chuyện
              thực tế, cùng xây dựng một Cần Thơ thích ứng
              tốt hơn trước nguy cơ ngập lụt.
            </p>

            <div className="fc-auth-story-note">
              <ShieldCheck size={23} />
              <span>
                Nghiên cứu khoa học, sẻ chia tri thức
                và đồng hành cùng cộng đồng.
              </span>
            </div>

          </div>

          <div className="fc-auth-photo-caption">
            CẦN THƠ · MIỀN TÂY NAM BỘ
          </div>

        </div>

      </section>

      <section className="fc-auth-main">

        <div className="fc-auth-top">

          <a href="/" className="fc-auth-back">
            <ArrowLeft size={17} />
            Trang chủ
          </a>

          <span>FLOODCANTHO</span>

        </div>

        <div className="fc-auth-form-wrap">

          <div className="fc-auth-form-heading">

            <div className="fc-auth-heading-icon">
              {needsToken
                ? <LockKeyhole size={25} />
                : <Waves size={25} />}
            </div>

            <h2>{copy.title}</h2>

            <p>{copy.description}</p>

          </div>

          {(isLogin || isRegister) && (
            <nav
              className="fc-auth-tabs"
              aria-label="Xác thực tài khoản"
            >
              <a
                href="/login"
                aria-current={isLogin ? 'page' : undefined}
                className={isLogin ? 'active' : ''}
              >
                Đăng nhập
              </a>

              <a
                href="/register"
                aria-current={isRegister ? 'page' : undefined}
                className={isRegister ? 'active' : ''}
              >
                Đăng ký
              </a>
            </nav>
          )}

          {auth.isAuthenticated && isLogin && (
            <div className="fc-auth-feedback success">
              Bạn đang đăng nhập với tài khoản {auth.user?.full_name}.
              {' '}<a href="/">Về trang chủ</a>
            </div>
          )}

          {error && (
            <div
              className="fc-auth-feedback error"
              role="alert"
            >
              {error}
            </div>
          )}

          {invalidToken ? (

            <div
              className="fc-auth-feedback error"
              role="alert"
            >
              Liên kết xác thực không hợp lệ hoặc đã bị thiếu mã.
              Vui lòng yêu cầu liên kết mới.

              <a href={
                route === '/verify-email'
                  ? '/register'
                  : '/forgot-password'
              }>
                Yêu cầu lại
              </a>
            </div>

          ) : success ? (

            <div
              className="fc-auth-success-panel"
              role="status"
            >

              <CheckCircle2 size={42} />

              <h3>Yêu cầu đã được xử lý</h3>

              <p>{success}</p>

              <a
                className="fc-auth-submit"
                href="/login"
              >
                Về trang đăng nhập
                <ArrowRight size={18} />
              </a>

              {isRegister && (
                <button
                  type="button"
                  className="fc-auth-link-button"
                  disabled={disabled}
                  onClick={() => void resendVerification()}
                >
                  Gửi lại email xác minh
                </button>
              )}

            </div>

          ) : (

            <form
              className="fc-auth-form"
              onSubmit={submit}
              aria-busy={disabled}
            >

              <fieldset disabled={disabled}>

                {isRegister && (
                  <label className="fc-auth-field">
                    Họ và tên
                    <input
                      required
                      autoComplete="name"
                      minLength={2}
                      maxLength={150}
                      value={fullName}
                      placeholder="Nhập họ và tên"
                      onChange={event =>
                        setFullName(event.target.value)
                      }
                    />
                  </label>
                )}

                {needsEmail && (
                  <label className="fc-auth-field">
                    Địa chỉ email

                    <div className="fc-auth-input-icon">
                      <Mail size={18} />
                      <input
                        required
                        type="email"
                        autoComplete="email"
                        maxLength={254}
                        placeholder="name@example.com"
                        value={email}
                        onChange={event =>
                          setEmail(event.target.value)
                        }
                      />
                    </div>
                  </label>
                )}

                {needsPassword && (
                  <label className="fc-auth-field">
                    {needsToken
                      ? 'Mật khẩu mới'
                      : 'Mật khẩu'}

                    <div className="fc-auth-input-icon">

                      <LockKeyhole size={18} />

                      <input
                        required
                        type={showPassword ? 'text' : 'password'}
                        autoComplete={
                          isLogin
                            ? 'current-password'
                            : 'new-password'
                        }
                        minLength={isLogin ? 1 : 12}
                        maxLength={128}
                        value={password}
                        placeholder="Nhập mật khẩu"
                        onChange={event =>
                          setPassword(event.target.value)
                        }
                      />

                      <button
                        type="button"
                        className="fc-auth-eye"
                        aria-label={
                          showPassword
                            ? 'Ẩn mật khẩu'
                            : 'Hiện mật khẩu'
                        }
                        aria-pressed={showPassword}
                        onClick={() =>
                          setShowPassword(value => !value)
                        }
                      >
                        {showPassword
                          ? <EyeOff size={18} />
                          : <Eye size={18} />}
                      </button>

                    </div>
                  </label>
                )}

                {needsToken && (
                  <label className="fc-auth-field">
                    Xác nhận mật khẩu

                    <input
                      required
                      type={showPassword ? 'text' : 'password'}
                      autoComplete="new-password"
                      minLength={12}
                      maxLength={128}
                      value={confirmPassword}
                      placeholder="Nhập lại mật khẩu mới"
                      onChange={event =>
                        setConfirmPassword(event.target.value)
                      }
                    />

                    <small>Tối thiểu 12 ký tự.</small>

                  </label>
                )}

                {isLogin && (
                  <div className="fc-auth-options">

                    <label className="fc-auth-check">
                      <input
                        type="checkbox"
                        checked={rememberMe}
                        onChange={event =>
                          setRememberMe(event.target.checked)
                        }
                      />
                      Ghi nhớ đăng nhập
                    </label>

                    <a href="/forgot-password">
                      Quên mật khẩu?
                    </a>

                  </div>
                )}

                {isRegister && (

                  <div className="fc-auth-consent">

                    <label className="fc-auth-check">

                      <input
                        required
                        type="checkbox"
                        checked={acceptTerms}
                        onChange={event =>
                          setAcceptTerms(event.target.checked)
                        }
                      />

                      <span>
                        Tôi đồng ý sử dụng FloodCanTho đúng
                        mục đích và cung cấp thông tin trung thực.
                      </span>

                    </label>

                    <details>

                      <summary>Điều khoản sử dụng</summary>

                      <p>
                        FloodCanTho là sản phẩm nghiên cứu học thuật.
                        Dữ liệu mô phỏng không phải dự báo ngập
                        thời gian thực. Người dùng chịu trách nhiệm
                        về nội dung đóng góp và không đăng tải
                        thông tin cá nhân của người khác khi chưa
                        được phép.
                      </p>

                    </details>

                  </div>

                )}

                <button
                  type="submit"
                  className="fc-auth-submit"
                  disabled={
                    disabled ||
                    (isRegister && !acceptTerms)
                  }
                >
                  {disabled
                    ? 'Đang xử lý...'
                    : copy.button}

                  <ArrowRight size={18} />
                </button>

              </fieldset>

              {isLogin && (
                <button
                  type="button"
                  className="fc-auth-link-button"
                  disabled={disabled}
                  onClick={() => void resendVerification()}
                >
                  Chưa nhận được email xác minh?
                </button>
              )}

            </form>

          )}

          {!success && (
            <div className="fc-auth-bottom-link">

              {isLogin ? (
                <>
                  Chưa có tài khoản?{' '}
                  <a href="/register">Đăng ký ngay</a>
                </>
              ) : (
                <a href="/login">
                  Quay về đăng nhập
                </a>
              )}

            </div>
          )}

          {(isLogin || isRegister) && !auth.isAuthenticated && !auth.isLoading && !success && <GoogleSignIn register={isRegister} acceptTerms={acceptTerms} rememberMe={rememberMe} disabled={disabled} />}
        <div className="fc-auth-security">
            <ShieldCheck size={16} />
            Kết nối và phiên đăng nhập được bảo vệ.
          </div>

        </div>

        <footer className="fc-auth-footer">
          FloodCanTho · Đồ án Khoa học Máy tính 1
          <br />
          Trường Đại học Kỹ thuật – Công nghệ Cần Thơ
        </footer>

      </section>

    </main>
  );
}
