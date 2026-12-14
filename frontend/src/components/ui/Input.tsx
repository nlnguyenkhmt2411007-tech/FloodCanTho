/**
 * FloodCanTho UI 2.2
 * Reusable Input Component
 */

import {
    forwardRef,
    useId,
    type InputHTMLAttributes,
    type ReactNode,
  } from 'react';
  
  import { CircleAlert } from 'lucide-react';
  
  import '../../styles/forms.css';
  
  
  // ==================================================
  // 01. COMPONENT TYPES
  // ==================================================
  
  export interface InputProps
    extends InputHTMLAttributes<HTMLInputElement> {
  
    label?: string;
  
    hint?: string;
  
    error?: string;
  
    leftIcon?: ReactNode;
  
    rightElement?: ReactNode;
  
    fullWidth?: boolean;
  
  }
  
  
  // ==================================================
  // 02. INPUT COMPONENT
  // ==================================================
  
  export const Input = forwardRef<
    HTMLInputElement,
    InputProps
  >(function Input(
    {
      id,
      label,
      hint,
      error,
      leftIcon,
      rightElement,
      fullWidth = true,
      required = false,
      disabled = false,
      readOnly = false,
      className = '',
      type = 'text',
      'aria-describedby': externalDescription,
      'aria-invalid': externalInvalid,
      ...props
    },
    ref,
  ) {
  
    const generatedId = useId();
  
    const inputId = id ?? `fc-input-${generatedId}`;
  
    const hintId = `${inputId}-hint`;
  
    const errorId = `${inputId}-error`;
  
    const describedBy = [
      externalDescription,
      hint && hintId,
      error && errorId,
    ]
      .filter(Boolean)
      .join(' ') || undefined;
  
    const wrapperClasses = [
      'fc-field',
      fullWidth && 'fc-field--full',
    ]
      .filter(Boolean)
      .join(' ');
  
    const inputClasses = [
      'fc-input-wrapper',
      error && 'fc-input-wrapper--error',
      disabled && 'fc-input-wrapper--disabled',
      readOnly && 'fc-input-wrapper--readonly',
    ]
      .filter(Boolean)
      .join(' ');
  
    return (
      <div className={wrapperClasses}>
  
        {label && (
          <label
            htmlFor={inputId}
            className="fc-field__label"
          >
            {label}
  
            {required && (
              <span
                className="fc-field__required"
                aria-hidden="true"
              >
                {' *'}
              </span>
            )}
          </label>
        )}
  
        <div className={inputClasses}>
  
          {leftIcon && (
            <span
              className="fc-input__icon"
              aria-hidden="true"
            >
              {leftIcon}
            </span>
          )}
  
          <input
            {...props}
            id={inputId}
            ref={ref}
            type={type}
            className={
              `fc-input ${className}`.trim()
            }
            required={required}
            disabled={disabled}
            readOnly={readOnly}
            aria-invalid={
              error ? true : externalInvalid
            }
            aria-describedby={describedBy}
          />
  
          {rightElement && (
            <div className="fc-input__right">
              {rightElement}
            </div>
          )}
  
        </div>
  
        {hint && (
          <p
            id={hintId}
            className="fc-field__hint"
          >
            {hint}
          </p>
        )}
  
        {error && (
          <p
            id={errorId}
            className="fc-field__error"
            role="alert"
          >
            <CircleAlert aria-hidden="true" />
            <span>{error}</span>
          </p>
        )}
  
      </div>
    );
  });
  
  Input.displayName = 'Input';
  
  export default Input;
  