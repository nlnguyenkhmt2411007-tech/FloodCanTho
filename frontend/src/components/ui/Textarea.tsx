/**
 * FloodCanTho UI 2.2
 * Reusable Textarea Component
 */

import {
    forwardRef,
    useId,
    useState,
    type TextareaHTMLAttributes,
  } from 'react';
  
  import { CircleAlert } from 'lucide-react';
  
  import '../../styles/forms.css';
  
  
  // ==================================================
  // 01. COMPONENT TYPES
  // ==================================================
  
  export interface TextareaProps
    extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  
    label?: string;
  
    hint?: string;
  
    error?: string;
  
    fullWidth?: boolean;
  
    showCount?: boolean;
  
    resize?: 'none' | 'vertical' | 'both';
  
  }
  
  
  // ==================================================
  // 02. TEXTAREA COMPONENT
  // ==================================================
  
  export const Textarea = forwardRef<
    HTMLTextAreaElement,
    TextareaProps
  >(function Textarea(
    {
      id,
      label,
      hint,
      error,
      fullWidth = true,
      showCount = false,
      resize = 'vertical',
      rows = 4,
      maxLength,
      value,
      defaultValue,
      onChange,
      required = false,
      disabled = false,
      readOnly = false,
      className = '',
      'aria-describedby': externalDescription,
      'aria-invalid': externalInvalid,
      ...props
    },
    ref,
  ) {
  
    const generatedId = useId();
  
    const textareaId =
      id ?? `fc-textarea-${generatedId}`;
  
    const hintId = `${textareaId}-hint`;
  
    const errorId = `${textareaId}-error`;
  
    const countId = `${textareaId}-count`;
  
    const [internalValue, setInternalValue] =
      useState(String(defaultValue ?? ''));
  
    const currentValue =
      value !== undefined
        ? String(value)
        : internalValue;
  
    const count = currentValue.length;
  
    const describedBy = [
      externalDescription,
      hint && hintId,
      error && errorId,
      showCount && countId,
    ]
      .filter(Boolean)
      .join(' ') || undefined;
  
    const classes = [
      'fc-textarea',
      `fc-textarea--${resize}`,
      error && 'fc-textarea--error',
      disabled && 'fc-textarea--disabled',
      readOnly && 'fc-textarea--readonly',
      className,
    ]
      .filter(Boolean)
      .join(' ');
  
    return (
      <div
        className={[
          'fc-field',
          fullWidth && 'fc-field--full',
        ].filter(Boolean).join(' ')}
      >
  
        {label && (
          <label
            htmlFor={textareaId}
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
  
        <textarea
          {...props}
          id={textareaId}
          ref={ref}
          className={classes}
          rows={rows}
          maxLength={maxLength}
          value={currentValue}
          required={required}
          disabled={disabled}
          readOnly={readOnly}
          aria-invalid={
            error ? true : externalInvalid
          }
          aria-describedby={describedBy}
          onChange={(event) => {
  
            setInternalValue(
              event.currentTarget.value
            );
  
            onChange?.(event);
  
          }}
        />
  
        {(hint || showCount) && (
          <div className="fc-field__footer">
  
            {hint && (
              <p
                id={hintId}
                className="fc-field__hint"
              >
                {hint}
              </p>
            )}
  
            {showCount && (
              <span
                id={countId}
                className={[
                  'fc-field__count',
                  maxLength !== undefined &&
                    count > maxLength &&
                    'fc-field__count--error',
                ].filter(Boolean).join(' ')}
              >
                {count}
                {maxLength !== undefined
                  ? `/${maxLength}`
                  : ' ký tự'}
              </span>
            )}
  
          </div>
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
  
  Textarea.displayName = 'Textarea';
  
  export default Textarea;
  