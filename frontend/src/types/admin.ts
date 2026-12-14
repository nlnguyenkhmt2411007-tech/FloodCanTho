/**
 * FloodCanTho UI 2.2
 * Administration API Types
 * Backend API v2.0.0
 */

import {
    isValidResourceId,
    type ResourceId,
    type ISODateTime,
    type PaginationQuery,
    type PaginatedResponse,
    type MessageResponse,
  } from './api';
  
  import {
    isUserRole,
    isUserResponse,
    type UserRole,
    type UserResponse,
  } from './auth';
  
  
  // ==================================================
  // 01. ADMIN CONSTANTS
  // ==================================================
  
  export const ADMIN_LIMITS = {
    SEARCH_MAX_LENGTH: 150,
    REASON_MIN_LENGTH: 5,
    REASON_MAX_LENGTH: 500,
    ACTION_MAX_LENGTH: 100,
  } as const;
  
  export const ASSIGNABLE_ROLES = [
    'member',
    'moderator',
  ] as const;
  
  export type AssignableRole =
    typeof ASSIGNABLE_ROLES[number];
  
  export type AccountStatus =
    | 'active'
    | 'inactive';
  
  export type VerificationStatus =
    | 'verified'
    | 'unverified';
  
  export type AuditTargetType =
    | 'user'
    | 'report'
    | 'video';
  
  export type AdminAction =
    | 'role_updated'
    | 'account_locked'
    | 'account_unlocked'
    | 'no_change';
  
  
  // ==================================================
  // 02. DISPLAY LABELS
  // ==================================================
  
  export const ACCOUNT_STATUS_LABELS: Readonly<
    Record<AccountStatus, string>
  > = Object.freeze({
    active: 'Đang hoạt động',
    inactive: 'Đã khóa',
  });
  
  export const VERIFICATION_STATUS_LABELS: Readonly<
    Record<VerificationStatus, string>
  > = Object.freeze({
    verified: 'Đã xác minh',
    unverified: 'Chưa xác minh',
  });
  
  export const AUDIT_TARGET_LABELS: Readonly<
    Record<AuditTargetType, string>
  > = Object.freeze({
    user: 'Tài khoản',
    report: 'Báo cáo ngập lụt',
    video: 'Video tư liệu',
  });
  
  export const ADMIN_ACTION_LABELS: Readonly<
    Record<AdminAction, string>
  > = Object.freeze({
    role_updated: 'Thay đổi quyền',
    account_locked: 'Khóa tài khoản',
    account_unlocked: 'Mở khóa tài khoản',
    no_change: 'Không có thay đổi',
  });
  
  
  // ==================================================
  // 03. ADMIN USER RESPONSE
  // ==================================================
  
  export interface AdminUserResponse
    extends UserResponse {
  
    has_local_password: boolean;
  
    google_connected: boolean;
  }
  
  export type AdminUserListResponse =
    PaginatedResponse<AdminUserResponse>;
  
  export interface AdminUserQuery
    extends PaginationQuery {
  
    search?: string | null;
  
    role?: UserRole | null;
  
    status?: AccountStatus | null;
  
    verification?: VerificationStatus | null;
  }
  
  
  // ==================================================
  // 04. ACCOUNT MANAGEMENT REQUESTS
  // ==================================================
  
  export interface AdminRoleUpdateRequest {
    role: AssignableRole;
  
    reason: string;
  }
  
  export interface AdminAccountStatusRequest {
    is_active: boolean;
  
    reason: string;
  }
  
  export interface AdminActionResponse
    extends MessageResponse {
  
    action: AdminAction;
  
    user: AdminUserResponse;
  
    sessions_revoked?: number;
  }
  
  
  // ==================================================
  // 05. ADMIN DASHBOARD
  // ==================================================
  
  export interface AdminDashboardResponse {
    total_users: number;
  
    members: number;
  
    moderators: number;
  
    super_admins: number;
  
    active_users: number;
  
    inactive_users: number;
  
    verified_users: number;
  
    unverified_users: number;
  
    google_users: number;
  
    local_password_users: number;
  
    active_sessions: number;
  }
  
  export const DASHBOARD_COUNTER_KEYS = [
    'total_users',
    'members',
    'moderators',
    'super_admins',
    'active_users',
    'inactive_users',
    'verified_users',
    'unverified_users',
    'google_users',
    'local_password_users',
    'active_sessions',
  ] as const satisfies readonly (
    keyof AdminDashboardResponse
  )[];
  
  
  // ==================================================
  // 06. AUDIT LOG RESPONSES
  // ==================================================
  
  export interface AdminAuditLogResponse {
    id: ResourceId;
  
    actor_id?: ResourceId | null;
  
    actor_name?: string | null;
  
    action: string;
  
    target_type?: string | null;
  
    target_id?: ResourceId | null;
  
    reason?: string | null;
  
    previous_role?: UserRole | null;
  
    new_role?: UserRole | null;
  
    previous_active?: boolean | null;
  
    new_active?: boolean | null;
  
    created_at: ISODateTime;
  }
  
  export type AdminAuditLogListResponse =
    PaginatedResponse<AdminAuditLogResponse>;
  
  export interface AdminAuditLogQuery
    extends PaginationQuery {
  
    actor_id?: ResourceId | null;
  
    target_id?: ResourceId | null;
  
    target_type?: AuditTargetType | null;
  
    action?: string | null;
  }
  
  
  // ==================================================
  // 07. ENUM GUARDS
  // ==================================================
  
  export function isAssignableRole(
    value: unknown,
  ): value is AssignableRole {
  
    return (
      value === 'member' ||
      value === 'moderator'
    );
  }
  
  export function isAccountStatus(
    value: unknown,
  ): value is AccountStatus {
  
    return (
      value === 'active' ||
      value === 'inactive'
    );
  }
  
  export function isVerificationStatus(
    value: unknown,
  ): value is VerificationStatus {
  
    return (
      value === 'verified' ||
      value === 'unverified'
    );
  }
  
  export function isAuditTargetType(
    value: unknown,
  ): value is AuditTargetType {
  
    return (
      value === 'user' ||
      value === 'report' ||
      value === 'video'
    );
  }
  
  export function isAdminAction(
    value: unknown,
  ): value is AdminAction {
  
    return (
      value === 'role_updated' ||
      value === 'account_locked' ||
      value === 'account_unlocked' ||
      value === 'no_change'
    );
  }
  
  
  // ==================================================
  // 08. INTERNAL VALIDATION HELPERS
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
  
  function isNonNegativeInteger(
    value: unknown,
  ): value is number {
  
    return (
      typeof value === 'number' &&
      Number.isSafeInteger(value) &&
      value >= 0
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
  
  function isOptionalNullableId(
    value: unknown,
  ): boolean {
  
    return (
      value === undefined ||
      value === null ||
      isValidResourceId(value)
    );
  }
  
  function isOptionalNullableRole(
    value: unknown,
  ): boolean {
  
    return (
      value === undefined ||
      value === null ||
      isUserRole(value)
    );
  }
  
  function isOptionalNullableBoolean(
    value: unknown,
  ): boolean {
  
    return (
      value === undefined ||
      value === null ||
      typeof value === 'boolean'
    );
  }
  
  
  // ==================================================
  // 09. ADMIN USER RESPONSE GUARDS
  // ==================================================
  
  export function isAdminUserResponse(
    value: unknown,
  ): value is AdminUserResponse {
  
    if (!isUserResponse(value)) {
      return false;
    }
  
    const user =
      value as unknown as Record<string, unknown>;
  
    const nameLength =
      Array.from(value.full_name).length;
  
    return (
      nameLength >= 2 &&
      nameLength <= 150 &&
  
      typeof user.has_local_password === 'boolean' &&
  
      typeof user.google_connected === 'boolean'
    );
  }
  
  function hasPaginationMetadata(
    value: Record<string, unknown>,
  ): boolean {
  
    return (
      isNonNegativeInteger(value.total) &&
  
      typeof value.limit === 'number' &&
      Number.isSafeInteger(value.limit) &&
      value.limit >= 1 &&
      value.limit <= 100 &&
  
      isNonNegativeInteger(value.offset)
    );
  }
  
  export function isAdminUserListResponse(
    value: unknown,
  ): value is AdminUserListResponse {
  
    return (
      isRecord(value) &&
      hasPaginationMetadata(value) &&
      Array.isArray(value.items) &&
      value.items.every(isAdminUserResponse)
    );
  }
  
  
  // ==================================================
  // 10. ADMIN ACTION RESPONSE GUARD
  // ==================================================
  
  export function isAdminActionResponse(
    value: unknown,
  ): value is AdminActionResponse {
  
    return (
      isRecord(value) &&
  
      typeof value.message === 'string' &&
  
      isAdminAction(value.action) &&
  
      isAdminUserResponse(value.user) &&
  
      (
        value.sessions_revoked === undefined ||
        isNonNegativeInteger(value.sessions_revoked)
      )
    );
  }
  
  
  // ==================================================
  // 11. DASHBOARD RESPONSE GUARD
  // ==================================================
  
  export function isAdminDashboardResponse(
    value: unknown,
  ): value is AdminDashboardResponse {
  
    if (!isRecord(value)) {
      return false;
    }
  
    return DASHBOARD_COUNTER_KEYS.every(
      key => isNonNegativeInteger(value[key])
    );
  }
  
  
  // ==================================================
  // 12. AUDIT LOG RESPONSE GUARDS
  // ==================================================
  
  export function isAdminAuditLogResponse(
    value: unknown,
  ): value is AdminAuditLogResponse {
  
    if (!isRecord(value)) {
      return false;
    }
  
    return (
      isValidResourceId(value.id) &&
  
      typeof value.action === 'string' &&
      value.action.trim().length > 0 &&
      Array.from(value.action).length <=
        ADMIN_LIMITS.ACTION_MAX_LENGTH &&
  
      isOptionalNullableId(value.actor_id) &&
  
      isOptionalNullableString(value.actor_name) &&
  
      isOptionalNullableString(value.target_type) &&
  
      isOptionalNullableId(value.target_id) &&
  
      isOptionalNullableString(value.reason) &&
  
      (
        typeof value.reason !== 'string' ||
        Array.from(value.reason).length <=
          ADMIN_LIMITS.REASON_MAX_LENGTH
      ) &&
  
      isOptionalNullableRole(value.previous_role) &&
  
      isOptionalNullableRole(value.new_role) &&
  
      isOptionalNullableBoolean(value.previous_active) &&
  
      isOptionalNullableBoolean(value.new_active) &&
  
      isDateTime(value.created_at)
    );
  }
  
  export function isAdminAuditLogListResponse(
    value: unknown,
  ): value is AdminAuditLogListResponse {
  
    return (
      isRecord(value) &&
      hasPaginationMetadata(value) &&
      Array.isArray(value.items) &&
      value.items.every(isAdminAuditLogResponse)
    );
  }
  
  
  // ==================================================
  // 13. ADMIN REASON VALIDATION
  // ==================================================
  
  export function normalizeAdminReason(
    reason: string,
  ): string {
  
    if (typeof reason !== 'string') {
      throw new TypeError(
        'Admin reason must be a string.'
      );
    }
  
    if (/[\u0000-\u001f\u007f-\u009f]/.test(reason)) {
      throw new RangeError(
        'Admin reason contains invalid characters.'
      );
    }
  
    const normalized = reason
      .trim()
      .replace(/\s+/g, ' ');
  
    const length =
      Array.from(normalized).length;
  
    if (
      length < ADMIN_LIMITS.REASON_MIN_LENGTH ||
      length > ADMIN_LIMITS.REASON_MAX_LENGTH
    ) {
      throw new RangeError(
        'Admin reason must contain 5 to 500 characters.'
      );
    }
  
    return normalized;
  }
  
  export function isValidAdminReason(
    value: unknown,
  ): value is string {
  
    if (typeof value !== 'string') {
      return false;
    }
  
    try {
      normalizeAdminReason(value);
  
      return true;
  
    } catch {
      return false;
    }
  }
  
  
  // ==================================================
  // 14. UI ACCOUNT MANAGEMENT GUARDS
  // ==================================================
  
  /**
   * UI-only guard.
   * The Backend must independently verify permission,
   * account state and protection of privileged users.
   */
  
  export function canManageAccount(
    actor: unknown,
    target: unknown,
  ): boolean {
  
    if (
      !isUserResponse(actor) ||
      !isAdminUserResponse(target)
    ) {
      return false;
    }
  
    return (
      actor.role === 'super_admin' &&
      actor.is_active === true &&
      actor.email_verified === true &&
      actor.id !== target.id &&
      target.role !== 'super_admin'
    );
  }
  
  export function canChangeAccountRole(
    actor: unknown,
    target: unknown,
    nextRole: unknown,
  ): boolean {
  
    return (
      canManageAccount(actor, target) &&
      isAssignableRole(nextRole)
    );
  }
  
  
  // ==================================================
  // 15. SAFE DISPLAY HELPERS
  // ==================================================
  
  export function getAccountStatus(
    user: AdminUserResponse,
  ): AccountStatus {
  
    return user.is_active
      ? 'active'
      : 'inactive';
  }
  
  export function getVerificationStatus(
    user: AdminUserResponse,
  ): VerificationStatus {
  
    return user.email_verified
      ? 'verified'
      : 'unverified';
  }
  
  export function getAuditTargetLabel(
    value: unknown,
  ): string {
  
    return isAuditTargetType(value)
      ? AUDIT_TARGET_LABELS[value]
      : 'Đối tượng khác';
  }
  
  export function getAdminActionLabel(
    value: unknown,
  ): string {
  
    return isAdminAction(value)
      ? ADMIN_ACTION_LABELS[value]
      : 'Hoạt động khác';
  }
  