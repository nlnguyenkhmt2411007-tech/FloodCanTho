/**
 * FloodCanTho UI 2.2
 * Reusable Button Component
 */

import {
    forwardRef,
    type ButtonHTMLAttributes,
    type ReactNode,
  } from 'react';
  
  import { LoaderCircle } from 'lucide-react';
  
  import '../../styles/buttons.css';
  
  
  // ==================================================
  // 01. COMPONENT TYPES
  // ==================================================
  
  export type ButtonVariant =
    | 'primary'
    | 'secondary'
    | 'outline'
    | 'ghost'
    | 'success'
    | 'danger';
  
  export type ButtonSize =
    | 'sm'
    | 'md'
    | 'lg';
  
  export interface ButtonProps
    extends ButtonHTMLAttributes<HTMLButtonElement> {
  
    variant?: ButtonVariant;
  
    size?: ButtonSize;
  
    loading?: boolean;
  
    loadingText?: string;
  
    fullWidth?: boolean;
  
    leftIcon?: ReactNode;
  
    rightIcon?: ReactNode;
  
  }
  
  
  // ==================================================
  // 02. BUTTON COMPONENT
  // ==================================================
  
  export const Button = forwardRef<
    HTMLButtonElement,
    ButtonProps
  >(function Button(
    {
      variant = 'primary',
      size = 'md',
      loading = false,
      loadingText,
      fullWidth = false,
      leftIcon,
      rightIcon,
      disabled = false,
      type = 'button',
      className = '',
      children,
      ...props
    },
    ref,
  ) {
  
    const isDisabled = disabled || loading;
  
    const classes = [
      'fc-button',
      `fc-button--${variant}`,
      `fc-button--${size}`,
      fullWidth && 'fc-button--full',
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
        disabled={isDisabled}
        aria-busy={loading || undefined}
      >
  
        {loading ? (
          <LoaderCircle
            className="fc-button__spinner"
            aria-hidden="true"
          />
        ) : leftIcon ? (
          <span
            className="fc-button__icon"
            aria-hidden="true"
          >
            {leftIcon}
          </span>
        ) : null}
  
        <span className="fc-button__label">
          {loading && loadingText
            ? loadingText
            : children}
        </span>
  
        {!loading && rightIcon && (
          <span
            className="fc-button__icon"
            aria-hidden="true"
          >
            {rightIcon}
          </span>
        )}
  
      </button>
    );
  });
  
  Button.displayName = 'Button';
  
  export default Button;
  