'use client';
import {useEffect, useLayoutEffect, useRef} from 'react';
import {MicIcon, SendIcon} from '@/components/Icons';
import {useDictation, useShortcutLabel} from '@/lib/useDictation';

type Props = {text: string; busy: boolean; onChange: (text: string) => void; onSend: (text: string) => void};

export function Composer({text, busy, onChange, onSend}: Props) {
 const field = useRef<HTMLTextAreaElement>(null);
 const dictation = useDictation(text, onChange);
 const shortcut = useShortcutLabel();
 const {toggle, stop, listening, supported} = dictation;
 // Grow with the message up to a few lines, then scroll.
 useLayoutEffect(() => {
  const el = field.current;
  if (!el) return;
  el.style.height = 'auto';
  el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
 }, [text]);

 // Cmd/Ctrl + Shift + Space starts or stops dictation from anywhere on the page.
 useEffect(() => {
  if (!supported) return;
  const onKey = (e: KeyboardEvent) => {
   if (e.code === 'Space' && e.shiftKey && (e.metaKey || e.ctrlKey) && !busy) {
    e.preventDefault(); field.current?.focus(); toggle();
   }
  };
  window.addEventListener('keydown', onKey);
  return () => window.removeEventListener('keydown', onKey);
 }, [supported, busy, toggle]);

 useEffect(() => { if (busy) stop(); }, [busy, stop]);

 function send() { stop(); onSend(text); }

 return <form className="composer" onSubmit={e => { e.preventDefault(); send(); }}>
  <label htmlFor="message" className="sr-only">Your message</label>
  <textarea id="message" ref={field} rows={1} maxLength={1000} placeholder={listening ? 'Listening… speak your problem' : 'Describe your IT problem…'} value={text} disabled={busy}
   aria-describedby="composer-hint" onChange={e => onChange(e.target.value)}
   onKeyDown={e => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); }
   }}/>
  <div className="composer-row">
   <span id="composer-hint" className="composer-hint" role={dictation.error ? 'alert' : undefined}>
    {dictation.error || (listening ? `Listening. Press ${shortcut} or the mic to stop` : `Enter to send · Shift + Enter for a new line${supported ? ` · ${shortcut} to dictate` : ''}`)}
    {!listening && text.length > 800 && ` · ${1000 - text.length} characters left`}
   </span>
   <div className="composer-actions">
    {supported && <button type="button" className={`mic${listening ? ' listening' : ''}`} disabled={busy} onClick={() => { field.current?.focus(); toggle(); }}
     aria-pressed={listening} aria-label={listening ? 'Stop dictation' : 'Dictate'} title={`${listening ? 'Stop dictation' : 'Dictate'} (${shortcut})`}><MicIcon size={18}/></button>}
    <button disabled={busy || !text.trim()} type="submit" className="send" aria-label="Send"><SendIcon size={18}/></button>
   </div>
  </div>
 </form>;
}
