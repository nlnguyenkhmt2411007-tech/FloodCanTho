import { createContext } from 'react';

import type {
  AuthState,
  UserResponse,
  UserRole,
  LoginRequest,
  GoogleLoginAPIRequest,
  UpdateProfileRequest,
  ChangePasswordRequest,
} from '../types/auth';

export interface AuthContextValue {
  state: AuthState;
  user: UserResponse | null;

  isLoading: boolean;
  isAuthenticated: boolean;
  isBusy: boolean;

  isMember: boolean;
  isModerator: boolean;
  isSuperAdmin: boolean;

  hasRole: (role: UserRole) => boolean;

  refreshSession: () => Promise<void>;

  login: (
    data: LoginRequest,
  ) => Promise<UserResponse>;

  googleLogin: (
    data: GoogleLoginAPIRequest,
  ) => Promise<UserResponse>;

  logout: () => Promise<void>;

  updateProfile: (
    data: UpdateProfileRequest,
  ) => Promise<UserResponse>;

  changePassword: (
    data: ChangePasswordRequest,
  ) => Promise<void>;
}

export const AuthContext =
  createContext<AuthContextValue | null>(null);

AuthContext.displayName = 'AuthContext';
