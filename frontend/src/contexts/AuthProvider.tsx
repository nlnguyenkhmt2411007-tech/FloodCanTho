import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';

import { AuthContext } from './AuthContext';
import { authApi } from '../services/authApi';

import {
  canAccessRole,
  isActiveVerifiedUser,
  type AuthState,
  type UserResponse,
  type UserRole,
  type LoginRequest,
  type GoogleLoginAPIRequest,
  type UpdateProfileRequest,
  type ChangePasswordRequest,
} from '../types/auth';

import {
  createHttpError,
  createTransportError,
  getApiErrorMessage,
  isUnauthorizedError,
} from '../utils/apiErrors';

const SESSION_CHANNEL =
  'floodcantho-auth-session-v2';

const INITIAL_STATE: AuthState = {
  status: 'loading',
  user: null,
  error: null,
};

const ANONYMOUS_STATE: AuthState = {
  status: 'anonymous',
  user: null,
  error: null,
};

interface AuthProviderProps {
  children: ReactNode;
}

function authenticatedState(
  user: UserResponse,
): AuthState {

  if (!isActiveVerifiedUser(user)) {
    throw createTransportError('invalid_response');
  }

  return {
    status: 'authenticated',
    user,
    error: null,
  };
}

export function AuthProvider({
  children,
}: AuthProviderProps) {

  const [state, setState] =
    useState<AuthState>(INITIAL_STATE);

  const [isBusy, setIsBusy] =
    useState(false);

  const mountedRef = useRef(false);
  const busyRef = useRef(false);
  const refreshPendingRef = useRef(false);
  const generationRef = useRef(0);

  const requestRef =
    useRef<AbortController | null>(null);

  const mutationRef =
    useRef<AbortController | null>(null);

  const channelRef =
    useRef<BroadcastChannel | null>(null);

  const notifySessionChanged = useCallback(() => {

    try {
      channelRef.current?.postMessage(
        'session_changed',
      );
    } catch {
      // Cross-tab synchronization is best effort.
    }

  }, []);

  const refreshSession = useCallback(async () => {

    if (!mountedRef.current) {
      return;
    }

    if (busyRef.current) {
      refreshPendingRef.current = true;
      return;
    }

    refreshPendingRef.current = false;

    requestRef.current?.abort();

    const controller = new AbortController();

    requestRef.current = controller;

    const generation = ++generationRef.current;

    const isCurrent = () => (
      mountedRef.current &&
      !controller.signal.aborted &&
      generationRef.current === generation
    );

    try {

      const user = await authApi.me(
        controller.signal,
      );

      if (isCurrent()) {
        setState(authenticatedState(user));
      }

    } catch (error) {

      if (!isCurrent()) {
        return;
      }

      if (isUnauthorizedError(error)) {
        setState(ANONYMOUS_STATE);
      } else {
        setState({
          status: 'error',
          user: null,
          error: getApiErrorMessage(error),
        });
      }

    } finally {

      if (requestRef.current === controller) {
        requestRef.current = null;
      }
    }

  }, []);

  useEffect(() => {

    mountedRef.current = true;
    setIsBusy(false);

    if (typeof BroadcastChannel !== 'undefined') {

      try {

        const channel =
          new BroadcastChannel(SESSION_CHANNEL);

        channelRef.current = channel;

        channel.onmessage = event => {

          if (event.data === 'session_changed') {
            void refreshSession();
          }
        };

      } catch {
        channelRef.current = null;
      }
    }

    const onVisibilityChange = () => {

      if (document.visibilityState === 'visible') {
        void refreshSession();
      }
    };

    const onOnline = () => {
      void refreshSession();
    };

    document.addEventListener(
      'visibilitychange',
      onVisibilityChange,
    );

    window.addEventListener(
      'online',
      onOnline,
    );

    void refreshSession();

    return () => {

      mountedRef.current = false;

      generationRef.current++;

      requestRef.current?.abort();
      mutationRef.current?.abort();

      requestRef.current = null;
      mutationRef.current = null;

      busyRef.current = false;
      refreshPendingRef.current = false;

      channelRef.current?.close();
      channelRef.current = null;

      document.removeEventListener(
        'visibilitychange',
        onVisibilityChange,
      );

      window.removeEventListener(
        'online',
        onOnline,
      );
    };

  }, [refreshSession]);

  const runMutation = useCallback(async <T,>(
    action: (signal: AbortSignal) => Promise<T>,
  ): Promise<T> => {

    if (!mountedRef.current) {
      throw createTransportError('aborted');
    }

    if (busyRef.current) {
      throw createHttpError(409);
    }

    busyRef.current = true;
    setIsBusy(true);

    generationRef.current++;

    requestRef.current?.abort();
    requestRef.current = null;

    const controller = new AbortController();

    mutationRef.current = controller;

    try {

      const result = await action(controller.signal);

      if (
        !mountedRef.current ||
        controller.signal.aborted
      ) {
        throw createTransportError('aborted');
      }

      return result;

    } catch (error) {

      if (
        mountedRef.current &&
        !controller.signal.aborted
      ) {
        refreshPendingRef.current = true;
      }

      throw error;

    } finally {

      if (mutationRef.current === controller) {

        mutationRef.current = null;
        busyRef.current = false;

        if (mountedRef.current) {

          setIsBusy(false);

          if (refreshPendingRef.current) {
            void refreshSession();
          }
        }
      }
    }

  }, [refreshSession]);

  const login = useCallback((
    data: LoginRequest,
  ): Promise<UserResponse> => {

    return runMutation(async signal => {

      const response =
        await authApi.login(data, signal);

      if (signal.aborted || !mountedRef.current) {
        throw createTransportError('aborted');
      }

      setState(authenticatedState(response.user));

      notifySessionChanged();

      return response.user;
    });

  }, [runMutation, notifySessionChanged]);

  const googleLogin = useCallback((
    data: GoogleLoginAPIRequest,
  ): Promise<UserResponse> => {

    return runMutation(async signal => {

      const response =
        await authApi.googleLogin(data, signal);

      if (signal.aborted || !mountedRef.current) {
        throw createTransportError('aborted');
      }

      setState(authenticatedState(response.user));

      notifySessionChanged();

      return response.user;
    });

  }, [runMutation, notifySessionChanged]);

  const logout = useCallback((): Promise<void> => {

    return runMutation(async signal => {

      try {

        await authApi.logout(signal);

      } catch (error) {

        if (!isUnauthorizedError(error)) {
          throw error;
        }
      }

      if (signal.aborted || !mountedRef.current) {
        throw createTransportError('aborted');
      }

      setState(ANONYMOUS_STATE);

      notifySessionChanged();
    });

  }, [runMutation, notifySessionChanged]);

  const updateProfile = useCallback((
    data: UpdateProfileRequest,
  ): Promise<UserResponse> => {

    return runMutation(async signal => {

      try {

        const user =
          await authApi.updateProfile(data, signal);

        if (signal.aborted || !mountedRef.current) {
          throw createTransportError('aborted');
        }

        setState(authenticatedState(user));

        notifySessionChanged();

        return user;

      } catch (error) {

        if (
          mountedRef.current &&
          !signal.aborted &&
          isUnauthorizedError(error)
        ) {
          setState(ANONYMOUS_STATE);
          notifySessionChanged();
        }

        throw error;
      }
    });

  }, [runMutation, notifySessionChanged]);

  const changePassword = useCallback((
    data: ChangePasswordRequest,
  ): Promise<void> => {

    return runMutation(async signal => {

      await authApi.changePassword(data, signal);

      if (signal.aborted || !mountedRef.current) {
        throw createTransportError('aborted');
      }

      setState(ANONYMOUS_STATE);

      notifySessionChanged();
    });

  }, [runMutation, notifySessionChanged]);

  const user = state.status === 'authenticated'
    ? state.user
    : null;

  const hasRole = useCallback((
    role: UserRole,
  ): boolean => {

    return canAccessRole(user, role);

  }, [user]);

  const value = useMemo(() => ({

    state,
    user,

    isLoading: state.status === 'loading',

    isAuthenticated:
      state.status === 'authenticated',

    isBusy,

    isMember: hasRole('member'),
    isModerator: hasRole('moderator'),
    isSuperAdmin: hasRole('super_admin'),

    hasRole,
    refreshSession,
    login,
    googleLogin,
    logout,
    updateProfile,
    changePassword,

  }), [
    state,
    user,
    isBusy,
    hasRole,
    refreshSession,
    login,
    googleLogin,
    logout,
    updateProfile,
    changePassword,
  ]);

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}
