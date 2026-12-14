/**
 * FloodCanTho UI 2.2
 * Native Accessible Modal Component
 */

import {
    useEffect,
    useId,
    useRef,
    type ReactNode,
  } from 'react';
  
  import { createPortal } from 'react-dom';
  import { X } from 'lucide-react';
  
  import { IconButton } from './IconButton';
  
  import '../../styles/modal.css';
  
  
  // ==================================================
  // 01. MODAL TYPES
  // ==================================================
  
  export type ModalSize =
    | 'sm'
    | 'md'
    | 'lg'
    | 'xl';
  
  export interface ModalProps {
    open: boolean;
    onClose: () => void;
  
    title: ReactNode;
    description?: ReactNode;
    icon?: ReactNode;
  
    children?: ReactNode;
    footer?: ReactNode;
  
    size?: ModalSize;
    busy?: boolean;
  
    closeOnEscape?: boolean;
    closeOnBackdrop?: boolean;
    showCloseButton?: boolean;
  
    className?: string;
  }
  
  
  // ==================================================
  // 02. MODAL COMPONENT
  // ==================================================
  
  export function Modal({
    open,
    onClose,
    title,
    description,
    icon,
    children,
    footer,
    size = 'md',
    busy = false,
    closeOnEscape = true,
    closeOnBackdrop = false,
    showCloseButton = true,
    className = '',
  }: ModalProps) {
  
    const dialogRef =
      useRef<HTMLDialogElement>(null);
  
    const initialFocusRef =
      useRef<HTMLHeadingElement>(null);
  
    const generatedId = useId();
  
    const titleId =
      `fc-modal-${generatedId}-title`;
  
    const descriptionId =
      `fc-modal-${generatedId}-description`;
  
  
    // Synchronize the native dialog with React state.
  
    useEffect(() => {
  
      const dialog = dialogRef.current;
  
      if (!dialog || !open) return;
  
      const previousFocus =
        document.activeElement instanceof HTMLElement
          ? document.activeElement
          : null;
  
      if (!dialog.open) {
        dialog.showModal();
      }
  
      initialFocusRef.current?.focus({
        preventScroll: true,
      });
  
      return () => {
  
        if (dialog.open) {
          dialog.close();
        }
  
        if (previousFocus?.isConnected) {
          previousFocus.focus({
            preventScroll: true,
          });
        }
  
      };
  
    }, [open]);
  
  
    if (!open || typeof document === 'undefined') {
      return null;
    }
  
  
    const requestClose = () => {
  
      if (busy) return;
  
      onClose();
  
    };
  
  
    return createPortal(
  
      <dialog
        ref={dialogRef}
        className={[
          'fc-modal',
          `fc-modal--${size}`,
          className,
        ].filter(Boolean).join(' ')}
        aria-labelledby={titleId}
        aria-describedby={
          description ? descriptionId : undefined
        }
        aria-modal="true"
        aria-busy={busy || undefined}
        onCancel={(event) => {
  
          event.preventDefault();
  
          if (closeOnEscape && !busy) {
            requestClose();
          }
  
        }}
        onClick={(event) => {
  
          if (
            closeOnBackdrop &&
            !busy &&
            event.target === event.currentTarget
          ) {
            requestClose();
          }
  
        }}
      >
  
        <div className="fc-modal__panel">
  
          <header className="fc-modal__header">
  
            {icon && (
              <div
                className="fc-modal__icon"
                aria-hidden="true"
              >
                {icon}
              </div>
            )}
  
            <div className="fc-modal__heading">
  
              <h2
                id={titleId}
                ref={initialFocusRef}
                tabIndex={-1}
                className="fc-modal__title"
              >
                {title}
              </h2>
  
              {description && (
                <div
                  id={descriptionId}
                  className="fc-modal__description"
                >
                  {description}
                </div>
              )}
  
            </div>
  
            {showCloseButton && (
              <IconButton
                icon={<X />}
                label="Đóng hộp thoại"
                size="sm"
                variant="ghost"
                disabled={busy}
                onClick={requestClose}
              />
            )}
  
          </header>
  
          {children != null && (
            <div className="fc-modal__body">
              {children}
            </div>
          )}
  
          {footer != null && (
            <footer className="fc-modal__footer">
              {footer}
            </footer>
          )}
  
        </div>
  
      </dialog>,
  
      document.body,
  
    );
  }
  
  export default Modal;
  