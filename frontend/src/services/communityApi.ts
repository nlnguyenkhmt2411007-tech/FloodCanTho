/**
 * FloodCanTho UI 2.2 - Community Service
 */

import { apiClient } from './apiClient';

import {
  API_CONFIG,
  COMMUNITY_ENDPOINTS as E,
} from '../config/api';

import {
  normalizePagination,
  type SecureApiClient,
  type ApiRequestOptions,
  type QueryParameters,
  type ResourceId,
} from '../types/api';

import {
  createHttpError,
  createTransportError,
} from '../utils/apiErrors';

import * as C from '../types/community';


export function createCommunityApi(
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

  function get<T>(
    path: string,
    guard: (value: unknown) => value is T,
    query?: QueryParameters,
    signal?: AbortSignal,
  ): Promise<T> {

    return checked(path, guard, {
      method: 'GET',
      query,
      signal,
    });
  }

  function mutate<T>(
    method: 'POST' | 'PATCH',
    path: string,
    guard: (value: unknown) => value is T,
    data: unknown,
    signal?: AbortSignal,
  ): Promise<T> {

    return checked(path, guard, {
      method,
      json: data,
      signal,
    });
  }

  return Object.freeze({

    // PUBLIC COMMUNITY

    health(signal?: AbortSignal) {

      return get(
        E.HEALTH,
        C.isCommunityHealthResponse,
        undefined,
        signal,
      );
    },

    listReports(
      query: C.PublicReportQuery = {},
      signal?: AbortSignal,
    ) {

      return get(
        E.REPORTS,
        C.isFloodReportListResponse,
        {
          ...normalizePagination(query),
        },
        signal,
      );
    },

    getReport(
      id: ResourceId,
      signal?: AbortSignal,
    ) {

      return get(
        E.REPORT_DETAIL(id),
        C.isFloodReportResponse,
        undefined,
        signal,
      );
    },

    getImage(
      id: ResourceId,
      signal?: AbortSignal,
    ) {

      return client.getBlob(
        E.IMAGE(id),
        { signal },
      );
    },

    listVideos(signal?: AbortSignal) {

      return get(
        E.VIDEOS,
        C.isFloodVideoListResponse,
        undefined,
        signal,
      );
    },


    // REPORT CREATION

    createReport(
      data: C.FloodReportCreate,
      signal?: AbortSignal,
    ) {

      return mutate(
        'POST',
        E.REPORTS,
        C.isFloodReportCreateResponse,
        data,
        signal,
      );
    },

    async createReportWithImages(
      data: C.FloodReportWithImagesRequest,
      signal?: AbortSignal,
    ): Promise<C.FloodReportCreateResponse> {

      const { report, images } = data;

      if (
        !Array.isArray(images) ||
        images.length < C.COMMUNITY_LIMITS.MIN_IMAGES ||
        images.length > C.COMMUNITY_LIMITS.MAX_IMAGES
      ) {
        throw createHttpError(400);
      }

      const form = new FormData();

      form.append(
        'report_json',
        JSON.stringify(report),
      );

      for (const file of images) {

        if (
          !(file instanceof File) ||
          file.size <= 0
        ) {
          throw createHttpError(400);
        }

        if (
          file.size >
          C.COMMUNITY_LIMITS.MAX_IMAGE_SIZE_BYTES
        ) {
          throw createHttpError(413);
        }

        form.append('images', file);
      }

      return checked(
        E.REPORTS_WITH_IMAGES,
        C.isFloodReportCreateResponse,
        {
          method: 'POST',
          formData: form,
          timeoutMs: API_CONFIG.UPLOAD_TIMEOUT_MS,
          signal,
        },
      );
    },


    // MEMBER REPORT MANAGEMENT

    listMyReports(
      query: C.CommunityOwnerReportQuery = {},
      signal?: AbortSignal,
    ) {

      return get(
        E.MY_REPORTS,
        C.isCommunityReportOwnerListResponse,
        {
          ...query,
          ...normalizePagination(query),
        },
        signal,
      );
    },

    getMyReport(
      id: ResourceId,
      signal?: AbortSignal,
    ) {

      return get(
        E.MY_REPORT_DETAIL(id),
        C.isCommunityReportOwnerResponse,
        undefined,
        signal,
      );
    },

    updateMyReport(
      id: ResourceId,
      data: C.CommunityReportUpdateRequest,
      signal?: AbortSignal,
    ) {

      return mutate(
        'PATCH',
        E.MY_REPORT_DETAIL(id),
        C.isCommunityReportUpdateResponse,
        data,
        signal,
      );
    },

    getMyImage(
      id: ResourceId,
      signal?: AbortSignal,
    ) {

      return client.getBlob(
        E.MY_IMAGE(id),
        { signal },
      );
    },


    // MODERATION

    listAdminReports(
      query: C.CommunityAdminReportQuery = {},
      signal?: AbortSignal,
    ) {

      return get(
        E.ADMIN_REPORTS,
        C.isCommunityReportAdminListResponse,
        {
          ...query,
          ...normalizePagination(query),
        },
        signal,
      );
    },

    getAdminReport(
      id: ResourceId,
      signal?: AbortSignal,
    ) {

      return get(
        E.ADMIN_REPORT_DETAIL(id),
        C.isCommunityReportAdminResponse,
        undefined,
        signal,
      );
    },

    moderateReport(
      id: ResourceId,
      data: C.CommunityReportModerationRequest,
      signal?: AbortSignal,
    ) {

      return mutate(
        'PATCH',
        E.ADMIN_REPORT_DETAIL(id),
        C.isCommunityModerationResponse,
        data,
        signal,
      );
    },

    setReportVisibility(
      id: ResourceId,
      data: C.CommunityReportVisibilityRequest,
      signal?: AbortSignal,
    ) {

      return mutate(
        'PATCH',
        E.ADMIN_REPORT_VISIBILITY(id),
        C.isCommunityModerationResponse,
        data,
        signal,
      );
    },

    getAdminImage(
      id: ResourceId,
      signal?: AbortSignal,
    ) {

      return client.getBlob(
        E.ADMIN_IMAGE(id),
        { signal },
      );
    },


    // HISTORICAL VIDEO MANAGEMENT

    listAdminVideos(
      query: C.CommunityAdminVideoQuery = {},
      signal?: AbortSignal,
    ) {

      return get(
        E.ADMIN_VIDEOS,
        C.isCommunityVideoAdminListResponse,
        {
          ...query,
          ...normalizePagination(query),
        },
        signal,
      );
    },

    getAdminVideo(
      id: ResourceId,
      signal?: AbortSignal,
    ) {

      return get(
        E.ADMIN_VIDEO_DETAIL(id),
        C.isCommunityVideoAdminResponse,
        undefined,
        signal,
      );
    },

    createVideo(
      data: C.CommunityVideoCreateRequest,
      signal?: AbortSignal,
    ) {

      return mutate(
        'POST',
        E.ADMIN_VIDEOS,
        C.isCommunityVideoActionResponse,
        data,
        signal,
      );
    },

    updateVideo(
      id: ResourceId,
      data: C.CommunityVideoUpdateRequest,
      signal?: AbortSignal,
    ) {

      return mutate(
        'PATCH',
        E.ADMIN_VIDEO_DETAIL(id),
        C.isCommunityVideoActionResponse,
        data,
        signal,
      );
    },

    setVideoStatus(
      id: ResourceId,
      data: C.CommunityVideoStatusRequest,
      signal?: AbortSignal,
    ) {

      return mutate(
        'PATCH',
        E.ADMIN_VIDEO_STATUS(id),
        C.isCommunityVideoActionResponse,
        data,
        signal,
      );
    },

  });
}


// Safe URL helpers for the community UI.

export function getSafeExternalUrl(
  value: unknown,
): string | null {

  if (
    typeof value !== 'string' ||
    value.length === 0 ||
    value.length > C.COMMUNITY_LIMITS.URL_MAX_LENGTH ||
    /[\s\u0000-\u001f\u007f]/.test(value)
  ) {
    return null;
  }

  try {

    const url = new URL(value);

    if (
      url.protocol !== 'https:' ||
      url.username ||
      url.password
    ) {
      return null;
    }

    return url.href;

  } catch {

    return null;
  }
}

export function getSafeVideoEmbedUrl(
  value: unknown,
): string | null {

  if (
    typeof value !== 'string' ||
    !/^https:\/\/www\.youtube(?:-nocookie)?\.com\/embed\/[A-Za-z0-9_-]{11}$/.test(value) ||
    /[\s\u0000-\u001f\u007f]/.test(value)
  ) {
    return null;
  }

  return value;
}

export const communityApi =
  createCommunityApi();

export default communityApi;
