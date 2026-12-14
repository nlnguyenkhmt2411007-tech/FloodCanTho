/**
 * FloodCanTho UI 2.2
 * Accessible Icon Button Component
 */

import {
    forwardRef,
    type ButtonHTMLAttributes,
    type ReactNode,
  } from 'react';
  
  import { LoaderCircle } from 'lucide-react';
  
  import type {
    ButtonVariant,
    ButtonSize,
  } from './Button';
  
  import '../../styles/buttons.css';
  
  
  // ==================================================
  // 01. COMPONENT TYPES
  // ==================================================
  
  export interface IconButtonProps
    extends Omit<
      ButtonHTMLAttributes<HTMLButtonElement>,
      'children' | 'aria-label'
    > {
  
    icon: ReactNode;
  
    label: string;
  
    variant?: ButtonVariant;
  
    size?: ButtonSize;
  
    loading?: boolean;
  
  }
  
  
  // ==================================================
  // 02. ICON BUTTON COMPONENT
  // ==================================================
  
  export const IconButton = forwardRef<
    HTMLButtonElement,
    IconButtonProps
  >(function IconButton(
    {
      icon,
      label,
      variant = 'ghost',
      size = 'md',
      loading = false,
      disabled = false,
      type = 'button',
      className = '',
      title,
      ...props
    },
    ref,
  ) {
  
    const classes = [
      'fc-button',
      'fc-icon-button',
      `fc-button--${variant}`,
      `fc-button--${size}`,
      loading && 'fc-button--loading',
      className,
    ]
      .filter(Boolean)
      .join(' ');
  
    return (
      <button
        {...props}
        ref={ref}
        type={type}
        className={classes}
        disabled={disabled || loading}
        aria-label={label}
        aria-busy={loading || undefined}
        title={title ?? label}
      >
  
        {loading ? (
          <LoaderCircle
            className="fc-button__spinner"
            aria-hidden="true"
          />
        ) : (
          <span
            className="fc-button__icon"
            aria-hidden="true"
          >
            {icon}
          </span>
        )}
  
      </button>
    );
  });
  
  IconButton.displayName = 'IconButton';
  
  export default IconButton;
  