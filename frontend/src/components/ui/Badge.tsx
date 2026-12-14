/**
 * FloodCanTho UI 2.2
 * Badge and Status Components
 */

import {
    forwardRef,
    type HTMLAttributes,
    type ReactNode,
  } from 'react';
  
  import {
    Clock3,
    CircleCheck,
    CircleX,
    EyeOff,
    UserRound,
    ShieldCheck,
    Shield,
  } from 'lucide-react';
  
  import '../../styles/badges.css';
  
  
  // ==================================================
  // 01. BADGE TYPES
  // ==================================================
  
  export type BadgeVariant =
    | 'primary'
    | 'neutral'
    | 'success'
    | 'warning'
    | 'danger'
    | 'info'
    | 'gold';
  
  export type BadgeSize =
    | 'sm'
    | 'md';
  
  export interface BadgeProps
    extends HTMLAttributes<HTMLSpanElement> {
  
    variant?: BadgeVariant;
  
    size?: BadgeSize;
  
    icon?: ReactNode;
  
    dot?: boolean;
  
  }
  
  
  // ==================================================
  // 02. BASE BADGE
  // ==================================================
  
  export const Badge = forwardRef<
    HTMLSpanElement,
    BadgeProps
  >(function Badge(
    {
      variant = 'neutral',
      size = 'md',
      icon,
      dot = false,
      className = '',
      children,
      ...props
    },
    ref,
  ) {
  
    const classes = [
      'fc-badge',
      `fc-badge--${variant}`,
      `fc-badge--${size}`,
      className,
    ].filter(Boolean).join(' ');
  
    return (
      <span
        {...props}
        ref={ref}
        className={classes}
      >
  
        {dot && (
          <span
            className="fc-badge__dot"
            aria-hidden="true"
          />
        )}
  
        {icon && (
          <span
            className="fc-badge__icon"
            aria-hidden="true"
          >
            {icon}
          </span>
        )}
  
        <span className="fc-badge__label">
          {children}
        </span>
  
      </span>
    );
  });
  
  
  // ==================================================
  // 03. REPORT STATUS BADGE
  // ==================================================
  
  export type ReportBadgeStatus =
    | 'pending'
    | 'approved'
    | 'rejected';
  
  export interface ReportStatusBadgeProps {
  
    status: ReportBadgeStatus;
  
    isHidden?: boolean;
  
    size?: BadgeSize;
  
    className?: string;
  
  }
  
  export function ReportStatusBadge({
    status,
    isHidden = false,
    size = 'md',
    className = '',
  }: ReportStatusBadgeProps) {
  
    const config = {
  
      pending: {
        variant: 'warning',
        label: 'Chờ duyệt',
        icon: <Clock3 />,
      },
  
      approved: {
        variant: 'success',
        label: 'Đã phê duyệt',
        icon: <CircleCheck />,
      },
  
      rejected: {
        variant: 'danger',
        label: 'Đã từ chối',
        icon: <CircleX />,
      },
  
    } as const;
  
    const current = config[status];
  
    if (!current) {
  
      return (
        <Badge
          variant="neutral"
          size={size}
          className={className}
        >
          Không xác định
        </Badge>
      );
    }
  
    return (
      <span className="fc-badge-group">
  
        <Badge
          variant={current.variant}
          size={size}
          icon={current.icon}
          className={className}
        >
          {current.label}
        </Badge>
  
        {isHidden && (
          <Badge
            variant="neutral"
            size={size}
            icon={<EyeOff />}
          >
            Đã ẩn
          </Badge>
        )}
  
      </span>
    );
  }
  
  
  // ==================================================
  // 04. USER ROLE BADGE
  // ==================================================
  
  export type BadgeUserRole =
    | 'member'
    | 'moderator'
    | 'super_admin';
  
  export interface RoleBadgeProps {
  
    role: BadgeUserRole;
  
    size?: BadgeSize;
  
    className?: string;
  
  }
  
  export function RoleBadge({
    role,
    size = 'md',
    className = '',
  }: RoleBadgeProps) {
  
    const config = {
  
      member: {
        variant: 'neutral',
        label: 'Thành viên',
        icon: <UserRound />,
      },
  
      moderator: {
        variant: 'info',
        label: 'Kiểm duyệt viên',
        icon: <ShieldCheck />,
      },
  
      super_admin: {
        variant: 'gold',
        label: 'Super Admin',
        icon: <Shield />,
      },
  
    } as const;
  
    const current = config[role];
  
    if (!current) {
  
      return (
        <Badge
          variant="neutral"
          size={size}
          className={className}
        >
          Không xác định
        </Badge>
      );
    }
  
    return (
      <Badge
        variant={current.variant}
        icon={current.icon}
        size={size}
        className={className}
      >
        {current.label}
      </Badge>
    );
  }
  
  
  // ==================================================
  // 05. ACCOUNT STATUS BADGE
  // ==================================================
  
  export interface AccountStatusBadgeProps {
  
    isActive: boolean;
  
    size?: BadgeSize;
  
  }
  
  export function AccountStatusBadge({
    isActive,
    size = 'md',
  }: AccountStatusBadgeProps) {
  
    return (
      <Badge
        variant={isActive ? 'success' : 'danger'}
        size={size}
        dot
      >
        {isActive ? 'Đang hoạt động' : 'Đã khóa'}
      </Badge>
    );
  }
  
  
  // ==================================================
  // 06. VIDEO STATUS BADGE
  // ==================================================
  
  export interface VideoStatusBadgeProps {
  
    isActive: boolean;
  
    size?: BadgeSize;
  
  }
  
  export function VideoStatusBadge({
    isActive,
    size = 'md',
  }: VideoStatusBadgeProps) {
  
    return (
      <Badge
        variant={isActive ? 'success' : 'neutral'}
        size={size}
        dot
      >
        {isActive ? 'Đang hiển thị' : 'Đã ẩn'}
      </Badge>
    );
  }
  
  
  Badge.displayName = 'Badge';
  
  export default Badge;
  