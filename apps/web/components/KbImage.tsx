'use client';
import {useEffect, useState} from 'react';
import {apiBlob} from '@/lib/api';

// TechSpot screenshots are only served to signed-in users, so they're fetched with the account
// token. Each one is fetched once per page load and shared by every message that shows it.
const pending = new Map<string, Promise<string>>();
const loaded = new Map<string, string>();
const key = (id: string, version?: string) => `${version ?? ''}/${id}`;

function load(id: string, version?: string) {
 const k = key(id, version);
 let request = pending.get(k);
 if (!request) {
  const query = version ? `?version=${encodeURIComponent(version)}` : '';
  request = apiBlob(`/api/kb-images/${encodeURIComponent(id)}${query}`).then(blob => {
   const url = URL.createObjectURL(blob);
   loaded.set(k, url);
   return url;
  });
  request.catch(() => pending.delete(k));
  pending.set(k, request);
 }
 return request;
}

export function prefetchImages(ids: string[] | undefined, version?: string) {
 ids?.forEach(id => { load(id, version).catch(() => {}); });
}

// Shown at most 420 × 240 until enlarged; the box is sized up front so nothing jumps when it loads.
function fit([width, height]: number[]) {
 const scale = Math.min(1, 420 / width, 240 / height);
 return {width: Math.round(width * scale), aspectRatio: `${width} / ${height}`};
}

export function KbImage({id, version, alt, size}: {id: string; version?: string; alt: string; size?: number[]}) {
 const [url, setUrl] = useState(() => loaded.get(key(id, version)) ?? '');
 const [failed, setFailed] = useState(false);
 const [open, setOpen] = useState(false);

 useEffect(() => {
  let live = true;
  load(id, version).then(u => { if (live) setUrl(u); }).catch(() => { if (live) setFailed(true); });
  return () => { live = false; };
 }, [id, version]);

 if (failed) return null;
 const box = size ? fit(size) : undefined;
 if (!url) return <span className="shot loading" style={box} aria-hidden="true"/>;
 return <button type="button" className={`shot${open ? ' open' : ''}`} aria-expanded={open} onClick={() => setOpen(o => !o)}>
  {/* eslint-disable-next-line @next/next/no-img-element -- a local object URL, not an optimizable asset */}
  <img src={url} alt={alt} width={size?.[0]} height={size?.[1]} style={open ? undefined : box}/>
  <span className="sr-only">{open ? 'Shrink screenshot' : 'Enlarge screenshot'}</span>
 </button>;
}
