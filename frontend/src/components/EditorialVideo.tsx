import type { FloodVideoResponse } from '../types/community';
import { ArrowUpRight, Film } from 'lucide-react';
export function videoEmbed(v: FloodVideoResponse): string | null {
  if (typeof v.embed_url !== 'string') return null;
  try {
    const u = new URL(v.embed_url);
    if (u.protocol !== 'https:' || u.username || u.password || u.port || u.search || u.hash || !['www.youtube.com','www.youtube-nocookie.com'].includes(u.hostname) || !/^\/embed\/[A-Za-z0-9_-]{11}$/.test(u.pathname)) return null;
    return u.href;
  } catch { return null; }
}
function safeSource(s: string) {
  try { const u = new URL(s); return u.protocol === 'https:' && !u.username && !u.password ? u.href : null; } catch { return null; }
}
export function EditorialVideo({video}: {video: FloodVideoResponse}) {
  const embed = videoEmbed(video), source = safeSource(video.source_url);
  return <div className="fc23-video">
    {embed ? <iframe src={embed} title={video.title} loading="lazy" referrerPolicy="strict-origin-when-cross-origin" allow="encrypted-media; picture-in-picture; fullscreen" allowFullScreen /> : <div className="fc23-video-unavailable"><Film size={28}/><span>Nguồn này chưa hỗ trợ phát nhúng.</span></div>}
    {source && <a href={source} target="_blank" rel="noopener noreferrer" className="fc23-source">Nguồn: {video.source_name} <ArrowUpRight size={14}/></a>}
  </div>;
}
