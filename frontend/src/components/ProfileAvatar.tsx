import { useRef, useState } from 'react';
import { Camera, Trash2, Check } from 'lucide-react';
import { useAuth } from '../hooks/useAuth';
import { getApiErrorMessage } from '../utils/apiErrors';
import './ProfileAvatar.css';

type AvatarUser = {full_name: string; avatar_url?: string | null};
const PREFIX = 'data:image/jpeg;base64,';
const LIMIT = 8192;
function safePhoto(value?: string | null): string | undefined {
  if (!value) return undefined;
  if (value.length <= 10947 && /^data:image\/jpeg;base64,[A-Za-z0-9+/]+={0,2}$/.test(value)) return value;
  try {
    const u = new URL(value);
    if (u.protocol === 'https:' && !u.username && !u.password && !u.port && (u.hostname === 'googleusercontent.com' || u.hostname.endsWith('.googleusercontent.com'))) return u.href;
  } catch { /* default initials */ }
  return undefined;
}
export function ProfileAvatar({user,small=false,preview}:{user?: AvatarUser | null;small?:boolean;preview?:string|null}) {
  const src = safePhoto(preview === undefined ? user?.avatar_url : preview);
  const [failed,setFailed] = useState<string>();
  const initial = user?.full_name.trim().slice(0,1).toUpperCase() || '?';
  return <span className={'fc30-avatar fc-avatar-photo'+(small?' fc-avatar-small':'')} aria-hidden="true">{src && failed!==src ? <img src={src} alt="" referrerPolicy="no-referrer" onError={()=>setFailed(src)}/> : initial}</span>;
}
async function preparePhoto(file:File):Promise<string> {
  if (!['image/jpeg','image/png','image/webp'].includes(file.type) || file.size>5*1024*1024 || file.size===0) throw new Error('Chọn ảnh JPG, PNG hoặc WebP tối đa 5 MB.');
  const url=URL.createObjectURL(file);
  try {
    const image=new window.Image();
    await new Promise<void>((resolve,reject)=>{image.onload=()=>resolve();image.onerror=()=>reject(new Error('Không đọc được ảnh.'));image.src=url;});
    const w=image.naturalWidth,h=image.naturalHeight;
    if(!w||!h||w*h>24_000_000) throw new Error('Ảnh quá lớn về kích thước. Hãy chọn ảnh nhỏ hơn.');
    const canvas=document.createElement('canvas');canvas.width=192;canvas.height=192;
    const ctx=canvas.getContext('2d');if(!ctx)throw new Error('Không thể xử lý ảnh trên trình duyệt này.');
    ctx.fillStyle='#fff';ctx.fillRect(0,0,192,192);const side=Math.min(w,h);ctx.drawImage(image,(w-side)/2,(h-side)/2,side,side,0,0,192,192);
    for(const q of [.85,.75,.65,.55,.45,.35,.25,.15]) {
      const result=canvas.toDataURL('image/jpeg',q);
      if(result.startsWith(PREFIX)&& Math.floor(result.slice(PREFIX.length).length*3/4)<=LIMIT)return result;
    }
    throw new Error('Không thể nén ảnh. Hãy thử ảnh khác.');
  } finally {URL.revokeObjectURL(url);}
}
export function AvatarEditor(){
  const auth=useAuth();const input=useRef<HTMLInputElement>(null);const lock=useRef(false);
  const [preview,setPreview]=useState<string>();const [busy,setBusy]=useState(false);const [error,setError]=useState('');const [message,setMessage]=useState('');
  const user=auth.user;
  async function select(file?:File){if(!file||lock.current)return;lock.current=true;setBusy(true);setError('');setMessage('');setPreview(undefined);try{setPreview(await preparePhoto(file));}catch(e){setError(e instanceof Error?e.message:'Không đọc được ảnh.');}finally{lock.current=false;setBusy(false);}}
  async function save(data:string|null){if(!user||lock.current||auth.isBusy)return;lock.current=true;setBusy(true);setError('');setMessage('');try{await auth.updateProfile({full_name:user.full_name,avatar_data:data});setPreview(undefined);setMessage(data?'Đã lưu ảnh đại diện.':'Đã xóa ảnh đại diện.');}catch(e){setError(getApiErrorMessage(e));}finally{lock.current=false;setBusy(false);}}
  if(!user)return null;
  const disabled=busy||auth.isBusy;
  return <div className="fc-avatar-editor"><div className="fc-avatar-editor-top"><ProfileAvatar user={user} preview={preview}/><div><strong>Ảnh đại diện</strong><p>JPG, PNG hoặc WebP · tối đa 5 MB. Ảnh được cắt vuông và thu nhỏ tự động.</p></div></div><input ref={input} type="file" hidden accept="image/jpeg,image/png,image/webp" onChange={e=>{const file=e.currentTarget.files?.[0];e.currentTarget.value='';void select(file);}}/><div className="fc-avatar-actions"><button className="fc30-secondary" type="button" disabled={disabled} onClick={()=>input.current?.click()}><Camera size={17}/> Chọn ảnh</button>{preview&&<><button className="fc30-primary" type="button" disabled={disabled} onClick={()=>void save(preview)}><Check size={17}/> Lưu ảnh</button><button className="fc30-secondary" type="button" disabled={disabled} onClick={()=>setPreview(undefined)}>Hủy</button></>}{!preview&&user.avatar_url&&<button className="fc30-secondary" type="button" disabled={disabled} onClick={()=>void save(null)}><Trash2 size={16}/> Xóa ảnh</button>}</div>{busy&&<p role="status">Đang xử lý ảnh…</p>}{error&&<p className="fc30-feedback error" role="alert">{error}</p>}{message&&<p className="fc30-feedback" role="status">{message}</p>}</div>;
}
