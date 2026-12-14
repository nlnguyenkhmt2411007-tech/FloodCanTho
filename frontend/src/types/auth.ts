/**
 * FloodCanTho UI 2.2
 * Authentication API Types
 *
 * Backend API: v2.0.0
 * Source: Backend OpenAPI and authentication schemas.
 */

import {
    isValidResourceId,
    type ResourceId,
    type ISODateTime,
    type MessageResponse,
  } from './api';
  
  // ==================================================
  // 01. AUTHENTICATION CONSTANTS
  // ==================================================
  
  export const AUTH_LIMITS = {
    FULL_NAME_MIN_LENGTH: 2,
    FULL_NAME_MAX_LENGTH: 150,
  
    EMAIL_MAX_LENGTH: 254,
  
    LOGIN_PASSWORD_MIN_LENGTH: 1,
  
    PASSWORD_MIN_LENGTH: 12,
    PASSWORD_MAX_LENGTH: 128,
  
    TOKEN_LENGTH: 64,
  
    GOOGLE_NONCE_LENGTH: 43,
    GOOGLE_CREDENTIAL_MAX_LENGTH: 16384,
  } as const;
  
  
  // ==================================================
  // 02. USER ROLES
  // ==================================================
  
  export const USER_ROLES = [
    'member',
    'moderator',
    'super_admin',
  ] as const;
  
  export type UserRole =
    typeof USER_ROLES[number];
  
  export const ROLE_LEVELS: Readonly<
    Record<UserRole, number>
  > = Object.freeze({
    member: 1,
    moderator: 2,
    super_admin: 3,
  });
  
  export const ROLE_LABELS: Readonly<
    Record<UserRole, string>
  > = Object.freeze({
    member: 'Thành viên',
    moderator: 'Kiểm duyệt viên',
    super_admin: 'Super Admin',
  });
  
  
  // ==================================================
  // 03. PUBLIC USER RESPONSE
  // ==================================================
  
  export interface UserResponse {
    id: ResourceId;
  
    full_name: string;
  
    email: string;
  
    avatar_url?: string | null;
  
    role: UserRole;
  
    email_verified: boolean;
  
    is_active: boolean;
  
    created_at: ISODateTime;
  
    updated_at: ISODateTime;
  
    last_login_at?: ISODateTime | null;
  }
  
  
  // ==================================================
  // 04. EMAIL REGISTRATION
  // ==================================================
  
  export interface EmailRequest {
    email: string;
  }
  
  export interface RegisterRequest
    extends EmailRequest {
  
    full_name: string;
  
    accept_terms: true;
  }
  
  export interface RegisterResponse
    extends MessageResponse {
  
    email_verification_required?: boolean;
  }
  
  
  // ==================================================
  // 05. EMAIL LOGIN
  // ==================================================
  
  export interface LoginRequest
    extends EmailRequest {
  
    password: string;
  
    remember_me?: boolean;
  }
  
  export interface AuthResponse
    extends MessageResponse {
  
    user: UserResponse;
  }
  
  
  // ==================================================
  // 06. GOOGLE LOGIN
  // ==================================================
  
  /**
   * API-level Google login request.
   *
   * Both credential and nonce are required.
   * Google browser binding is handled by
   * an HttpOnly cookie, not by JavaScript.
   */
  
  export interface GoogleLoginAPIRequest {
  
    credential: string;
  
    nonce: string;
  
    remember_me?: boolean;
  
    accept_terms?: boolean;
  }
  
  /**
 * Google challenge response.
 * Verified against backend/auth_api.py.
 */

export interface GoogleChallengeResponse {
  nonce: string;
  expires_at: ISODateTime;
}

export function isGoogleChallengeResponse(
  value: unknown,
): value is GoogleChallengeResponse {

  return (
    isRecord(value) &&
    isValidGoogleNonce(value.nonce) &&
    isDateTime(value.expires_at)
  );
}

