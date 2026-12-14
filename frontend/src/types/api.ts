/**
 * FloodCanTho UI 2.2
 * Common API Types
 *
 * Backend API: v2.0.0
 * OpenAPI: 3.1.0
 *
 * Shared types for Authentication,
 * Community and Administration.
 */


// ==================================================
// 01. COMMON DATA TYPES
// ==================================================

export type ResourceId = number;

export type ISODateTime = string;

export type Nullable<T> = T | null;

export type HttpMethod =
  | 'GET'
  | 'POST'
  | 'PATCH'
  | 'PUT'
  | 'DELETE';

export type QueryValue =
  | string
  | number
  | boolean
  | null
  | undefined;

export type QueryParameters =
  Record<string, QueryValue>;


// ==================================================
// 02. PAGINATION
// ==================================================

export const PAGINATION_LIMITS = {
  DEFAULT_LIMIT: 50,
  MIN_LIMIT: 1,
  MAX_LIMIT: 100,
  DEFAULT_OFFSET: 0,
  MAX_OFFSET: 1_000_000,
} as const;

export interface PaginationQuery {

  limit?: number;

  offset?: number;

}

export interface PaginationMetadata {

  total: number;

  limit: number;

  offset: number;

}

/**
 * Admin list endpoints use "items".
 * Community endpoints may use "reports" or "videos".
 */

export interface PaginatedResponse<T>
  extends PaginationMetadata {

  items: T[];

}


// ==================================================
// 03. COMMON SUCCESS RESPONSE
// ==================================================

export interface MessageResponse {

  message: string;

}


// ==================================================
// 04. BACKEND VALIDATION ERROR
// ==================================================

export interface ValidationError {

  loc: Array<string | number>;

  msg: string;

  type: string;

  input?: unknown;

  ctx?: Record<string, unknown>;

}

export interface HTTPValidationError {

  detail?: ValidationError[];

}

/**
 * FastAPI may return string details or
 * structured validation error arrays.
 *
 * Error data must not be logged directly,
 * because it may contain submitted values.
 */

export interface BackendErrorResponse {

  detail?: string | ValidationError[];

}


// ==================================================
// 05. HTTP STATUS CODES
// ==================================================

export const HTTP_STATUS = {

  OK: 200,

  CREATED: 201,

  NO_CONTENT: 204,

  BAD_REQUEST: 400,

  UNAUTHORIZED: 401,

  FORBIDDEN: 403,

  NOT_FOUND: 404,

  CONFLICT: 409,

  PAYLOAD_TOO_LARGE: 413,

  UNSUPPORTED_MEDIA_TYPE: 415,

  UNPROCESSABLE_ENTITY: 422,

  TOO_MANY_REQUESTS: 429,

  INTERNAL_SERVER_ERROR: 500,

  BAD_GATEWAY: 502,

  SERVICE_UNAVAILABLE: 503,

  GATEWAY_TIMEOUT: 504,

} as const;

export type HttpStatusCode =
  typeof HTTP_STATUS[keyof typeof HTTP_STATUS];


// ==================================================
// 06. FRONTEND ERROR CLASSIFICATION
// ==================================================

export type ApiErrorKind =
  | 'network'
  | 'timeout'
  | 'aborted'
  | 'bad_request'
  | 'unauthorized'
  | 'forbidden'
  | 'not_found'
  | 'conflict'
  | 'payload_too_large'
  | 'unsupported_media_type'
  | 'validation'
  | 'rate_limited'
  | 'server'
  | 'invalid_response'
  | 'unknown';

export interface ApiFieldError {

  field: string;

  message: string;

  code?: string;

}

/**
 * Sanitized error information used by
 * the UI and API client.
 *
 * Never store raw request bodies,
 * passwords or authentication tokens here.
 */

export interface ApiErrorInfo {

  kind: ApiErrorKind;

  status: number | null;

  message: string;

  fieldErrors?: ApiFieldError[];

  retryAfterSeconds?: number;

}


// ==================================================
// 07. API REQUEST OPTIONS
// ==================================================

interface BaseApiRequestOptions {

  query?: QueryParameters;

  signal?: AbortSignal;

  timeoutMs?: number;

}

type ReadApiRequestOptions =
  BaseApiRequestOptions & {

    method?: 'GET';

    json?: never;

    formData?: never;

  };

type MutationApiRequestOptions =
  BaseApiRequestOptions & {

    method: Exclude<HttpMethod, 'GET'>;

  } & (

    | {
        json: unknown;
        formData?: never;
      }

    | {
        json?: never;
        formData: FormData;
      }

    | {
        json?: never;
        formData?: never;
      }

  );

export type ApiRequestOptions =
  | ReadApiRequestOptions
  | MutationApiRequestOptions;


// ==================================================
// 08. API CLIENT CONTRACT
// ==================================================

export interface SecureApiClient {

  request<T>(
    path: string,
    options?: ApiRequestOptions,
  ): Promise<T>;

  getBlob(
    path: string,
    options?: Pick<
      BaseApiRequestOptions,
      'signal' | 'timeoutMs' | 'query'
    >,
  ): Promise<Blob>;

}


// ==================================================
// 09. RESOURCE IDENTIFIER GUARD
// ==================================================

export function isValidResourceId(
  value: unknown,
): value is ResourceId {

  return (
    typeof value === 'number' &&
    Number.isSafeInteger(value) &&
    value > 0
  );

}


// ==================================================
// 10. PAGINATION VALIDATION
// ==================================================

export function normalizePagination(
  query: PaginationQuery = {},
): Required<PaginationQuery> {

  const limit =
    query.limit ??
    PAGINATION_LIMITS.DEFAULT_LIMIT;

  const offset =
    query.offset ??
    PAGINATION_LIMITS.DEFAULT_OFFSET;

  if (
    !Number.isSafeInteger(limit) ||
    limit < PAGINATION_LIMITS.MIN_LIMIT ||
    limit > PAGINATION_LIMITS.MAX_LIMIT
  ) {

    throw new RangeError(
      'Pagination limit must be between 1 and 100.'
    );

  }

  if (
    !Number.isSafeInteger(offset) ||
    offset < PAGINATION_LIMITS.DEFAULT_OFFSET ||
    offset > PAGINATION_LIMITS.MAX_OFFSET
  ) {

    throw new RangeError(
      'Pagination offset must be between 0 and 1000000.'
    );

  }

  return {
    limit,
    offset,
  };

}
