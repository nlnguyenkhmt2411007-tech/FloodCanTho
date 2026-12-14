/**
 * FloodCanTho UI 2.2
 * Secure API Configuration
 */

import { isValidResourceId } from '../types/api';
import type { ResourceId } from '../types/api';


// 01. API CONFIGURATION

export const API_CONFIG = Object.freeze({
  BASE_URL: '/api',

  DEFAULT_TIMEOUT_MS: 15000,
  AUTH_TIMEOUT_MS: 30000,
  UPLOAD_TIMEOUT_MS: 60000,

  MIN_TIMEOUT_MS: 1000,
  MAX_TIMEOUT_MS: 120000,

  CREDENTIALS: 'same-origin',
  CACHE: 'no-store',
  REDIRECT: 'error',

} as const);


// 02. AUTHENTICATION ENDPOINTS

export const AUTH_ENDPOINTS = Object.freeze({
  REGISTER: '/auth/register',
  VERIFY_EMAIL: '/auth/verify-email',
  RESEND_VERIFICATION: '/auth/resend-verification',

  LOGIN: '/auth/login',
  LOGOUT: '/auth/logout',

  GOOGLE_CHALLENGE: '/auth/google/challenge',
  GOOGLE_LOGIN: '/auth/google/login',

  ME: '/auth/me',
  PROFILE: '/auth/profile',

  FORGOT_PASSWORD: '/auth/forgot-password',
  RESET_PASSWORD: '/auth/reset-password',
  CHANGE_PASSWORD: '/auth/change-password',
} as const);


// 03. RESOURCE ID VALIDATION

function resourceId(id: ResourceId): string {
  if (!isValidResourceId(id)) {
    throw new RangeError('Invalid resource identifier.');
  }

  return String(id);
}


// 04. COMMUNITY ENDPOINTS

export const COMMUNITY_ENDPOINTS = Object.freeze({

  HEALTH: '/community/health',

  REPORTS: '/community/reports',

  REPORTS_WITH_IMAGES:
    '/community/reports/with-images',

  REPORT_DETAIL: (id: ResourceId) =>
    `/community/reports/${resourceId(id)}`,

  IMAGE: (id: ResourceId) =>
    `/community/images/${resourceId(id)}`,

  VIDEOS: '/community/videos',

  MY_REPORTS: '/community/me/reports',

  MY_REPORT_DETAIL: (id: ResourceId) =>
    `/community/me/reports/${resourceId(id)}`,

  MY_IMAGE: (id: ResourceId) =>
    `/community/me/images/${resourceId(id)}`,

  ADMIN_REPORTS: '/community/admin/reports',

  ADMIN_REPORT_DETAIL: (id: ResourceId) =>
    `/community/admin/reports/${resourceId(id)}`,

  ADMIN_REPORT_VISIBILITY: (id: ResourceId) =>
    `/community/admin/reports/${resourceId(id)}/visibility`,

  ADMIN_IMAGE: (id: ResourceId) =>
    `/community/admin/images/${resourceId(id)}`,

  ADMIN_VIDEOS: '/community/admin/videos',

  ADMIN_VIDEO_DETAIL: (id: ResourceId) =>
    `/community/admin/videos/${resourceId(id)}`,

  ADMIN_VIDEO_STATUS: (id: ResourceId) =>
    `/community/admin/videos/${resourceId(id)}/status`,

});


// 05. ADMINISTRATION ENDPOINTS

export const ADMIN_ENDPOINTS = Object.freeze({

  DASHBOARD: '/admin/dashboard',

  USERS: '/admin/users',

  USER_DETAIL: (id: ResourceId) =>
    `/admin/users/${resourceId(id)}`,

  USER_ROLE: (id: ResourceId) =>
    `/admin/users/${resourceId(id)}/role`,

  USER_STATUS: (id: ResourceId) =>
    `/admin/users/${resourceId(id)}/status`,

  AUDIT_LOGS: '/admin/audit-logs',

});


// 06. ALLOWED API PATHS

const STATIC_ENDPOINTS = new Set<string>([
  ...Object.values(AUTH_ENDPOINTS),

  COMMUNITY_ENDPOINTS.HEALTH,
  COMMUNITY_ENDPOINTS.REPORTS,
  COMMUNITY_ENDPOINTS.REPORTS_WITH_IMAGES,
  COMMUNITY_ENDPOINTS.VIDEOS,
  COMMUNITY_ENDPOINTS.MY_REPORTS,
  COMMUNITY_ENDPOINTS.ADMIN_REPORTS,
  COMMUNITY_ENDPOINTS.ADMIN_VIDEOS,

  ADMIN_ENDPOINTS.DASHBOARD,
  ADMIN_ENDPOINTS.USERS,
  ADMIN_ENDPOINTS.AUDIT_LOGS,
]);

const DYNAMIC_ENDPOINTS = [
  /^\/community\/reports\/([1-9]\d*)$/,
  /^\/community\/images\/([1-9]\d*)$/,

  /^\/community\/me\/reports\/([1-9]\d*)$/,
  /^\/community\/me\/images\/([1-9]\d*)$/,

  /^\/community\/admin\/reports\/([1-9]\d*)$/,
  /^\/community\/admin\/reports\/([1-9]\d*)\/visibility$/,
  /^\/community\/admin\/images\/([1-9]\d*)$/,

  /^\/community\/admin\/videos\/([1-9]\d*)$/,
  /^\/community\/admin\/videos\/([1-9]\d*)\/status$/,

  /^\/admin\/users\/([1-9]\d*)$/,
  /^\/admin\/users\/([1-9]\d*)\/role$/,
  /^\/admin\/users\/([1-9]\d*)\/status$/,
];

export function isAllowedApiPath(
  path: unknown,
): path is string {

  if (
    typeof path !== 'string' ||
    path.length === 0 ||
    path.length > 256
  ) {
    return false;
  }

  // Reject whitespace, encoded paths, fragments,
  // queries, backslashes and control characters.

  if (!/^\/[a-z0-9/-]+$/.test(path)) {
    return false;
  }

  if (/[^a-z0-9/-]/.test(path)) {
    return false;
  }

  if (STATIC_ENDPOINTS.has(path)) {
    return true;
  }

  for (const pattern of DYNAMIC_ENDPOINTS) {
    const match = pattern.exec(path);

    if (
      match &&
      isValidResourceId(Number(match[1]))
    ) {
      return true;
    }
  }

  return false;
}


// 07. SAFE API URL BUILDER

export function buildApiUrl(path: string): string {

  if (!isAllowedApiPath(path)) {
    throw new RangeError('API path is not allowed.');
  }

  return `${API_CONFIG.BASE_URL}${path}`;
}


// 08. TIMEOUT VALIDATION

export function normalizeApiTimeout(
  timeoutMs: number = API_CONFIG.DEFAULT_TIMEOUT_MS,
): number {

  if (
    !Number.isSafeInteger(timeoutMs) ||
    timeoutMs < API_CONFIG.MIN_TIMEOUT_MS ||
    timeoutMs > API_CONFIG.MAX_TIMEOUT_MS
  ) {
    throw new RangeError('Invalid API timeout.');
  }

  return timeoutMs;
}


// 09. ENVIRONMENT CONFIGURATION GUARD

export function validateApiBaseUrl(
  value: unknown,
): '/api' {

  if (
    value !== undefined &&
    value !== '/api'
  ) {
    throw new Error(
      'Secure API base URL must be /api.'
    );
  }

  return API_CONFIG.BASE_URL;
}
