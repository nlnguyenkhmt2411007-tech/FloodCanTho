/**
 * FloodCanTho UI 2.2
 * Loading and Skeleton Components
 */

import {
    forwardRef,
    type HTMLAttributes,
    type ReactNode,
  } from 'react';
  
  import { LoaderCircle } from 'lucide-react';
  
  import '../../styles/feedback.css';
  
  
  // ==================================================
  // 01. SPINNER TYPES
  // ==================================================
  
  export type SpinnerSize =
    | 'xs'
    | 'sm'
    | 'md'
    | 'lg'
    | 'xl';
  
  export interface SpinnerProps
    extends HTMLAttributes<HTMLSpanElement> {
  
    size?: SpinnerSize;
  
    label?: string;
  
    decorative?: boolean;
  
  }
  
  
  // ==================================================
  // 02. SPINNER
  // ==================================================
  
  export const Spinner = forwardRef<
    HTMLSpanElement,
    SpinnerProps
  >(function Spinner(
    {
      size = 'md',
      label = 'Đang tải',
      decorative = false,
      className = '',
      ...props
    },
    ref,
  ) {
  
    return (
      <span
        {...props}
        ref={ref}
        className={[
          'fc-spinner',
          `fc-spinner--${size}`,
          className,
        ].filter(Boolean).join(' ')}
        role={decorative ? undefined : 'status'}
        aria-label={decorative ? undefined : label}
        aria-hidden={decorative || undefined}
      >
        <LoaderCircle aria-hidden="true" />
      </span>
    );
  });
  
  
  // ==================================================
  // 03. LOADING STATE
  // ==================================================
  
  export type LoadingStateVariant =
    | 'inline'
    | 'section'
    | 'page';
  
  export interface LoadingStateProps
    extends Omit<
      HTMLAttributes<HTMLDivElement>,
      'title'
    > {
  
    title?: ReactNode;
  
    description?: ReactNode;
  
    variant?: LoadingStateVariant;
  
  }
  
  export const LoadingState = forwardRef<
    HTMLDivElement,
    LoadingStateProps
  >(function LoadingState(
    {
      title = 'Đang tải dữ liệu',
      description,
      variant = 'section',
      className = '',
      ...props
    },
    ref,
  ) {
  
    return (
      <div
        {...props}
        ref={ref}
        role="status"
        aria-live="polite"
        aria-busy="true"
        className={[
          'fc-loading',
          `fc-loading--${variant}`,
          className,
        ].filter(Boolean).join(' ')}
      >
  
        <Spinner
          size={
            variant === 'inline'
              ? 'sm'
              : 'xl'
          }
          decorative
        />
  
        <div className="fc-loading__content">
  
          <p className="fc-loading__title">
            {title}
          </p>
  
          {description && (
            <p className="fc-loading__description">
              {description}
            </p>
          )}
  
        </div>
  
      </div>
    );
  });
  
  
  // ==================================================
  // 04. SKELETON TYPES
  // ==================================================
  
  export type SkeletonVariant =
    | 'text'
    | 'circle'
    | 'rectangle';
  
  export interface SkeletonProps
    extends HTMLAttributes<HTMLDivElement> {
  
    variant?: SkeletonVariant;
  
    width?: string | number;
  
    height?: string | number;
  
    animated?: boolean;
  
  }
  
  
  // ==================================================
  // 05. SKELETON
  // ==================================================
  
  export const Skeleton = forwardRef<
    HTMLDivElement,
    SkeletonProps
  >(function Skeleton(
    {
      variant = 'rectangle',
      width,
      height,
      animated = true,
      className = '',
      style,
      ...props
    },
    ref,
  ) {
  
    return (
      <div
        {...props}
        ref={ref}
        aria-hidden="true"
        className={[
          'fc-skeleton',
          `fc-skeleton--${variant}`,
          animated && 'fc-skeleton--animated',
          className,
        ].filter(Boolean).join(' ')}
        style={{
          ...style,
          ...(width !== undefined
            ? { width }
            : {}),
          ...(height !== undefined
            ? { height }
            : {}),
        }}
      />
    );
  });
  
  
  Spinner.displayName = 'Spinner';
  
  LoadingState.displayName = 'LoadingState';
  
  Skeleton.displayName = 'Skeleton';
  
  export default LoadingState;
  