export function isUsableGoogleChallenge(
  value: unknown,
  nowMs: number = Date.now(),
): value is GoogleChallengeResponse {

  return (
    Number.isFinite(nowMs) &&
    isGoogleChallengeResponse(value) &&
    Date.parse(value.expires_at) > nowMs
  );
}
  
  
  // ==================================================
  // 07. EMAIL VERIFICATION
  // ==================================================
  
  export interface TokenRequest {
    token: string;
  }
  
  export interface PasswordConfirmation {
    new_password: string;
  
    confirm_password: string;
  }
  
  export interface VerifyEmailRequest
    extends TokenRequest,
      PasswordConfirmation {}
  
  export type VerifyEmailResponse =
    MessageResponse;
  
  export type ResendVerificationRequest =
    EmailRequest;
  
  export type ResendVerificationResponse =
    MessageResponse;
  
  
  // ==================================================
  // 08. PASSWORD RECOVERY
  // ==================================================
  
  export type ForgotPasswordRequest =
    EmailRequest;
  
  export type ForgotPasswordResponse =
    MessageResponse;
  
  export interface ResetPasswordRequest
    extends TokenRequest,
      PasswordConfirmation {}
  
  export type ResetPasswordResponse =
    MessageResponse;
  
  
  // ==================================================
  // 09. CHANGE PASSWORD
  // ==================================================
  
  export interface ChangePasswordRequest
    extends PasswordConfirmation {
  
    current_password: string;
  }
  
  export type ChangePasswordResponse =
    MessageResponse;
  
  
  // ==================================================
  // 10. PROFILE MANAGEMENT
  // ==================================================
  
  export interface UpdateProfileRequest {
  avatar_data?: string | null;
    full_name: string;
  }
  
  export type UpdateProfileResponse =
    UserResponse;
  
  export type CurrentUserResponse =
    UserResponse;
  
  export type LogoutResponse =
    MessageResponse;
  
  
  // ==================================================
  // 11. FRONTEND AUTHENTICATION STATE
  // ==================================================
  
  /**
   * Internal frontend state.
   * This is not a Backend response schema.
   */
  
  export type AuthState =
  
    | {
        status: 'loading';
        user: null;
        error: null;
      }
  
    | {
        status: 'anonymous';
        user: null;
        error: null;
      }
  
    | {
        status: 'authenticated';
        user: UserResponse;
        error: null;
      }
  
    | {
        status: 'error';
        user: null;
        error: string;
      };
  
  
  // ==================================================
  // 12. RUNTIME ROLE GUARDS
  // ==================================================
  
  export function isUserRole(
    value: unknown,
  ): value is UserRole {
  
    return (
      typeof value === 'string' &&
      USER_ROLES.some(role => role === value)
    );
  }
  
  /**
   * UI permission helper only.
   * Backend authorization remains authoritative.
   */
  
  export function hasMinimumRole(
    actualRole: unknown,
    requiredRole: unknown,
  ): boolean {
  
    if (
      !isUserRole(actualRole) ||
      !isUserRole(requiredRole)
    ) {
      return false;
    }
  
    return (
      ROLE_LEVELS[actualRole] >=
      ROLE_LEVELS[requiredRole]
    );
  }
  
  
  // ==================================================
  // 13. TOKEN FORMAT GUARDS
  // ==================================================
  
  export function isValidAuthToken(
    value: unknown,
  ): value is string {
  
    return (
      typeof value === 'string' &&
      value.length === AUTH_LIMITS.TOKEN_LENGTH &&
      /^[A-Za-z0-9_-]+$/.test(value)
    );
  }
  
  export function isValidGoogleNonce(
    value: unknown,
  ): value is string {
  
    return (
      typeof value === 'string' &&
      value.length === AUTH_LIMITS.GOOGLE_NONCE_LENGTH &&
      /^[A-Za-z0-9_-]+$/.test(value)
    );
  }
  
  
  // ==================================================
  // 14. INTERNAL RESPONSE HELPERS
  // ==================================================
  
  function isRecord(
    value: unknown,
  ): value is Record<string, unknown> {
  
    return (
      typeof value === 'object' &&
      value !== null &&
      !Array.isArray(value)
    );
  }
  
  function isNonEmptyString(
    value: unknown,
  ): value is string {
  
    return (
      typeof value === 'string' &&
      value.trim().length > 0
    );
  }
  
  function isDateTime(
    value: unknown,
  ): value is ISODateTime {
  
    return (
      typeof value === 'string' &&
      /^\d{4}-\d{2}-\d{2}T/.test(value) &&
      Number.isFinite(Date.parse(value))
    );
  }
  
  function isOptionalNullableString(
    value: unknown,
  ): boolean {
  
    return (
      value === undefined ||
      value === null ||
      typeof value === 'string'
    );
  }
  
  
  // ==================================================
  // 15. USER RESPONSE VALIDATION
  // ==================================================
  
  export function isUserResponse(
    value: unknown,
  ): value is UserResponse {
  
    if (!isRecord(value)) {
      return false;
    }
  
    return (
      isValidResourceId(value.id) &&
  
      isNonEmptyString(value.full_name) &&
  
      isNonEmptyString(value.email) &&
  
      isOptionalNullableString(value.avatar_url) &&
  
      isUserRole(value.role) &&
  
      typeof value.email_verified === 'boolean' &&
  
      typeof value.is_active === 'boolean' &&
  
      isDateTime(value.created_at) &&
  
      isDateTime(value.updated_at) &&
  
      (
        value.last_login_at === undefined ||
        value.last_login_at === null ||
        isDateTime(value.last_login_at)
      )
    );
  }
  
  
  // ==================================================
  // 16. AUTHENTICATION RESPONSE VALIDATION
  // ==================================================
  
  export function isAuthResponse(
    value: unknown,
  ): value is AuthResponse {
  
    return (
      isRecord(value) &&
      typeof value.message === 'string' &&
      isUserResponse(value.user)
    );
  }
  
  export function isRegisterResponse(
    value: unknown,
  ): value is RegisterResponse {
  
    return (
      isRecord(value) &&
      typeof value.message === 'string' &&
      (
        value.email_verification_required === undefined ||
        typeof value.email_verification_required === 'boolean'
      )
    );
  }
  
  export function isMessageResponse(
    value: unknown,
  ): value is MessageResponse {
  
    return (
      isRecord(value) &&
      typeof value.message === 'string'
    );
  }
  
  
  // ==================================================
  // 17. ACTIVE ACCOUNT GUARD
  // ==================================================
  
  export function isActiveVerifiedUser(
    value: unknown,
  ): value is UserResponse {
  
    return (
      isUserResponse(value) &&
      value.email_verified === true &&
      value.is_active === true
    );
  }
  
  /**
   * Determines whether the current user can see
   * a role-restricted frontend feature.
   *
   * Never use this helper as a substitute for
   * Backend permission checks.
   */
  
  export function canAccessRole(
    user: unknown,
    requiredRole: UserRole,
  ): boolean {
  
    return (
      isActiveVerifiedUser(user) &&
      hasMinimumRole(user.role, requiredRole)
    );
  }
  