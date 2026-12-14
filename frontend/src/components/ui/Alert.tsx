/**
 * FloodCanTho UI 2.2
 * Accessible Alert Component
 */

import {
    forwardRef,
    type HTMLAttributes,
    type ReactNode,
  } from 'react';
  
  import {
    CircleCheck,
    CircleAlert,
    TriangleAlert,
    Info,
    X,
  } from 'lucide-react';
  
  import { IconButton } from './IconButton';
  
  import '../../styles/feedback.css';
  
  
  // ==================================================
  // 01. ALERT TYPES
  // ==================================================
  
  export type AlertVariant =
    | 'success'
    | 'warning'
    | 'danger'
    | 'info'
    | 'neutral';
  
  export interface AlertProps
    extends Omit<
      HTMLAttributes<HTMLDivElement>,
      'title'
    > {
  
    variant?: AlertVariant;
  
    title?: ReactNode;
  
    icon?: ReactNode;
  
    hideIcon?: boolean;
  
    action?: ReactNode;
  
    onDismiss?: () => void;
  
    dismissLabel?: string;
  
  }
  
  
  // ==================================================
  // 02. DEFAULT ICONS
  // ==================================================
  
  const DEFAULT_ICONS = {
    success: CircleCheck,
    warning: TriangleAlert,
    danger: CircleAlert,
    info: Info,
    neutral: Info,
  };
  
  
  // ==================================================
  // 03. ALERT COMPONENT
  // ==================================================
  
  export const Alert = forwardRef<
    HTMLDivElement,
    AlertProps
  >(function Alert(
    {
      variant = 'info',
      title,
      icon,
      hideIcon = false,
      action,
      onDismiss,
      dismissLabel = 'Đóng thông báo',
      className = '',
      children,
      role,
      ...props
    },
    ref,
  ) {
  
    const DefaultIcon = DEFAULT_ICONS[variant];
  
    const resolvedRole =
      role ??
      (variant === 'danger'
        ? 'alert'
        : 'status');
  
    return (
      <div
        {...props}
        ref={ref}
        role={resolvedRole}
        className={[
          'fc-alert',
          `fc-alert--${variant}`,
          className,
        ].filter(Boolean).join(' ')}
      >
  
        {!hideIcon && (
          <span
            className="fc-alert__icon"
            aria-hidden="true"
          >
            {icon ?? <DefaultIcon />}
          </span>
        )}
  
        <div className="fc-alert__content">
  
          {title && (
            <div className="fc-alert__title">
              {title}
            </div>
          )}
  
          {children && (
            <div className="fc-alert__description">
              {children}
            </div>
          )}
  
          {action && (
            <div className="fc-alert__action">
              {action}
            </div>
          )}
  
        </div>
  
        {onDismiss && (
          <IconButton
            variant="ghost"
            size="sm"
            icon={<X />}
            label={dismissLabel}
            onClick={onDismiss}
            className="fc-alert__dismiss"
          />
        )}
  
      </div>
    );
  });
  
  Alert.displayName = 'Alert';
  
  export default Alert;
  