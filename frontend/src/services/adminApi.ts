/**
 * FloodCanTho UI 2.2 - Administration Service
 */

import { apiClient } from './apiClient';

import {
  ADMIN_ENDPOINTS as E,
} from '../config/api';

import {
  normalizePagination,
  type SecureApiClient,
  type ResourceId,
  type ApiRequestOptions,
} from '../types/api';

import {
  createHttpError,
  createTransportError,
} from '../utils/apiErrors';

import * as A from '../types/admin';


export function createAdminApi(
  client: SecureApiClient = apiClient,
) {

  async function checked<T>(
    path: string,
    guard: (value: unknown) => value is T,
    options: ApiRequestOptions = {},
  ): Promise<T> {

    const result =
      await client.request<unknown>(
        path,
        options,
      );

    if (!guard(result)) {
      throw createTransportError('invalid_response');
    }

    return result;
  }

  function normalizeReason(reason: string): string {

    try {
      return A.normalizeAdminReason(reason);

    } catch {
      throw createHttpError(400);
    }
  }

  function normalizeAdminPagination(
    query: { limit?: number; offset?: number },
  ) {

    // Admin contract has no explicit maximum offset.

    const { limit } = normalizePagination({
      limit: query.limit,
    });

    const offset = query.offset ?? 0;

    if (
      !Number.isSafeInteger(offset) ||
      offset < 0
    ) {
      throw createHttpError(400);
    }

    return { limit, offset };
  }

  return Object.freeze({

    getDashboard(signal?: AbortSignal) {

      return checked(
        E.DASHBOARD,
        A.isAdminDashboardResponse,
        { signal },
      );
    },

    listUsers(
      query: A.AdminUserQuery = {},
      signal?: AbortSignal,
    ) {

      return checked(
        E.USERS,
        A.isAdminUserListResponse,
        {
          query: {
            ...query,
            ...normalizeAdminPagination(query),
          },
          signal,
        },
      );
    },

    getUser(
      id: ResourceId,
      signal?: AbortSignal,
    ) {

      return checked(
        E.USER_DETAIL(id),
        A.isAdminUserResponse,
        { signal },
      );
    },

    async updateRole(
      id: ResourceId,
      data: A.AdminRoleUpdateRequest,
      signal?: AbortSignal,
    ) {

      if (!A.isAssignableRole(data.role)) {
        throw createHttpError(400);
      }

      return checked(
        E.USER_ROLE(id),
        A.isAdminActionResponse,
        {
          method: 'PATCH',
          json: {
            role: data.role,
            reason: normalizeReason(data.reason),
          },
          signal,
        },
      );
    },

    async updateAccountStatus(
      id: ResourceId,
      data: A.AdminAccountStatusRequest,
      signal?: AbortSignal,
    ) {

      if (typeof data.is_active !== 'boolean') {
        throw createHttpError(400);
      }

      return checked(
        E.USER_STATUS(id),
        A.isAdminActionResponse,
        {
          method: 'PATCH',
          json: {
            is_active: data.is_active,
            reason: normalizeReason(data.reason),
          },
          signal,
        },
      );
    },

    listAuditLogs(
      query: A.AdminAuditLogQuery = {},
      signal?: AbortSignal,
    ) {

      return checked(
        E.AUDIT_LOGS,
        A.isAdminAuditLogListResponse,
        {
          query: {
            ...query,
            ...normalizeAdminPagination(query),
          },
          signal,
        },
      );
    },

  });
}

export const adminApi = createAdminApi();

export default adminApi;
