import { useEffect, useRef, useState } from 'react';
import { resolveMediaUrl } from '../api';
import { Link, postPath, profilePath } from './navigation';

const paths = {
  home: 'M3 10.5 12 3l9 7.5V21h-6v-6H9v6H3z',
  search: 'M21 21l-4.3-4.3M18.5 11a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0z',
  explore: 'M3 3h18v18H3zM3 11h18M11 11v10',
  reels: 'M3 8h18v13H3zM3 8l2-5h16l-2 5M8 3l2 5m5-5 2 5M10 12l5 3-5 3z',
  profile: 'M19 21v-2a5 5 0 0 0-5-5h-4a5 5 0 0 0-5 5v2m11-13a4 4 0 1 1-8 0 4 4 0 0 1 8 0z',
  message: 'M4 4h16v13H10l-6 4zM8 8h8m-8 4h6',
  heart: 'M12 21 4 13a5 5 0 0 1 7-7l1 1 1-1a5 5 0 0 1 7 7z',
  create: 'M3 3h18v18H3zM12 7v10m-5-5h10',
  bookmark: 'M6 3h12v18l-6-4-6 4z',
  more: 'M4 6h16M4 12h16M4 18h16',
  sun: 'M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10zM12 1v2m0 18v2M1 12h2m18 0h2M4 4l1.5 1.5m13 13L20 20M4 20l1.5-1.5m13-13L20 4',
  moon: 'M20.5 15.2A8.9 8.9 0 0 1 8.8 3.5 9 9 0 1 0 20.5 15.2z',
  spark: 'M12 2l2.8 7.2L22 12l-7.2 2.8L12 22l-2.8-7.2L2 12l7.2-2.8z',
  play: 'M8 4l12 8-12 8z',
  pause: 'M9 5v14m6-14v14',
  volume: 'M3 9v6h4l5 4V5L7 9zM16 8a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14',
  mute: 'M3 9v6h4l5 4V5L7 9zM16 9l6 6m0-6-6 6',
  close: 'M5 5l14 14M19 5 5 19',
  comment: 'M20 11a8 8 0 1 0-4 7l4 2-1-5a8 8 0 0 0 1-4z',
  check: 'm4 12 5 5L20 6',
  link: 'M10 7l2-2a5 5 0 0 1 7 7l-2 2m-3 3-2 2a5 5 0 0 1-7-7l2-2m2 6 6-6',
  image: 'M3 4h18v16H3zM3 16l6-6 4 4 3-3 5 5M16 8h.01',
  left: 'M14 6l-6 6 6 6',
  right: 'M10 6l6 6-6 6',
  up: 'M6 14l6-6 6 6',
  down: 'M6 10l6 6 6-6',
};

export function Icon({ name, size = 22 }) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24"
    fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]} /></svg>;
}

function localMedia(path) {
  if (!path) return '';
  const url = resolveMediaUrl(path);
  try {
    const parsed = new URL(url, window.location.origin);
    return parsed.origin === new URL(resolveMediaUrl('/static/'), window.location.origin).origin &&
      parsed.pathname.startsWith('/static/') ? parsed.href : '';
  } catch { return ''; }
}

export function Avatar({ creator = {}, size = 42, ring = false }) {
  const source = localMedia(creator.avatar_url);
  const [failure, setFailure] = useState(null);
  const words = (creator.display_name || creator.handle || '').replace(/^@/, '').split(/\s+/).filter(Boolean);
  const initials = words.slice(0, 2).map((word) => Array.from(word)[0]).join('').toUpperCase();
  return <span className={'community-avatar' + (ring ? ' community-avatar--ring' : '')}
    style={{ '--avatar-size': size + 'px', '--avatar-hue': ((Number(creator.id) || 1) * 47) % 360 }} aria-hidden="true">
    {source && failure !== source
      ? <img src={source} alt="" loading="lazy" onError={() => setFailure(source)} />
      : <span>{initials || '•'}</span>}
  </span>;
}

export function Photo({ item, eager = false }) {
  const source = localMedia(item.thumbnail_path);
  const [failure, setFailure] = useState(null);
  if (!source || failure === source) {
    return <div className="community-media-fallback" role="img" aria-label="Image unavailable">
      <Icon name="image" size={28} /><span>Image unavailable</span>
    </div>;
  }
  return <img className="community-photo" loading={eager ? 'eager' : 'lazy'} decoding="async"
    src={source} alt={item.caption || 'Photo shared by ' + (item.creator?.display_name || 'a creator')}
    onError={() => setFailure(source)} />;
}

