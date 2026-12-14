/**
 * FloodCanTho UI 2.2
 * Reusable Card Components
 */

import {
    forwardRef,
    type HTMLAttributes,
    type ReactNode,
  } from 'react';
  
  import '../../styles/cards.css';
  
  
  // ==================================================
  // 01. CARD TYPES
  // ==================================================
  
  export type CardVariant =
    | 'default'
    | 'outlined'
    | 'elevated'
    | 'muted';
  
  export type CardPadding =
    | 'none'
    | 'sm'
    | 'md'
    | 'lg';
  
  export interface CardProps
    extends HTMLAttributes<HTMLDivElement> {
  
    variant?: CardVariant;
  
    padding?: CardPadding;
  
  }
  
  
  // ==================================================
  // 02. CARD CONTAINER
  // ==================================================
  
  export const Card = forwardRef<
    HTMLDivElement,
    CardProps
  >(function Card(
    {
      variant = 'default',
      padding = 'md',
      className = '',
      children,
      ...props
    },
    ref,
  ) {
  
    const classes = [
      'fc-card',
      `fc-card--${variant}`,
      `fc-card--padding-${padding}`,
      className,
    ]
      .filter(Boolean)
      .join(' ');
  
    return (
      <div
        {...props}
        ref={ref}
        className={classes}
      >
        {children}
      </div>
    );
  });
  
  
  // ==================================================
  // 03. CARD HEADER
  // ==================================================
  
  export interface CardHeaderProps
    extends HTMLAttributes<HTMLDivElement> {
  
    icon?: ReactNode;
  
    action?: ReactNode;
  
    divider?: boolean;
  
  }
  
  export const CardHeader = forwardRef<
    HTMLDivElement,
    CardHeaderProps
  >(function CardHeader(
    {
      icon,
      action,
      divider = false,
      className = '',
      children,
      ...props
    },
    ref,
  ) {
  
    return (
      <div
        {...props}
        ref={ref}
        className={[
          'fc-card__header',
          divider && 'fc-card__header--divider',
          className,
        ].filter(Boolean).join(' ')}
      >
  
        {icon && (
          <div
            className="fc-card__icon"
            aria-hidden="true"
          >
            {icon}
          </div>
        )}
  
        <div className="fc-card__heading">
          {children}
        </div>
  
        {action && (
          <div className="fc-card__action">
            {action}
          </div>
        )}
  
      </div>
    );
  });
  
  
  // ==================================================
  // 04. CARD TITLE
  // ==================================================
  
  export interface CardTitleProps
    extends HTMLAttributes<HTMLHeadingElement> {
  
    as?: 'h2' | 'h3' | 'h4';
  
  }
  
  export const CardTitle = forwardRef<
    HTMLHeadingElement,
    CardTitleProps
  >(function CardTitle(
    {
      as: Heading = 'h3',
      className = '',
      children,
      ...props
    },
    ref,
  ) {
  
    return (
      <Heading
        {...props}
        ref={ref}
        className={
          `fc-card__title ${className}`.trim()
        }
      >
        {children}
      </Heading>
    );
  });
  
  
  // ==================================================
  // 05. CARD DESCRIPTION
  // ==================================================
  
  export const CardDescription = forwardRef<
    HTMLParagraphElement,
    HTMLAttributes<HTMLParagraphElement>
  >(function CardDescription(
    {
      className = '',
      children,
      ...props
    },
    ref,
  ) {
  
    return (
      <p
        {...props}
        ref={ref}
        className={
          `fc-card__description ${className}`.trim()
        }
      >
        {children}
      </p>
    );
  });
  
  
  // ==================================================
  // 06. CARD CONTENT
  // ==================================================
  
  export const CardContent = forwardRef<
    HTMLDivElement,
    HTMLAttributes<HTMLDivElement>
  >(function CardContent(
    {
      className = '',
      children,
      ...props
    },
    ref,
  ) {
  
    return (
      <div
        {...props}
        ref={ref}
        className={
          `fc-card__content ${className}`.trim()
        }
      >
        {children}
      </div>
    );
  });
  
  
  // ==================================================
  // 07. CARD FOOTER
  // ==================================================
  
  export interface CardFooterProps
    extends HTMLAttributes<HTMLDivElement> {
  
    divider?: boolean;
  
  }
  
  export const CardFooter = forwardRef<
    HTMLDivElement,
    CardFooterProps
  >(function CardFooter(
    {
      divider = true,
      className = '',
      children,
      ...props
    },
    ref,
  ) {
  
    return (
      <div
        {...props}
        ref={ref}
        className={[
          'fc-card__footer',
          divider && 'fc-card__footer--divider',
          className,
        ].filter(Boolean).join(' ')}
      >
        {children}
      </div>
    );
  });
  
  
  Card.displayName = 'Card';
  
  CardHeader.displayName = 'CardHeader';
  
  CardTitle.displayName = 'CardTitle';
  
  CardDescription.displayName = 'CardDescription';
  
  CardContent.displayName = 'CardContent';
  
  CardFooter.displayName = 'CardFooter';
  
  export default Card;
  