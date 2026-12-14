import { useState } from 'react';
import { LogIn, LogOut, UserRound } from 'lucide-react';

import { useAuth } from '../../hooks/useAuth';

import {
  getApiErrorMessage,
} from '../../utils/apiErrors';

export function HeaderAccountActions() {

  const auth = useAuth();

  const [error, setError] = useState('');

  async function logout() {

    setError('');

    try {

      await auth.logout();

    } catch (err) {

      setError(getApiErrorMessage(err));
    }
  }

  if (auth.isLoading) {

    return (
      <span
        className="text-xs text-slate-500"
        role="status"
      >
        <span className="hidden sm:inline">
          Đang kiểm tra phiên
        </span>
      </span>
    );
  }

  if (auth.state.status === 'error') {

    return (
      <button
        type="button"
        onClick={() => void auth.refreshSession()}
        className="text-xs text-[#0f766e] font-semibold"
        title="Kiểm tra lại phiên đăng nhập"
      >
        Thử lại
      </button>
    );
  }

  if (!auth.isAuthenticated) {

    return (
      <a
        href="/login"
        className="inline-flex items-center justify-center gap-2 rounded-full bg-[#173a45] px-4 py-2.5 text-xs font-semibold text-[#f9e7c7] hover:bg-[#204c57]"
        aria-label="Đăng nhập"
        title="Đăng nhập"
      >
        <LogIn size={16} />
        <span className="hidden sm:inline">
          Đăng nhập
        </span>
      </a>
    );
  }

  return (
    <div className="relative flex items-center gap-2">

      <div className="hidden items-center gap-2 xl:flex">

        <UserRound size={18} />

        <span className="max-w-28 truncate text-xs font-semibold">
          {auth.user?.full_name}
        </span>

      </div>

      <button
        type="button"
        disabled={auth.isBusy}
        onClick={() => void logout()}
        title="Đăng xuất"
        aria-label="Đăng xuất"
        className="rounded-full border border-[#d5e1de] bg-white p-2.5 text-[#173a45] disabled:opacity-50"
      >
        <LogOut size={17} />
      </button>

      {error && (
        <div
          role="alert"
          className="absolute right-0 top-full z-50 mt-2 w-64 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-800 shadow"
        >
          {error}
        </div>
      )}

    </div>
  );
}
