/**
 * FloodCanTho UI 2.2
 * Secure API Client
 *
 * Authentication, Community and Administration.
 * Independent from the configurable scientific API.
 */

import {
    API_CONFIG,
    AUTH_ENDPOINTS,
    COMMUNITY_ENDPOINTS,
    ADMIN_ENDPOINTS,
    buildApiUrl,
    normalizeApiTimeout,
    validateApiBaseUrl,
  } from '../config/api';
  
  import type {
    ApiRequestOptions,
    HttpMethod,
    QueryParameters,
    SecureApiClient,
  } from '../types/api';
  
  import {
    createHttpError,
    createTransportError,
    isApiError,
  } from '../utils/apiErrors';
  
  
  // 01. CLIENT CONFIGURATION
  
  const MAX_JSON_RESPONSE_BYTES = 8 * 1024 * 1024;
  
  const MAX_ERROR_RESPONSE_BYTES = 64 * 1024;
  
  const MAX_IMAGE_RESPONSE_BYTES = 10 * 1024 * 1024;
  
  const MAX_QUERY_LENGTH = 8192;
  
  type ResponseMode = 'json' | 'blob';
  
  type FetchImplementation = typeof fetch;
  
  type AbortKind = 'aborted' | 'timeout';
  
  
  // 02. HTTP METHOD ALLOWLIST
  
  const STATIC_METHODS = new Map<
    string,
    readonly HttpMethod[]
  >([
  
    [AUTH_ENDPOINTS.REGISTER, ['POST']],
    [AUTH_ENDPOINTS.VERIFY_EMAIL, ['POST']],
    [AUTH_ENDPOINTS.RESEND_VERIFICATION, ['POST']],
  
    [AUTH_ENDPOINTS.LOGIN, ['POST']],
    [AUTH_ENDPOINTS.LOGOUT, ['POST']],
  
    [AUTH_ENDPOINTS.GOOGLE_CHALLENGE, ['POST']],
    [AUTH_ENDPOINTS.GOOGLE_LOGIN, ['POST']],
  
    [AUTH_ENDPOINTS.ME, ['GET']],
    [AUTH_ENDPOINTS.PROFILE, ['PATCH']],
  
    [AUTH_ENDPOINTS.FORGOT_PASSWORD, ['POST']],
    [AUTH_ENDPOINTS.RESET_PASSWORD, ['POST']],
    [AUTH_ENDPOINTS.CHANGE_PASSWORD, ['POST']],
  
    [COMMUNITY_ENDPOINTS.HEALTH, ['GET']],
    [COMMUNITY_ENDPOINTS.REPORTS, ['GET', 'POST']],
  
    [COMMUNITY_ENDPOINTS.REPORTS_WITH_IMAGES, ['POST']],
  
    [COMMUNITY_ENDPOINTS.VIDEOS, ['GET']],
    [COMMUNITY_ENDPOINTS.MY_REPORTS, ['GET']],
    [COMMUNITY_ENDPOINTS.ADMIN_REPORTS, ['GET']],
  
    [COMMUNITY_ENDPOINTS.ADMIN_VIDEOS, ['GET', 'POST']],
  
    [ADMIN_ENDPOINTS.DASHBOARD, ['GET']],
    [ADMIN_ENDPOINTS.USERS, ['GET']],
    [ADMIN_ENDPOINTS.AUDIT_LOGS, ['GET']],
  
  ]);
  
  const DYNAMIC_METHODS: ReadonlyArray<{
    pattern: RegExp;
    methods: readonly HttpMethod[];
  }> = [
  
    {
      pattern: /^\/community\/reports\/[1-9]\d*$/,
      methods: ['GET'],
    },
  
    {
      pattern: /^\/community\/images\/[1-9]\d*$/,
      methods: ['GET'],
    },
  
    {
      pattern: /^\/community\/me\/reports\/[1-9]\d*$/,
      methods: ['GET', 'PATCH'],
    },
  
    {
      pattern: /^\/community\/me\/images\/[1-9]\d*$/,
      methods: ['GET'],
    },
  
    {
      pattern: /^\/community\/admin\/reports\/[1-9]\d*$/,
      methods: ['GET', 'PATCH'],
    },
  
    {
      pattern: /^\/community\/admin\/reports\/[1-9]\d*\/visibility$/,
      methods: ['PATCH'],
    },
  
    {
      pattern: /^\/community\/admin\/images\/[1-9]\d*$/,
      methods: ['GET'],
    },
  
    {
      pattern: /^\/community\/admin\/videos\/[1-9]\d*$/,
      methods: ['GET', 'PATCH'],
    },
  
    {
      pattern: /^\/community\/admin\/videos\/[1-9]\d*\/status$/,
      methods: ['PATCH'],
    },
  
    {
      pattern: /^\/admin\/users\/[1-9]\d*$/,
      methods: ['GET'],
    },
  
    {
      pattern: /^\/admin\/users\/[1-9]\d*\/role$/,
      methods: ['PATCH'],
    },
  
    {
      pattern: /^\/admin\/users\/[1-9]\d*\/status$/,
      methods: ['PATCH'],
    },
  
  ];
  
  export function isAllowedApiMethod(
    path: string,
    method: HttpMethod,
  ): boolean {
  
    try {
      buildApiUrl(path);
    } catch {
      return false;
    }
  
    const staticMethods =
      STATIC_METHODS.get(path);
  
    if (staticMethods) {
      return staticMethods.includes(method);
    }
  
    return DYNAMIC_METHODS.some(
      endpoint =>
        endpoint.pattern.test(path) &&
        endpoint.methods.includes(method)
    );
  }
  
  
  // 03. QUERY PARAMETER VALIDATION
  
  const ALLOWED_QUERY_KEYS = new Map<
    string,
    readonly string[]
  >([
  
    [
      COMMUNITY_ENDPOINTS.REPORTS,
      ['limit', 'offset'],
    ],
  
    [
      COMMUNITY_ENDPOINTS.MY_REPORTS,
      ['status', 'limit', 'offset'],
    ],
  
    [
      COMMUNITY_ENDPOINTS.ADMIN_REPORTS,
      [
        'status',
        'limit',
        'offset',
        'search',
        'severity',
        'visibility',
        'user_id',
      ],
    ],
  
    [
      COMMUNITY_ENDPOINTS.ADMIN_VIDEOS,
      [
        'is_active',
        'search',
        'limit',
        'offset',
      ],
    ],
  
    [
      ADMIN_ENDPOINTS.USERS,
      [
        'search',
        'role',
        'status',
        'verification',
        'limit',
        'offset',
      ],
    ],
  
    [
      ADMIN_ENDPOINTS.AUDIT_LOGS,
      [
        'actor_id',
        'target_id',
        'target_type',
        'action',
        'limit',
        'offset',
      ],
    ],
  
  ]);
  
  function buildQueryString(
    path: string,
    method: HttpMethod,
    query?: QueryParameters,
  ): string {
  
    if (query === undefined) {
      return '';
    }
  
    if (
      query === null ||
      typeof query !== 'object' ||
      Array.isArray(query)
    ) {
      throw createHttpError(400);
    }
  
    const params = new URLSearchParams();
  
    const allowedKeys =
      method === 'GET'
        ? ALLOWED_QUERY_KEYS.get(path) ?? []
        : [];
  
    for (const [key, value] of Object.entries(query)) {
  
      if (!allowedKeys.includes(key)) {
        throw createHttpError(400);
      }
  
      if (value === undefined || value === null) {
        continue;
      }
  
      if (
        typeof value !== 'string' &&
        typeof value !== 'number' &&
        typeof value !== 'boolean'
      ) {
        throw createHttpError(400);
      }
  
      if (
        typeof value === 'number' &&
        !Number.isFinite(value)
      ) {
        throw createHttpError(400);
      }
  
      if (
        typeof value === 'string' &&
        /[\u0000-\u001f\u007f]/.test(value)
      ) {
        throw createHttpError(400);
      }
  
      params.set(key, String(value));
    }
  
    const result = params.toString();
  
    if (result.length > MAX_QUERY_LENGTH) {
      throw createHttpError(400);
    }
  
    return result ? `?${result}` : '';
  }
  
  
  // 04. REQUEST BODY POLICY
  
  const BODYLESS_MUTATIONS = new Set<string>([
    AUTH_ENDPOINTS.LOGOUT,
    AUTH_ENDPOINTS.GOOGLE_CHALLENGE,
  ]);
  
  function prepareRequestBody(
    path: string,
    method: HttpMethod,
    options: ApiRequestOptions,
    headers: Headers,
  ): BodyInit | undefined {
  
    const hasJson = options.json !== undefined;
  
    const hasFormData =
      options.formData !== undefined;
  
    if (hasJson && hasFormData) {
      throw createHttpError(400);
    }
  
    if (
      method === 'GET' ||
      BODYLESS_MUTATIONS.has(path)
    ) {
  
      if (hasJson || hasFormData) {
        throw createHttpError(400);
      }
  
      // Backend security middleware expects JSON
      // content-type for authentication mutations.
  
      if (method !== 'GET') {
        headers.set(
          'Content-Type',
          'application/json'
        );
      }
  
      return undefined;
    }
  
    if (
      path === COMMUNITY_ENDPOINTS.REPORTS_WITH_IMAGES
    ) {
  
      if (
        !hasFormData ||
        hasJson ||
        !(options.formData instanceof FormData)
      ) {
        throw createHttpError(400);
      }
  
      // Browser must generate the multipart boundary.
      // Never set Content-Type manually here.
  
      return options.formData;
    }
  
    if (
      !hasJson ||
      hasFormData ||
      options.json === null ||
      typeof options.json !== 'object' ||
      Array.isArray(options.json)
    ) {
      throw createHttpError(400);
    }
  
    let body: string | undefined;
  
    try {
      body = JSON.stringify(options.json);
    } catch {
      throw createHttpError(400);
    }
  
    if (
      typeof body !== 'string' ||
      !body.startsWith('{')
    ) {
      throw createHttpError(400);
    }
  
    headers.set(
      'Content-Type',
      'application/json'
    );
  
    return body;
  }
  
  
  // 05. ABORT AND TIMEOUT CONTROLLER
  
  function createRequestController(
    timeoutMs: number,
    externalSignal?: AbortSignal,
  ) {
  
    const controller = new AbortController();
  
    let abortKind: AbortKind | undefined;
  
    function abort(kind: AbortKind): void {
  
      if (controller.signal.aborted) {
        return;
      }
  
      abortKind = kind;
  
      controller.abort();
    }
  
    const onExternalAbort = () => {
      abort('aborted');
    };
  
    if (externalSignal?.aborted) {
  
      abort('aborted');
  
    } else {
  
      externalSignal?.addEventListener(
        'abort',
        onExternalAbort,
        { once: true }
      );
    }
  
    const timer = setTimeout(
      () => abort('timeout'),
      timeoutMs
    );
  
    return {
  
      signal: controller.signal,
  
      getAbortKind: () => abortKind,
  
      cleanup: () => {
  
        clearTimeout(timer);
  
        externalSignal?.removeEventListener(
          'abort',
          onExternalAbort
        );
      },
    };
  }
  
  
  // 06. RESPONSE CONTENT-TYPE
  
  function getMediaType(
    response: Response,
  ): string {
  
    return (
      response.headers.get('Content-Type') ?? ''
    )
      .split(';', 1)[0]
      .trim()
      .toLowerCase();
  }
  
  function isJsonResponse(
    response: Response,
  ): boolean {
  
    const mediaType = getMediaType(response);
  
    return (
      mediaType === 'application/json' ||
      (
        mediaType.startsWith('application/') &&
        mediaType.endsWith('+json')
      )
    );
  }
  
  function isImageEndpoint(
    path: string,
  ): boolean {
  
    return (
      /^\/community\/(?:me\/|admin\/)?images\/[1-9]\d*$/
        .test(path)
    );
  }
  
  
  // 07. BOUNDED RESPONSE READING
  
  async function discardResponse(
    response: Response,
  ): Promise<void> {
  
    try {
      await response.body?.cancel();
    } catch {
      // Do not expose raw transport errors.
    }
  }
  
  async function readBoundedResponse(
    response: Response,
    maxBytes: number,
  ): Promise<Uint8Array> {
  
    const declaredLength =
      response.headers.get('Content-Length');
  
    if (
      declaredLength !== null &&
      /^\d+$/.test(declaredLength) &&
      Number(declaredLength) > maxBytes
    ) {
  
      await discardResponse(response);
  
      throw createTransportError(
        'invalid_response',
        response.status
      );
    }
  
    if (!response.body) {
      return new Uint8Array();
    }
  
    const reader = response.body.getReader();
  
    const chunks: Uint8Array[] = [];
  
    let total = 0;
  
    try {
  
      while (true) {
  
        const { value, done } =
          await reader.read();
  
        if (done) {
          break;
        }
  
        if (!value) {
          continue;
        }
  
        total += value.byteLength;
  
        if (total > maxBytes) {
  
          try {
            await reader.cancel();
          } catch {
            // Response is already being discarded.
          }
  
          throw createTransportError(
            'invalid_response',
            response.status
          );
        }
  
        chunks.push(value);
      }
  
    } finally {
  
      reader.releaseLock();
    }
  
    const output = new Uint8Array(total);
  
    let offset = 0;
  
    for (const chunk of chunks) {
  
      output.set(chunk, offset);
  
      offset += chunk.byteLength;
    }
  
    return output;
  }
  
  
  // 08. JSON RESPONSE PARSING
  
  async function readJsonResponse(
    response: Response,
    maxBytes: number,
  ): Promise<unknown> {
  
    if (!isJsonResponse(response)) {
  
      await discardResponse(response);
  
      throw createTransportError(
        'invalid_response',
        response.status
      );
    }
  
    const bytes = await readBoundedResponse(
      response,
      maxBytes
    );
  
    try {
  
      const text = new TextDecoder(
        'utf-8',
        { fatal: true }
      ).decode(bytes);
  
      return JSON.parse(text);
  
    } catch {
  
      throw createTransportError(
        'invalid_response',
        response.status
      );
    }
  }
  
  
  // 09. HTTP ERROR RESPONSE
  
  async function readHttpError(
    response: Response,
  ) {
  
    let payload: unknown;
  
    if (
      response.status === 422 &&
      isJsonResponse(response)
    ) {
  
      try {
  
        payload = await readJsonResponse(
          response,
          MAX_ERROR_RESPONSE_BYTES
        );
  
      } catch {
  
        payload = undefined;
      }
  
    } else {
  
      await discardResponse(response);
    }
  
    return createHttpError(
  
      response.status,
  
      payload,
  
      response.headers.get('Retry-After')
    );
  }
  
  
  // 10. SECURE IMAGE RESPONSE
  
  async function readImageResponse(
    response: Response,
  ): Promise<Blob> {
  
    const mediaType = getMediaType(response);
  
    // Community Backend normalizes uploaded images
    // and serves them as JPEG.
  
    if (mediaType !== 'image/jpeg') {
  
      await discardResponse(response);
  
      throw createTransportError(
        'invalid_response',
        response.status
      );
    }
  
    const bytes = await readBoundedResponse(
      response,
      MAX_IMAGE_RESPONSE_BYTES
    );
  
    // Check the JPEG start marker.
  
    if (
      bytes.length < 3 ||
      bytes[0] !== 0xff ||
      bytes[1] !== 0xd8 ||
      bytes[2] !== 0xff
    ) {
      throw createTransportError(
        'invalid_response',
        response.status
      );
    }
  
    const buffer = new ArrayBuffer(
      bytes.byteLength
    );
  
    new Uint8Array(buffer).set(bytes);
  
    return new Blob(
      [buffer],
      { type: 'image/jpeg' }
    );
  }
  
  
  // 11. SECURE API CLIENT FACTORY
  
  export function createSecureApiClient(
  
    fetchImplementation: FetchImplementation =
      (...args) => globalThis.fetch(...args),
  
  ): SecureApiClient {
  
    async function execute(
  
      path: string,
  
      options: ApiRequestOptions,
  
      mode: ResponseMode,
  
    ): Promise<unknown> {
  
      let baseUrl: string;
  
      let timeoutMs: number;
  
      try {
  
        validateApiBaseUrl(
          import.meta.env?.VITE_API_BASE_URL
        );
  
        baseUrl = buildApiUrl(path);
  
        timeoutMs = normalizeApiTimeout(
          options.timeoutMs
        );
  
      } catch {
  
        throw createHttpError(400);
      }
  
      const method = options.method ?? 'GET';
  
      if (!isAllowedApiMethod(path, method)) {
        throw createHttpError(400);
      }
  
      // Prevent JSON and image endpoints
      // from being used interchangeably.
  
      if (
        (mode === 'blob') !==
        isImageEndpoint(path)
      ) {
        throw createHttpError(400);
      }
  
      const url =
        baseUrl +
        buildQueryString(
          path,
          method,
          options.query
        );
  
      const headers = new Headers({
  
        Accept: mode === 'blob'
          ? 'image/jpeg'
          : 'application/json',
  
      });
  
      const body = prepareRequestBody(
        path,
        method,
        options,
        headers
      );
  
      const request = createRequestController(
        timeoutMs,
        options.signal
      );
  
      try {
  
        if (request.signal.aborted) {
          throw createTransportError('aborted');
        }
  
        let response: Response;
  
        try {
  
          response = await fetchImplementation(
            url,
            {
              method,
  
              headers,
  
              body,
  
              signal: request.signal,
  
              credentials: API_CONFIG.CREDENTIALS,
  
              cache: API_CONFIG.CACHE,
  
              redirect: API_CONFIG.REDIRECT,
  
              mode: 'same-origin',
  
              referrerPolicy: 'no-referrer',
            }
          );
  
        } catch {
  
          const abortKind =
            request.getAbortKind();
  
          if (abortKind) {
            throw createTransportError(abortKind);
          }
  
          throw createTransportError('network');
        }
  
        if (request.signal.aborted) {
          throw createTransportError(
            request.getAbortKind() ?? 'aborted'
          );
        }
  
        if (
          response.redirected ||
          response.type === 'opaqueredirect' ||
          response.type === 'opaque'
        ) {
  
          await discardResponse(response);
  
          throw createTransportError(
            'invalid_response',
            response.status || null
          );
        }
  
        if (!response.ok) {
  
          const error =
            await readHttpError(response);
  
          throw error;
        }
  
        const result = mode === 'blob'
  
          ? await readImageResponse(response)
  
          : await readJsonResponse(
              response,
              MAX_JSON_RESPONSE_BYTES
            );
  
        if (request.signal.aborted) {
  
          throw createTransportError(
            request.getAbortKind() ?? 'aborted'
          );
        }
  
        return result;
  
      } catch (error) {
  
        const abortKind =
          request.getAbortKind();
  
        if (abortKind) {
          throw createTransportError(abortKind);
        }
  
        if (isApiError(error)) {
          throw error;
        }
  
        throw createTransportError('network');
  
      } finally {
  
        request.cleanup();
      }
    }
  
    return Object.freeze({
  
      async request<T>(
  
        path: string,
  
        options: ApiRequestOptions = {},
  
      ): Promise<T> {
  
        const result = await execute(
          path,
          options,
          'json'
        );
  
        return result as T;
      },
  
      async getBlob(
  
        path: string,
  
        options = {},
  
      ): Promise<Blob> {
  
        const result = await execute(
          path,
          {
            ...options,
            method: 'GET',
          },
          'blob'
        );
  
        if (!(result instanceof Blob)) {
          throw createTransportError(
            'invalid_response'
          );
        }
  
        return result;
      },
  
    });
  }
  
  
  // 12. DEFAULT CLIENT INSTANCE
  
  export const apiClient =
    createSecureApiClient();
  
  export default apiClient;
  