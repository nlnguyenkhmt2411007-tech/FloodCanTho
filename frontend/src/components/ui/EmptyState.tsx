/**
 * FloodCanTho UI 2.2
 * Reusable Empty State Component
 */

import type {
    HTMLAttributes,
    ReactNode,
  } from 'react';
  
  import {
    Inbox,
    SearchX,
    CircleAlert,
    ShieldAlert,
  } from 'lucide-react';
  
  import '../../styles/collections.css';
  
  export type EmptyStateVariant =
    | 'empty'
    | 'search'
    | 'error'
    | 'forbidden';
  
  export interface EmptyStateProps
    extends Omit<
      HTMLAttributes<HTMLDivElement>,
      'title'
    > {
  
    variant?: EmptyStateVariant;
  
    title?: ReactNode;
  
    description?: ReactNode;
  
    icon?: ReactNode;
  
    action?: ReactNode;
  
    compact?: boolean;
  
  }
  
  const VARIANTS = {
  
    empty: {
      icon: Inbox,
      title: 'Chưa có dữ liệu',
      description:
        'Nội dung sẽ được hiển thị khi có dữ liệu.',
    },
  
    search: {
      icon: SearchX,
      title: 'Không tìm thấy kết quả',
      description:
        'Hãy thử thay đổi từ khóa hoặc bộ lọc.',
    },
  
    error: {
      icon: CircleAlert,
      title: 'Không thể tải dữ liệu',
      description:
        'Vui lòng kiểm tra kết nối và thử lại.',
    },
  
    forbidden: {
      icon: ShieldAlert,
      title: 'Không có quyền truy cập',
      description:
        'Tài khoản của bạn không có quyền thực hiện thao tác này.',
    },
  
  } as const;
  
  export function EmptyState({
    variant = 'empty',
    title,
    description,
    icon,
    action,
    compact = false,
    className = '',
    ...props
  }: EmptyStateProps) {
  
    const config = VARIANTS[variant];
  
    const Icon = config.icon;
  
    return (
      <div
        {...props}
        className={[
          'fc-empty-state',
          `fc-empty-state--${variant}`,
          compact && 'fc-empty-state--compact',
          className,
        ].filter(Boolean).join(' ')}
      >
  
        <div
          className="fc-empty-state__icon"
          aria-hidden="true"
        >
          {icon ?? <Icon />}
        </div>
  
        <div className="fc-empty-state__content">
  
          <h3 className="fc-empty-state__title">
            {title ?? config.title}
          </h3>
  
          <div className="fc-empty-state__description">
            {description ?? config.description}
          </div>
  
        </div>
  
        {action && (
          <div className="fc-empty-state__action">
            {action}
          </div>
        )}
  
      </div>
    );
  }
  
  export default EmptyState;
  