'use client';
import {useEffect, useRef} from 'react';

const built = process.env.NEXT_PUBLIC_BUILD || 'dev';

// A tab left open across a deploy keeps running the old app against the new API, which shows
// replies wrongly. Reload into the new version, but never while a reply is pending or text is typed.
export function useFreshBuild(busy: boolean) {
 const busyNow = useRef(busy);
 useEffect(() => { busyNow.current = busy; }, [busy]);

 useEffect(() => {
  if (built === 'dev') return;
  let stale = false;
  const idle = () => !busyNow.current && !(document.getElementById('message') as HTMLTextAreaElement | null)?.value;
  const check = async () => {
   if (!stale) {
    try {
     const {build} = await (await fetch('/version', {cache: 'no-store'})).json();
     stale = !!build && build !== 'dev' && build !== built;
    } catch { return; }
   }
   if (stale && idle()) window.location.reload();
  };
  const onVisible = () => { if (document.visibilityState === 'visible') void check(); };
  document.addEventListener('visibilitychange', onVisible);
  const timer = setInterval(check, 60000);
  void check();
  return () => { document.removeEventListener('visibilitychange', onVisible); clearInterval(timer); };
 }, []);
}
