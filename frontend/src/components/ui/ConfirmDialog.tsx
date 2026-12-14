/**
 * FloodCanTho UI 2.2
 * Confirmation Dialog Component
 */

import {
    useEffect,
    useRef,
    useState,
    type ReactNode,
  } from 'react';
  
  import {
    CircleHelp,
    CircleCheck,
    TriangleAlert,
    ShieldAlert,
  } from 'lucide-react';
  
  import { Modal } from './Modal';
  import { Button } from './Button';
  import { Textarea } from './Textarea';
  import { Alert } from './Alert';
  
  
  // ==================================================
  // 01. CONFIRMATION TYPES
  // ==================================================
  
  export type ConfirmVariant =
    | 'primary'
    | 'success'
    | 'warning'
    | 'danger';
  
  export interface ConfirmReasonConfig {
  
    label?: string;
  
    placeholder?: string;
  
    required?: boolean;
  
    minLength?: number;
  
    maxLength?: number;
  
  }
  
  export interface ConfirmDialogProps {
  
    open: boolean;
  
    onClose: () => void;
  
    onConfirm: (
      reason: string,
    ) => void | Promise<void>;
  
    title: ReactNode;
  
    description?: ReactNode;
  
    children?: ReactNode;
  
    confirmText?: string;
  
    cancelText?: string;
  
    loadingText?: string;
  
    variant?: ConfirmVariant;
  
    reason?: ConfirmReasonConfig;
  
    busy?: boolean;
  
    error?: string;
  
  }
  
  
  // ==================================================
  // 02. VARIANT CONFIGURATION
  // ==================================================
  
  const VARIANTS = {
  
    primary: {
      icon: CircleHelp,
      button: 'primary',
    },
  
    success: {
      icon: CircleCheck,
      button: 'success',
    },
  
    warning: {
      icon: TriangleAlert,
      button: 'primary',
    },
  
    danger: {
      icon: ShieldAlert,
      button: 'danger',
    },
  
  } as const;
  
  
  // ==================================================
  // 03. CONFIRMATION COMPONENT
  // ==================================================
  
  export function ConfirmDialog({
    open,
    onClose,
    onConfirm,
    title,
    description,
    children,
    confirmText = 'Xác nhận',
    cancelText = 'Hủy bỏ',
    loadingText = 'Đang xử lý...',
    variant = 'primary',
    reason,
    busy = false,
    error,
  }: ConfirmDialogProps) {
  
    const [reasonValue, setReasonValue] =
      useState('');
  
    const [reasonError, setReasonError] =
      useState('');
  
    const [internalError, setInternalError] =
      useState('');
  
    const [submitting, setSubmitting] =
      useState(false);
  
    const submissionLock = useRef(false);
  
    const reasonRef =
      useRef<HTMLTextAreaElement>(null);
  
    const isBusy = busy || submitting;
  
    const config = VARIANTS[variant];
  
    const Icon = config.icon;
  
    const minLength =
      reason?.minLength ?? 5;
  
    const maxLength =
      reason?.maxLength ?? 500;
  
  
    // Reset form state when the dialog is closed.
  
    useEffect(() => {
  
      if (!open) {
  
        setReasonValue('');
        setReasonError('');
        setInternalError('');
  
      }
  
    }, [open]);
  
  
    // ==================================================
    // 04. CONFIRMATION HANDLER
    // ==================================================
  
    const handleConfirm = async () => {
  
      if (
        isBusy ||
        submissionLock.current
      ) {
        return;
      }
  
      setInternalError('');
      setReasonError('');
  
      const normalizedReason = reason
        ? reasonValue.trim().replace(/\s+/g, ' ')
        : '';
  
      if (reason) {
  
        if (
          reason.required &&
          !normalizedReason
        ) {
  
          setReasonError(
            'Vui lòng nhập lý do thực hiện thao tác.'
          );
  
          reasonRef.current?.focus();
  
          return;
        }
  
        if (
          normalizedReason &&
          normalizedReason.length < minLength
        ) {
  
          setReasonError(
            `Lý do phải có ít nhất ${minLength} ký tự.`
          );
  
          reasonRef.current?.focus();
  
          return;
        }
  
        if (
          normalizedReason.length > maxLength
        ) {
  
          setReasonError(
            `Lý do không được vượt quá ${maxLength} ký tự.`
          );
  
          reasonRef.current?.focus();
  
          return;
        }
  
        if (
          /[\u0000-\u001f\u007f]/.test(
            normalizedReason
          )
        ) {
  
          setReasonError(
            'Lý do chứa ký tự không hợp lệ.'
          );
  
          reasonRef.current?.focus();
  
          return;
        }
  
      }
  
      submissionLock.current = true;
  
      setSubmitting(true);
  
      try {
  
        await onConfirm(normalizedReason);
  
      } catch {
  
        setInternalError(
          'Không thể hoàn tất thao tác. Vui lòng kiểm tra và thử lại.'
        );
  
      } finally {
  
        submissionLock.current = false;
  
        setSubmitting(false);
  
      }
  
    };
  
  
    // ==================================================
    // 05. RENDER
    // ==================================================
  
    return (
  
      <Modal
        open={open}
        onClose={onClose}
        title={title}
        description={description}
        size="md"
        busy={isBusy}
        closeOnBackdrop={false}
        closeOnEscape={!isBusy}
        icon={
          <span
            className={
              `fc-confirm-icon fc-confirm-icon--${variant}`
            }
          >
            <Icon />
          </span>
        }
        footer={
  
          <>
  
            <Button
              variant="outline"
              disabled={isBusy}
              onClick={onClose}
            >
              {cancelText}
            </Button>
  
            <Button
              variant={config.button}
              loading={isBusy}
              loadingText={loadingText}
              onClick={handleConfirm}
            >
              {confirmText}
            </Button>
  
          </>
  
        }
      >
  
        <div className="fc-confirm__content">
  
          {children}
  
          {reason && (
            <Textarea
              ref={reasonRef}
              label={
                reason.label ??
                'Lý do thực hiện thao tác'
              }
              placeholder={
                reason.placeholder ??
                'Nhập lý do...'
              }
              hint={
                `Tối thiểu ${minLength} ký tự nếu nhập lý do.`
              }
              required={reason.required}
              disabled={isBusy}
              rows={4}
              resize="vertical"
              maxLength={maxLength}
              showCount
              value={reasonValue}
              error={reasonError}
              onChange={(event) => {
  
                setReasonValue(
                  event.currentTarget.value
                );
  
                setReasonError('');
  
              }}
            />
          )}
  
          {(error || internalError) && (
            <Alert
              variant="danger"
              title="Thao tác chưa hoàn tất"
            >
              {error || internalError}
            </Alert>
          )}
  
        </div>
  
      </Modal>
  
    );
  }
  
  export default ConfirmDialog;
  