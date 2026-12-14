/**
 * FloodCanTho UI 2.2
 * Centralized API Error Handling
 */

import type {
    ApiErrorInfo,
    ApiErrorKind,
    ApiFieldError,
  } from '../types/api';
  
  
  // 01. SAFE ERROR MESSAGES
  
  export const API_ERROR_MESSAGES: Readonly<
    Record<ApiErrorKind, string>
  > = Object.freeze({
    network:
      'Không thể kết nối đến máy chủ. Vui lòng kiểm tra kết nối mạng.',
  
    timeout:
      'Máy chủ phản hồi quá lâu. Vui lòng thử lại.',
  
    aborted:
      'Yêu cầu đã được hủy.',
  
    bad_request:
      'Yêu cầu không hợp lệ. Vui lòng kiểm tra lại thông tin.',
  
    unauthorized:
      'Không thể xác thực tài khoản. Vui lòng kiểm tra thông tin hoặc đăng nhập lại.',
  
    forbidden:
      'Bạn không có quyền thực hiện thao tác này.',
  
    not_found:
      'Không tìm thấy dữ liệu được yêu cầu.',
  
    conflict:
      'Dữ liệu đã thay đổi hoặc xảy ra xung đột. Vui lòng kiểm tra lại.',
  
    payload_too_large:
      'Dữ liệu gửi lên vượt quá kích thước cho phép.',
  
    unsupported_media_type:
      'Định dạng dữ liệu không được hỗ trợ.',
  
    validation:
      'Thông tin chưa hợp lệ. Vui lòng kiểm tra lại.',
  
    rate_limited:
      'Bạn đã gửi quá nhiều yêu cầu. Vui lòng thử lại sau.',
  
    server:
      'Hệ thống đang gặp sự cố. Vui lòng thử lại sau.',
  
    invalid_response:
      'Dữ liệu phản hồi từ máy chủ không hợp lệ.',
  
    unknown:
      'Đã xảy ra lỗi. Vui lòng thử lại.',
  });
  
  
  // 02. ERROR CLASS
  
  export class ApiError extends Error {
  
    readonly kind: ApiErrorKind;
  
    readonly status: number | null;
  
    readonly fieldErrors?: ApiFieldError[];
  
    readonly retryAfterSeconds?: number;
  
    constructor(info: ApiErrorInfo) {
  
      super(info.message);
  
      this.name = 'ApiError';
  
      this.kind = info.kind;
  
      this.status = info.status;
  
      this.fieldErrors = info.fieldErrors;
  
      this.retryAfterSeconds =
        info.retryAfterSeconds;
    }
  }
  
  export function isApiError(
    value: unknown,
  ): value is ApiError {
  
    return value instanceof ApiError;
  }
  
  
  // 03. HTTP STATUS CLASSIFICATION
  
  export function classifyHttpStatus(
    status: number,
  ): ApiErrorKind {
  
    switch (status) {
  
      case 400:
        return 'bad_request';
  
      case 401:
        return 'unauthorized';
  
      case 403:
        return 'forbidden';
  
      case 404:
        return 'not_found';
  
      case 409:
        return 'conflict';
  
      case 413:
        return 'payload_too_large';
  
      case 415:
        return 'unsupported_media_type';
  
      case 422:
        return 'validation';
  
      case 429:
        return 'rate_limited';
  
      default:
  
        if (
          Number.isInteger(status) &&
          status >= 500 &&
          status <= 599
        ) {
          return 'server';
        }
  
        return 'unknown';
    }
  }
  
  
  // 04. RETRY-AFTER HEADER
  
  export function parseRetryAfter(
    value: string | null | undefined,
    nowMs: number = Date.now(),
  ): number | undefined {
  
    if (
      typeof value !== 'string' ||
      value.trim() === '' ||
      !Number.isFinite(nowMs)
    ) {
      return undefined;
    }
  
    const normalized = value.trim();
  
    if (/^\d+$/.test(normalized)) {
  
      const seconds = Number(normalized);
  
      return Number.isSafeInteger(seconds)
        ? seconds
        : undefined;
    }
  
    // Accept HTTP-date, not arbitrary numeric strings.
  
    const httpDatePattern =
      /^(Mon|Tue|Wed|Thu|Fri|Sat|Sun), \d{2} (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{4} \d{2}:\d{2}:\d{2} GMT$/;
  
    if (!httpDatePattern.test(normalized)) {
      return undefined;
    }
  
    const timestamp = Date.parse(normalized);
  
    if (!Number.isFinite(timestamp)) {
      return undefined;
    }
  
    const seconds = Math.max(
      0,
      Math.ceil((timestamp - nowMs) / 1000)
    );
  
    return Number.isSafeInteger(seconds)
      ? seconds
      : undefined;
  }
  
  
  // 05. SAFE VALIDATION FIELD NAMES
  
  const ALLOWED_FIELD_NAMES = new Set([
    'email',
    'full_name',
    'password',
    'current_password',
    'new_password',
    'confirm_password',
    'accept_terms',
    'remember_me',
  
    'latitude',
    'longitude',
    'location_name',
    'severity',
    'estimated_depth_cm',
    'description',
    'observed_at',
  
    'expected_revision',
    'decision',
    'note',
    'reason',
    'is_hidden',
  
    'title',
    'source_name',
    'source_url',
    'embed_url',
    'recorded_at',
    'published_at',
  
    'role',
    'is_active',
  
    'images',
    'report_json',
  
    'limit',
    'offset',
    'search',
    'status',
    'visibility',
    'verification',
  
    'user_id',
    'report_id',
    'image_id',
    'video_id',
    'actor_id',
    'target_id',
    'target_type',
    'action',
  ]);
  
  const VALIDATION_MESSAGES:
    Readonly<Record<string, string>> =
    Object.freeze({
  
      missing:
        'Vui lòng nhập thông tin bắt buộc.',
  
      string_too_short:
        'Thông tin nhập quá ngắn.',
  
      string_too_long:
        'Thông tin nhập vượt quá độ dài cho phép.',
  
      string_type:
        'Thông tin phải có dạng văn bản.',
  
      int_type:
        'Thông tin phải là số nguyên.',
  
      int_parsing:
        'Giá trị số nguyên không hợp lệ.',
  
      float_type:
        'Thông tin phải có dạng số.',
  
      float_parsing:
        'Giá trị số không hợp lệ.',
  
      bool_type:
        'Giá trị lựa chọn không hợp lệ.',
  
      bool_parsing:
        'Giá trị lựa chọn không hợp lệ.',
  
      greater_than:
        'Giá trị nhỏ hơn giới hạn cho phép.',
  
      greater_than_equal:
        'Giá trị nhỏ hơn giới hạn cho phép.',
  
      less_than:
        'Giá trị vượt quá giới hạn cho phép.',
  
      less_than_equal:
        'Giá trị vượt quá giới hạn cho phép.',
  
      literal_error:
        'Giá trị không thuộc danh sách cho phép.',
  
      enum:
        'Giá trị lựa chọn không hợp lệ.',
  
      datetime_parsing:
        'Ngày giờ không hợp lệ.',
  
      datetime_from_date_parsing:
        'Ngày giờ không hợp lệ.',
  
      timezone_aware:
        'Thông tin ngày giờ phải có múi giờ.',
  
      url_parsing:
        'Đường dẫn không hợp lệ.',
  
      url_scheme:
        'Giao thức đường dẫn không được hỗ trợ.',
  
      value_error:
        'Giá trị nhập không hợp lệ.',
    });
  
  
  // 06. SAFE VALIDATION ERROR EXTRACTION
  
  function isRecord(
    value: unknown,
  ): value is Record<string, unknown> {
  
    return (
      typeof value === 'object' &&
      value !== null &&
      !Array.isArray(value)
    );
  }
  
  export function extractFieldErrors(
    payload: unknown,
  ): ApiFieldError[] {
  
    if (
      !isRecord(payload) ||
      !Array.isArray(payload.detail)
    ) {
      return [];
    }
  
    const result: ApiFieldError[] = [];
  
    const usedFields = new Set<string>();
  
    // Limit processing of unexpected large responses.
  
    for (const item of payload.detail.slice(0, 50)) {
  
      if (
        !isRecord(item) ||
        !Array.isArray(item.loc)
      ) {
        continue;
      }
  
      // Use known field names only.
  
      const field = [...item.loc]
        .reverse()
        .find(value =>
          typeof value === 'string' &&
          ALLOWED_FIELD_NAMES.has(value)
        );
  
      if (
        typeof field !== 'string' ||
        usedFields.has(field)
      ) {
        continue;
      }
  
      const code =
        typeof item.type === 'string' &&
        Object.prototype.hasOwnProperty.call(
          VALIDATION_MESSAGES,
          item.type
        )
          ? item.type
          : 'value_error';
  
      result.push({
        field,
        code,
        message: VALIDATION_MESSAGES[code],
      });
  
      usedFields.add(field);
    }
  
    return result;
  }
  
  
  // 07. HTTP ERROR FACTORY
  
  export function createHttpError(
    status: number,
    payload?: unknown,
    retryAfter?: string | null,
  ): ApiError {
  
    const kind = classifyHttpStatus(status);
  
    const fieldErrors =
      kind === 'validation'
        ? extractFieldErrors(payload)
        : [];
  
    const retryAfterSeconds =
      kind === 'rate_limited' ||
      status === 503
        ? parseRetryAfter(retryAfter)
        : undefined;
  
    return new ApiError({
      kind,
  
      status,
  
      message: API_ERROR_MESSAGES[kind],
  
      ...(fieldErrors.length > 0
        ? { fieldErrors }
        : {}),
  
      ...(retryAfterSeconds !== undefined
        ? { retryAfterSeconds }
        : {}),
    });
  }
  
  
  // 08. TRANSPORT ERROR FACTORY
  
  export type TransportErrorKind =
    | 'network'
    | 'timeout'
    | 'aborted'
    | 'invalid_response'
    | 'unknown';
  
  export function createTransportError(
    kind: TransportErrorKind,
    status: number | null = null,
  ): ApiError {
  
    return new ApiError({
      kind,
  
      status,
  
      message: API_ERROR_MESSAGES[kind],
    });
  }
  
  
  // 09. NORMALIZE UNKNOWN ERRORS
  
  export function normalizeApiError(
    error: unknown,
  ): ApiError {
  
    if (isApiError(error)) {
      return error;
    }
  
    if (
      error instanceof Error &&
      error.name === 'AbortError'
    ) {
      return createTransportError('aborted');
    }
  
    if (
      error instanceof Error &&
      error.name === 'TimeoutError'
    ) {
      return createTransportError('timeout');
    }
  
    // Fetch may reject with TypeError.
    // Only the API client should classify it as network
    // when it originates from a fetch operation.
  
    return createTransportError('unknown');
  }
  
  
  // 10. UI ERROR HELPERS
  
  export function getApiErrorMessage(
    error: unknown,
  ): string {
  
    return normalizeApiError(error).message;
  }
  
  export function getApiFieldErrors(
    error: unknown,
  ): Record<string, string> {
  
    const normalized = normalizeApiError(error);
  
    const result: Record<string, string> =
      Object.create(null);
  
    for (const fieldError of
      normalized.fieldErrors ?? []
    ) {
  
      if (ALLOWED_FIELD_NAMES.has(fieldError.field)) {
  
        result[fieldError.field] =
          fieldError.message;
      }
    }
  
    return result;
  }
  
  export function isUnauthorizedError(
    error: unknown,
  ): boolean {
  
    return (
      isApiError(error) &&
      error.kind === 'unauthorized' &&
      error.status === 401
    );
  }
  
  export function isForbiddenError(
    error: unknown,
  ): boolean {
  
    return (
      isApiError(error) &&
      error.kind === 'forbidden' &&
      error.status === 403
    );
  }
  
  export function isConflictError(
    error: unknown,
  ): boolean {
  
    return (
      isApiError(error) &&
      error.kind === 'conflict' &&
      error.status === 409
    );
  }
  
  export function isRateLimitError(
    error: unknown,
  ): boolean {
  
    return (
      isApiError(error) &&
      error.kind === 'rate_limited' &&
      error.status === 429
    );
  }
  
  export function isAbortedError(
    error: unknown,
  ): boolean {
  
    return (
      isApiError(error) &&
      error.kind === 'aborted'
    );
  }
  