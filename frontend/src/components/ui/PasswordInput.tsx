/**
 * FloodCanTho UI 2.2
 * Password Input Component
 */

import {
    forwardRef,
    useState,
  } from 'react';
  
  import {
    Eye,
    EyeOff,
    LockKeyhole,
  } from 'lucide-react';
  
  import {
    Input,
    type InputProps,
  } from './Input';
  
  import { IconButton } from './IconButton';
  
  
  // ==================================================
  // 01. COMPONENT TYPES
  // ==================================================
  
  export interface PasswordInputProps
    extends Omit<
      InputProps,
      'type' | 'rightElement'
    > {}
  
  
  // ==================================================
  // 02. PASSWORD INPUT COMPONENT
  // ==================================================
  
  export const PasswordInput = forwardRef<
    HTMLInputElement,
    PasswordInputProps
  >(function PasswordInput(
    {
      leftIcon,
      disabled = false,
      readOnly = false,
      autoComplete = 'current-password',
      ...props
    },
    ref,
  ) {
  
    const [visible, setVisible] = useState(false);
  
    return (
      <Input
        {...props}
        ref={ref}
        type={visible ? 'text' : 'password'}
        disabled={disabled}
        readOnly={readOnly}
        autoComplete={autoComplete}
        leftIcon={
          leftIcon ?? <LockKeyhole />
        }
        rightElement={
          <IconButton
            type="button"
            variant="ghost"
            size="sm"
            disabled={disabled}
            icon={
              visible
                ? <EyeOff />
                : <Eye />
            }
            label={
              visible
                ? 'Ẩn mật khẩu'
                : 'Hiện mật khẩu'
            }
            aria-pressed={visible}
            onClick={() => {
              setVisible((value) => !value);
            }}
          />
        }
      />
    );
  });
  
  PasswordInput.displayName = 'PasswordInput';
  
  export default PasswordInput;
  