export function Tile({ item }) {
  return <Link className="community-tile" to={postPath(item.content_slug)} overlay
    data-content-id={item.id} data-creator-id={item.creator_id ?? item.creator?.id} data-niche={item.creator?.niche}
    aria-label={'Open ' + (item.video_path ? 'video' : 'photo') + ': ' + (item.caption || item.content_slug)}>
    <Photo item={item} />
    {item.video_path && <span className="community-tile-tag"><Icon name="play" size={16} /></span>}
  </Link>;
}

function clock(value) {
  const whole = Math.floor(value || 0);
  return Math.floor(whole / 60) + ':' + String(whole % 60).padStart(2, '0');
}

export function Player({ item, inactive = false }) {
  const video = useRef(null);
  const [playing, setPlaying] = useState(false);
  const [muted, setMuted] = useState(true);
  const [duration, setDuration] = useState(0);
  const [position, setPosition] = useState(0);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const source = localMedia(item.video_path);
  useEffect(() => {
    if (inactive) video.current?.pause();
  }, [inactive]);
  async function play() {
    if (!video.current) return;
    if (!video.current.paused) {
      video.current.pause();
      return;
    }
    try {
      await video.current.play();
      setNotice('');
    } catch (reason) {
      if (reason.name !== 'AbortError') setNotice('Playback could not start. Try again.');
    }
  }
  if (!source || error) return <div className="community-video-error">
    <Photo item={item} /><p role="status">Video unavailable</p>
  </div>;
  return <div className="community-player">
    <video ref={video} src={source} poster={localMedia(item.thumbnail_path) || undefined} aria-label="Creator video"
      muted={muted} playsInline preload="metadata"
      onLoadedMetadata={(event) => setDuration(Number.isFinite(event.target.duration) ? event.target.duration : 0)}
      onTimeUpdate={(event) => setPosition(event.target.currentTime)}
      onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)}
      onEnded={() => setPlaying(false)} onError={() => setError('unavailable')} />
    {!playing && <button className="community-video-start" type="button" onClick={play} aria-label="Play video"><Icon name="play" size={27} /></button>}
    <div className="community-video-controls">
      <button type="button" onClick={play} aria-label={playing ? 'Pause video' : 'Resume video'}>
        <Icon name={playing ? 'pause' : 'play'} size={18} />
      </button>
      <input type="range" min="0" max={duration || 1} value={position} step="0.1"
        disabled={!duration} aria-label="Playback position" onChange={(event) => {
          const time = Number(event.target.value);
          if (video.current) video.current.currentTime = time;
          setPosition(time);
        }} />
      <span>{clock(position)}{duration ? ' / ' + clock(duration) : ''}</span>
      <button type="button" onClick={() => setMuted((value) => !value)} aria-label={muted ? 'Unmute video' : 'Mute video'}>
        <Icon name={muted ? 'mute' : 'volume'} size={18} />
      </button>
    </div>
    {notice && <p className="community-video-notice" role="status">{notice}</p>}
  </div>;
}

export function Identity({ creator, niche = false }) {
  return <Link to={profilePath(creator.handle)} className="community-identity">
    <Avatar creator={creator} />
    <span><strong>{creator.handle}</strong>{niche && creator.niche && <small>{creator.niche}</small>}</span>
  </Link>;
}

export function Timestamp({ value }) {
  if (!value) return null;
  const date = /^\d{4}-\d{2}-\d{2}(?:T|$)/.test(value)
    ? new Date(value.slice(0, 10) + 'T00:00:00Z') : new Date(value);
  if (!Number.isFinite(date.getTime())) return null;
  return <time dateTime={value} title={value}>{date.toLocaleDateString(undefined, {
    month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC',
  })}</time>;
}

export function Caption({ text }) {
  return (text || '').split(/(#[\p{L}\p{N}_]+)/u).map((part, index) => part.startsWith('#')
    ? <span className="community-hashtag" key={index}>{part}</span> : part);
}

export function CopyLink({ item }) {
  const [status, setStatus] = useState('');
  const url = new URL(postPath(item.content_slug), window.location.origin).href;
  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
      setStatus('Link copied.');
    } catch {
      setStatus('Copy the link below.');
    }
  }
  return <span className="community-copy">
    <button type="button" className="community-icon-button" onClick={copy} aria-label="Copy post link"><Icon name="link" size={21} /></button>
    {status && <span role="status" className="community-copy-status">{status}
      {status !== 'Link copied.' && <input aria-label="Post link" readOnly value={url} onFocus={(event) => event.currentTarget.select()} />}</span>}
  </span>;
}

export function formatCount(value) {
  return Number(value || 0).toLocaleString();
}
