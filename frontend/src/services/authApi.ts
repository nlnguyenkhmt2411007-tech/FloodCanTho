/**
 * FloodCanTho UI 2.2 - Authentication Service
 */

import { apiClient } from './apiClient';
import {
  API_CONFIG,
  AUTH_ENDPOINTS as E,
} from '../config/api';

import type {
  SecureApiClient,
  ApiRequestOptions,
  MessageResponse,
} from '../types/api';

import {
  isAuthResponse,
  isRegisterResponse,
  isMessageResponse,
  isUserResponse,
  isUsableGoogleChallenge,

  type RegisterRequest,
  type RegisterResponse,
  type LoginRequest,
  type AuthResponse,
  type GoogleLoginAPIRequest,
  type GoogleChallengeResponse,
  type VerifyEmailRequest,
  type ResendVerificationRequest,
  type ForgotPasswordRequest,
  type ResetPasswordRequest,
  type ChangePasswordRequest,
  type UpdateProfileRequest,
  type UserResponse,
} from '../types/auth';

import {
  createTransportError,
} from '../utils/apiErrors';


export function createAuthApi(
  client: SecureApiClient = apiClient,
) {

  async function checked<T>(
    path: string,
    guard: (value: unknown) => value is T,
    options: ApiRequestOptions,
  ): Promise<T> {

    const response = await client.request<unknown>(
      path,
      options,
    );

    if (!guard(response)) {
      throw createTransportError('invalid_response');
    }

    return response;
  }

  function post<T>(
    path: string,
    guard: (value: unknown) => value is T,
    data?: unknown,
    signal?: AbortSignal,
  ): Promise<T> {

    const options: ApiRequestOptions =
      data === undefined
        ? {
            method: 'POST',
            timeoutMs: API_CONFIG.AUTH_TIMEOUT_MS,
            signal,
          }
        : {
            method: 'POST',
            timeoutMs: API_CONFIG.AUTH_TIMEOUT_MS,
            signal,
            json: data,
          };

    return checked(path, guard, options);
  }

  return Object.freeze({

    register(
      data: RegisterRequest,
      signal?: AbortSignal,
    ): Promise<RegisterResponse> {

      return post(
        E.REGISTER,
        isRegisterResponse,
        data,
        signal,
      );
    },

    verifyEmail(
      data: VerifyEmailRequest,
      signal?: AbortSignal,
    ): Promise<MessageResponse> {

      return post(
        E.VERIFY_EMAIL,
        isMessageResponse,
        data,
        signal,
      );
    },

    resendVerification(
      data: ResendVerificationRequest,
      signal?: AbortSignal,
    ): Promise<MessageResponse> {

      return post(
        E.RESEND_VERIFICATION,
        isMessageResponse,
        data,
        signal,
      );
    },

    login(
      data: LoginRequest,
      signal?: AbortSignal,
    ): Promise<AuthResponse> {

      return post(
        E.LOGIN,
        isAuthResponse,
        data,
        signal,
      );
    },

    logout(
      signal?: AbortSignal,
    ): Promise<MessageResponse> {

      return post(
        E.LOGOUT,
        isMessageResponse,
        undefined,
        signal,
      );
    },

    googleChallenge(
      signal?: AbortSignal,
    ): Promise<GoogleChallengeResponse> {

      return post(
        E.GOOGLE_CHALLENGE,
        isUsableGoogleChallenge,
        undefined,
        signal,
      );
    },

    googleLogin(
      data: GoogleLoginAPIRequest,
      signal?: AbortSignal,
    ): Promise<AuthResponse> {

      return post(
        E.GOOGLE_LOGIN,
        isAuthResponse,
        data,
        signal,
      );
    },

    me(
      signal?: AbortSignal,
    ): Promise<UserResponse> {

      return checked(
        E.ME,
        isUserResponse,
        {
          method: 'GET',
          signal,
        },
      );
    },

    updateProfile(
      data: UpdateProfileRequest,
      signal?: AbortSignal,
    ): Promise<UserResponse> {

      return checked(
        E.PROFILE,
        isUserResponse,
        {
          method: 'PATCH',
          json: data,
          signal,
        },
      );
    },

    forgotPassword(
      data: ForgotPasswordRequest,
      signal?: AbortSignal,
    ): Promise<MessageResponse> {

      return post(
        E.FORGOT_PASSWORD,
        isMessageResponse,
        data,
        signal,
      );
    },

    resetPassword(
      data: ResetPasswordRequest,
      signal?: AbortSignal,
    ): Promise<MessageResponse> {

      return post(
        E.RESET_PASSWORD,
        isMessageResponse,
        data,
        signal,
      );
    },

    changePassword(
      data: ChangePasswordRequest,
      signal?: AbortSignal,
    ): Promise<MessageResponse> {

      return post(
        E.CHANGE_PASSWORD,
        isMessageResponse,
        data,
        signal,
      );
    },

  });
}

export const authApi = createAuthApi();

export default authApi;
