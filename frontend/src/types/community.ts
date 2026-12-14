/**
 * FloodCanTho UI 2.2
 * Community API Types
 * Backend API v2.0.0
 */

import {
    isValidResourceId,
    type ResourceId,
    type ISODateTime,
    type PaginationQuery,
    type PaginationMetadata,
    type MessageResponse,
  } from './api';
  
  
  // ==================================================
  // 01. COMMUNITY CONSTANTS
  // ==================================================
  
  export const COMMUNITY_LIMITS = {
    LOCATION_MIN_LENGTH: 3,
    LOCATION_MAX_LENGTH: 250,
  
    DESCRIPTION_MAX_LENGTH: 2000,
  
    MIN_DEPTH_CM: 0,
    MAX_DEPTH_CM: 1000,
  
    REASON_MIN_LENGTH: 5,
    REASON_MAX_LENGTH: 500,
  
    MODERATION_NOTE_MAX_LENGTH: 1000,
  
    MIN_IMAGES: 1,
    MAX_IMAGES: 3,
    MAX_IMAGE_SIZE_BYTES: 5 * 1024 * 1024,
  
    SEARCH_MAX_LENGTH: 250,
  
    VIDEO_TITLE_MIN_LENGTH: 3,
    VIDEO_TITLE_MAX_LENGTH: 250,
  
    SOURCE_NAME_MIN_LENGTH: 2,
    SOURCE_NAME_MAX_LENGTH: 150,
  
    URL_MAX_LENGTH: 2083,
  
    MAX_FUTURE_TIME_MS: 5 * 60 * 1000,
  } as const;
  
  
  // ==================================================
  // 02. COMMUNITY ENUMS
  // ==================================================
  
  export const FLOOD_SEVERITIES = [
    'low',
    'medium',
    'high',
    'unknown',
  ] as const;
  
  export type FloodSeverity =
    typeof FLOOD_SEVERITIES[number];
  
  export const REPORT_STATUSES = [
    'pending',
    'approved',
    'rejected',
  ] as const;
  
  export type ReportStatus =
    typeof REPORT_STATUSES[number];
  
  export type VerificationDecision =
    | 'approved'
    | 'rejected';
  
  export type ReportVisibility =
    | 'visible'
    | 'hidden';
  
  export type ModerationAction =
    | 'approved'
    | 'rejected'
    | 'hidden'
    | 'restored'
    | 'no_change';
  
  export type VideoAction =
    | 'created'
    | 'updated'
    | 'hidden'
    | 'restored'
    | 'no_change';
  
  
  // ==================================================
  // 03. DISPLAY LABELS
  // ==================================================
  
  export const FLOOD_SEVERITY_LABELS: Readonly<
    Record<FloodSeverity, string>
  > = Object.freeze({
    low: 'Ngập nhẹ',
    medium: 'Ngập trung bình',
    high: 'Ngập nghiêm trọng',
    unknown: 'Chưa xác định',
  });
  
  export const REPORT_STATUS_LABELS: Readonly<
    Record<ReportStatus, string>
  > = Object.freeze({
    pending: 'Chờ duyệt',
    approved: 'Đã phê duyệt',
    rejected: 'Đã từ chối',
  });
  
  export const REPORT_VISIBILITY_LABELS: Readonly<
    Record<ReportVisibility, string>
  > = Object.freeze({
    visible: 'Không bị ẩn',
    hidden: 'Đã ẩn',
  });
  
  
  // ==================================================
  // 04. COMMUNITY HEALTH
  // ==================================================
  
  export interface CommunityHealthResponse {
    status: string;
    module: string;
    database: string;
    total_reports: number;
    approved_reports: number;
    historical_videos: number;
    is_realtime_forecast?: false;
  }
  
  
  // ==================================================
  // 05. REPORT IMAGE
  // ==================================================
  
  export interface ReportImageResponse {
    id: ResourceId;
    report_id: ResourceId;
    image_url: string;
    mime_type: string;
    file_size_bytes: number;
    uploaded_at: ISODateTime;
  }
  
  
  // ==================================================
  // 06. REPORT CREATION
  // ==================================================
  
  export interface FloodReportCreate {
    latitude: number;
    longitude: number;
  
    location_name: string;
  
    severity?: FloodSeverity;
  
    estimated_depth_cm?: number | null;
  
    description?: string | null;
  
    observed_at: ISODateTime;
  }
  
  export interface FloodReportCreateResponse
    extends MessageResponse {
  
    id: ResourceId;
  
    status?: 'pending';
  }
  
  /**
   * Frontend input for multipart upload.
   * The service serializes report into report_json
   * and appends each file using the images field.
   */
  
  export interface FloodReportWithImagesRequest {
    report: FloodReportCreate;
    images: File[];
  }
  
  
  // ==================================================
  // 07. PUBLIC REPORTS
  // ==================================================
  
  export interface FloodReportResponse {
    id: ResourceId;
  
    latitude: number;
    longitude: number;
  
    location_name: string;
  
    severity: FloodSeverity;
  
    estimated_depth_cm?: number | null;
  
    description?: string | null;
  
    observed_at: ISODateTime;
    created_at: ISODateTime;
  
    status: ReportStatus;
  
    images?: ReportImageResponse[];
  }
  
  export interface FloodReportListResponse
    extends PaginationMetadata {
  
    reports: FloodReportResponse[];
  }
  
  export type PublicReportQuery =
    PaginationQuery;
  
  
  // ==================================================
  // 08. VERIFICATION HISTORY
  // ==================================================
  
  export interface CommunityVerificationResponse {
    id: ResourceId;
  
    report_id: ResourceId;
  
    report_revision: number;
  
    decision: VerificationDecision;
  
    note?: string | null;
  
    verified_at: ISODateTime;
  }
  
  
  // ==================================================
  // 09. OWNER REPORTS
  // ==================================================
  
  export interface CommunityReportOwnerResponse
    extends FloodReportResponse {
  
    revision: number;
  
    updated_at?: ISODateTime | null;
  
    is_hidden: boolean;
  
    hidden_at?: ISODateTime | null;
  
    hidden_reason?: string | null;
  
    latest_verification?:
      CommunityVerificationResponse | null;
  }
  
  export interface CommunityReportOwnerListResponse
    extends PaginationMetadata {
  
    reports: CommunityReportOwnerResponse[];
  }
  
  export interface CommunityOwnerReportQuery
    extends PaginationQuery {
  
    status?: ReportStatus | null;
  }
  
  
  // ==================================================
  // 10. OWNER REPORT UPDATE
  // ==================================================
  
  /**
   * This is a complete report update,
   * not a partial update.
   */
  
  export interface CommunityReportUpdateRequest
    extends FloodReportCreate {
  
    expected_revision: number;
  }
  
  export interface CommunityReportUpdateResponse
    extends MessageResponse {
  
    report_id: ResourceId;
  
    revision: number;
  
    status?: 'pending';
  }
  
  
  // ==================================================
  // 11. ADMIN REPORTS
  // ==================================================
  
  export interface CommunityReportAdminResponse
    extends CommunityReportOwnerResponse {
  
    user_id?: ResourceId | null;
  
    owner_name?: string | null;
  
    hidden_by?: ResourceId | null;
  }
  
  export interface CommunityReportAdminListResponse
    extends PaginationMetadata {
  
    reports: CommunityReportAdminResponse[];
  }
  
  export interface CommunityAdminReportQuery
    extends CommunityOwnerReportQuery {
  
    search?: string | null;
  
    severity?: FloodSeverity | null;
  
    visibility?: ReportVisibility | null;
  
    user_id?: ResourceId | null;
  }
  
  
  // ==================================================
  // 12. MODERATION REQUESTS
  // ==================================================
  
  export interface CommunityReportModerationRequest {
    expected_revision: number;
  
    decision: VerificationDecision;
  
    note?: string | null;
  }
  
  export interface CommunityReportVisibilityRequest {
    expected_revision: number;
  
    is_hidden: boolean;
  
    reason: string;
  }
  
  export interface CommunityModerationResponse
    extends MessageResponse {
  
    report_id: ResourceId;
  
    revision: number;
  
    status: ReportStatus;
  
    is_hidden: boolean;
  
    action: ModerationAction;
  }
  
  
  // ==================================================
  // 13. PUBLIC HISTORICAL VIDEOS
  // ==================================================
  
  export interface FloodVideoResponse {
    id: ResourceId;
  
    title: string;
  
    location_name: string;
  
    latitude?: number | null;
    longitude?: number | null;
  
    recorded_at?: string | null;
    published_at?: string | null;
  
    source_name: string;
    source_url: string;
  
    embed_url?: string | null;
  
    description?: string | null;
  
    created_at: ISODateTime;
  }
  
  /**
   * Public video list does not contain
   * limit or offset fields.
   */
  
  export interface FloodVideoListResponse {
    total: number;
  
    videos: FloodVideoResponse[];
  }
  
  
  // ==================================================
  // 14. ADMIN VIDEO MANAGEMENT
  // ==================================================
  
  export interface CommunityVideoCreateRequest {
    title: string;
  
    location_name: string;
  
    latitude?: number | null;
    longitude?: number | null;
  
    recorded_at?: ISODateTime | null;
    published_at?: ISODateTime | null;
  
    source_name: string;
    source_url: string;
  
    embed_url?: string | null;
  
    description?: string | null;
  }
  
  export type CommunityVideoUpdateRequest =
    CommunityVideoCreateRequest;
  
  export interface CommunityVideoStatusRequest {
    reason: string;
  
    is_active: boolean;
  }
  
  export interface CommunityVideoAdminResponse
    extends FloodVideoResponse {
  
    is_active: boolean;
  
    created_by?: ResourceId | null;
  
    updated_by?: ResourceId | null;
  
    updated_at?: ISODateTime | null;
  }
  
  export interface CommunityVideoAdminListResponse
    extends PaginationMetadata {
  
    videos: CommunityVideoAdminResponse[];
  }
  
  export interface CommunityAdminVideoQuery
    extends PaginationQuery {
  
    is_active?: boolean | null;
  
    search?: string | null;
  }
  
  export interface CommunityVideoActionResponse
    extends MessageResponse {
  
    video: CommunityVideoAdminResponse;
  
    action: VideoAction;
  }
  
  
  // ==================================================
  // 15. RUNTIME ENUM GUARDS
  // ==================================================
  
  export function isFloodSeverity(
    value: unknown,
  ): value is FloodSeverity {
  
    return (
      typeof value === 'string' &&
      FLOOD_SEVERITIES.some(
        severity => severity === value
      )
    );
  }
  
  export function isReportStatus(
    value: unknown,
  ): value is ReportStatus {
  
    return (
      typeof value === 'string' &&
      REPORT_STATUSES.some(
        status => status === value
      )
    );
  }
  
  export function isVerificationDecision(
    value: unknown,
  ): value is VerificationDecision {
  
    return (
      value === 'approved' ||
      value === 'rejected'
    );
  }
  
  export function isReportVisibility(
    value: unknown,
  ): value is ReportVisibility {
  
    return (
      value === 'visible' ||
      value === 'hidden'
    );
  }
  
  
  // ==================================================
  // 16. NUMERIC VALIDATION
  // ==================================================
  
  export function isValidRevision(
    value: unknown,
  ): value is number {
  
    return (
      typeof value === 'number' &&
      Number.isSafeInteger(value) &&
      value >= 1
    );
  }
  
  export function isValidLatitude(
    value: unknown,
  ): value is number {
  
    return (
      typeof value === 'number' &&
      Number.isFinite(value) &&
      value >= -90 &&
      value <= 90
    );
  }
  
  export function isValidLongitude(
    value: unknown,
  ): value is number {
  
    return (
      typeof value === 'number' &&
      Number.isFinite(value) &&
      value >= -180 &&
      value <= 180
    );
  }
  
  export function isValidEstimatedDepth(
    value: unknown,
  ): value is number {
  
    return (
      typeof value === 'number' &&
      Number.isFinite(value) &&
      value >= COMMUNITY_LIMITS.MIN_DEPTH_CM &&
      value <= COMMUNITY_LIMITS.MAX_DEPTH_CM
    );
  }
  
  
  // ==================================================
  // 17. INTERNAL VALIDATION HELPERS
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
  
  function isOptionalNullableDateTime(
    value: unknown,
  ): boolean {
  
    return (
      value === undefined ||
      value === null ||
      isDateTime(value)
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
  
  
  // ==================================================
  // 18. REPORT IMAGE GUARD
  // ==================================================
  
  export function isReportImageResponse(
    value: unknown,
  ): value is ReportImageResponse {
  
    return (
      isRecord(value) &&
      isValidResourceId(value.id) &&
      isValidResourceId(value.report_id) &&
      isNonEmptyString(value.image_url) &&
      isNonEmptyString(value.mime_type) &&
      isNonNegativeInteger(value.file_size_bytes) &&
      isDateTime(value.uploaded_at)
    );
  }
  
  
  // ==================================================
  // 19. PUBLIC REPORT GUARD
  // ==================================================
  
  export function isFloodReportResponse(
    value: unknown,
  ): value is FloodReportResponse {
  
    if (!isRecord(value)) {
      return false;
    }
  
    return (
      isValidResourceId(value.id) &&
      isValidLatitude(value.latitude) &&
      isValidLongitude(value.longitude) &&
      isNonEmptyString(value.location_name) &&
      isFloodSeverity(value.severity) &&
      isReportStatus(value.status) &&
  
      (
        value.estimated_depth_cm === undefined ||
        value.estimated_depth_cm === null ||
        isValidEstimatedDepth(value.estimated_depth_cm)
      ) &&
  
      isOptionalNullableString(value.description) &&
  
      isDateTime(value.observed_at) &&
      isDateTime(value.created_at) &&
  
      (
        value.images === undefined ||
        (
          Array.isArray(value.images) &&
          value.images.every(image =>
            isReportImageResponse(image) &&
            image.report_id === value.id
          )
        )
      )
    );
  }
  
  
  // ==================================================
  // 20. VERIFICATION RESPONSE GUARD
  // ==================================================
  
  export function isCommunityVerificationResponse(
    value: unknown,
  ): value is CommunityVerificationResponse {
  
    return (
      isRecord(value) &&
      isValidResourceId(value.id) &&
      isValidResourceId(value.report_id) &&
      isValidRevision(value.report_revision) &&
      isVerificationDecision(value.decision) &&
      isOptionalNullableString(value.note) &&
      isDateTime(value.verified_at)
    );
  }
  
  
  // ==================================================
  // 21. OWNER AND ADMIN REPORT GUARDS
  // ==================================================
  
  export function isCommunityReportOwnerResponse(
    value: unknown,
  ): value is CommunityReportOwnerResponse {
  
    if (!isRecord(value)) {
      return false;
    }
  
    if (!isFloodReportResponse(value)) {
      return false;
    }
  
    const report =
      value as unknown as Record<string, unknown>;
  
    const verification =
      report.latest_verification;
  
    return (
      isValidRevision(report.revision) &&
      typeof report.is_hidden === 'boolean' &&
  
      isOptionalNullableDateTime(report.updated_at) &&
      isOptionalNullableDateTime(report.hidden_at) &&
      isOptionalNullableString(report.hidden_reason) &&
  
      (
        verification === undefined ||
        verification === null ||
        (
          isCommunityVerificationResponse(verification) &&
          verification.report_id === report.id &&
          verification.report_revision === report.revision
        )
      )
    );
  }
  
  export function isCommunityReportAdminResponse(
    value: unknown,
  ): value is CommunityReportAdminResponse {
  
    if (!isCommunityReportOwnerResponse(value)) {
      return false;
    }
  
    const report =
      value as unknown as Record<string, unknown>;
  
    return (
      isOptionalNullableId(report.user_id) &&
      isOptionalNullableString(report.owner_name) &&
      isOptionalNullableId(report.hidden_by)
    );
  }
  
  
  // ==================================================
  // 22. PAGINATION RESPONSE GUARDS
  // ==================================================
  
  function hasPaginationMetadata(
    value: Record<string, unknown>,
  ): boolean {
  
    return (
      isNonNegativeInteger(value.total) &&
  
      typeof value.limit === 'number' &&
      Number.isSafeInteger(value.limit) &&
      value.limit >= 1 &&
      value.limit <= 100 &&
  
      isNonNegativeInteger(value.offset) &&
      value.offset <= 1_000_000
    );
  }
  
  export function isFloodReportListResponse(
    value: unknown,
  ): value is FloodReportListResponse {
  
    return (
      isRecord(value) &&
      hasPaginationMetadata(value) &&
      Array.isArray(value.reports) &&
      value.reports.every(isFloodReportResponse)
    );
  }
  
  export function isCommunityReportOwnerListResponse(
    value: unknown,
  ): value is CommunityReportOwnerListResponse {
  
    return (
      isRecord(value) &&
      hasPaginationMetadata(value) &&
      Array.isArray(value.reports) &&
      value.reports.every(
        isCommunityReportOwnerResponse
      )
    );
  }
  
  export function isCommunityReportAdminListResponse(
    value: unknown,
  ): value is CommunityReportAdminListResponse {
  
    return (
      isRecord(value) &&
      hasPaginationMetadata(value) &&
      Array.isArray(value.reports) &&
      value.reports.every(
        isCommunityReportAdminResponse
      )
    );
  }
  
  
  // ==================================================
  // 23. VIDEO RESPONSE GUARDS
  // ==================================================
  
  export function isFloodVideoResponse(
    value: unknown,
  ): value is FloodVideoResponse {
  
    if (!isRecord(value)) {
      return false;
    }
  
    return (
      isValidResourceId(value.id) &&
      isNonEmptyString(value.title) &&
      isNonEmptyString(value.location_name) &&
      isNonEmptyString(value.source_name) &&
      isNonEmptyString(value.source_url) &&
  
      (
        value.latitude === undefined ||
        value.latitude === null ||
        isValidLatitude(value.latitude)
      ) &&
  
      (
        value.longitude === undefined ||
        value.longitude === null ||
        isValidLongitude(value.longitude)
      ) &&
  
      isOptionalNullableString(value.recorded_at) &&
      isOptionalNullableString(value.published_at) &&
      isOptionalNullableString(value.embed_url) &&
      isOptionalNullableString(value.description) &&
  
      isDateTime(value.created_at)
    );
  }
  
  export function isCommunityVideoAdminResponse(
    value: unknown,
  ): value is CommunityVideoAdminResponse {
  
    if (!isFloodVideoResponse(value)) {
      return false;
    }
  
    const video =
      value as unknown as Record<string, unknown>;
  
    return (
      typeof video.is_active === 'boolean' &&
      isOptionalNullableId(video.created_by) &&
      isOptionalNullableId(video.updated_by) &&
      isOptionalNullableDateTime(video.updated_at)
    );
  }
  
  export function isFloodVideoListResponse(
    value: unknown,
  ): value is FloodVideoListResponse {
  
    return (
      isRecord(value) &&
      isNonNegativeInteger(value.total) &&
      Array.isArray(value.videos) &&
      value.videos.every(isFloodVideoResponse)
    );
  }
  
  export function isCommunityVideoAdminListResponse(
    value: unknown,
  ): value is CommunityVideoAdminListResponse {
  
    return (
      isRecord(value) &&
      hasPaginationMetadata(value) &&
      Array.isArray(value.videos) &&
      value.videos.every(isCommunityVideoAdminResponse)
    );
  }
  
  
  // ==================================================
  // 24. ACTION RESPONSE GUARDS
  // ==================================================
  
  export function isFloodReportCreateResponse(
    value: unknown,
  ): value is FloodReportCreateResponse {
  
    return (
      isRecord(value) &&
      isValidResourceId(value.id) &&
      typeof value.message === 'string' &&
      (
        value.status === undefined ||
        value.status === 'pending'
      )
    );
  }
  
  export function isCommunityReportUpdateResponse(
    value: unknown,
  ): value is CommunityReportUpdateResponse {
  
    return (
      isRecord(value) &&
      isValidResourceId(value.report_id) &&
      isValidRevision(value.revision) &&
      typeof value.message === 'string' &&
      (
        value.status === undefined ||
        value.status === 'pending'
      )
    );
  }
  
  export function isCommunityModerationResponse(
    value: unknown,
  ): value is CommunityModerationResponse {
  
    return (
      isRecord(value) &&
      isValidResourceId(value.report_id) &&
      isValidRevision(value.revision) &&
      isReportStatus(value.status) &&
      typeof value.is_hidden === 'boolean' &&
      typeof value.message === 'string' &&
      [
        'approved',
        'rejected',
        'hidden',
        'restored',
        'no_change',
      ].some(action => action === value.action)
    );
  }
  
  export function isCommunityVideoActionResponse(
    value: unknown,
  ): value is CommunityVideoActionResponse {
  
    return (
      isRecord(value) &&
      isCommunityVideoAdminResponse(value.video) &&
      typeof value.message === 'string' &&
      [
        'created',
        'updated',
        'hidden',
        'restored',
        'no_change',
      ].some(action => action === value.action)
    );
  }
  
  export function isCommunityHealthResponse(
    value: unknown,
  ): value is CommunityHealthResponse {
  
    return (
      isRecord(value) &&
      typeof value.status === 'string' &&
      typeof value.module === 'string' &&
      typeof value.database === 'string' &&
      isNonNegativeInteger(value.total_reports) &&
      isNonNegativeInteger(value.approved_reports) &&
      isNonNegativeInteger(value.historical_videos) &&
      (
        value.is_realtime_forecast === undefined ||
        value.is_realtime_forecast === false
      )
    );
  }
  
  
  // ==================================================
  // 25. UI VISIBILITY HELPERS
  // ==================================================
  
  /**
   * Public reports must be approved and not hidden.
   * Backend visibility rules remain authoritative.
   */
  
  export function isPubliclyVisibleReport(
    report: CommunityReportOwnerResponse,
  ): boolean {
  
    return (
      report.status === 'approved' &&
      report.is_hidden === false
    );
  }
  
  /**
   * A verification is current only when
   * it belongs to the same report revision.
   */
  
  export function hasCurrentVerification(
    report: CommunityReportOwnerResponse,
  ): boolean {
  
    const verification =
      report.latest_verification;
  
    return (
      verification != null &&
      verification.report_id === report.id &&
      verification.report_revision === report.revision
    );
  }
  