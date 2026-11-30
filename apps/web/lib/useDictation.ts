'use client';
import {useCallback, useEffect, useRef, useState, useSyncExternalStore} from 'react';

// The browser's own speech recognition (Chrome, Edge and Safari). Firefox has none, so the mic is hidden there.
type Recognition = {
 lang: string; continuous: boolean; interimResults: boolean;
 start(): void; stop(): void; abort(): void;
 onresult: ((e: {resultIndex: number; results: ArrayLike<{isFinal: boolean; 0: {transcript: string}}>}) => void) | null;
 onerror: ((e: {error: string}) => void) | null;
 onend: (() => void) | null;
};
type RecognitionCtor = new () => Recognition;

function recognitionClass(): RecognitionCtor | null {
 if (typeof window === 'undefined') return null;
 const w = window as unknown as {SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor};
 return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

const noop = () => () => {};

const join = (a: string, b: string) => (a && b && !/\s$/.test(a) ? `${a} ${b}` : a + b);

// Spoken words are added after whatever is already typed, updating live as the speaker talks.
export function useDictation(text: string, onChange: (text: string) => void) {
 // The server has no window, so it renders without the mic; the browser adds it after hydration.
 const supported = useSyncExternalStore(noop, () => !!recognitionClass(), () => false);
 const [listening, setListening] = useState(false);
 const [error, setError] = useState('');
 const recognition = useRef<Recognition | null>(null);
 const before = useRef('');
 const latest = useRef(text);
 useEffect(() => { latest.current = text; }, [text]);

 const stop = useCallback(() => { recognition.current?.stop(); }, []);

 const start = useCallback(() => {
  const Ctor = recognitionClass();
  if (!Ctor || recognition.current) return;
  const r = new Ctor();
  r.lang = navigator.language || 'en-US';
  r.continuous = true;
  r.interimResults = true;
  before.current = latest.current;
  let finals = '';
  r.onresult = e => {
   let interim = '';
   for (let i = e.resultIndex; i < e.results.length; i++) {
    const piece = e.results[i][0].transcript;
    if (e.results[i].isFinal) finals = join(finals, piece.trim()); else interim = join(interim, piece.trim());
   }
   onChange(join(before.current, join(finals, interim)).slice(0, 1000));
  };
  r.onerror = e => {
   if (e.error === 'not-allowed' || e.error === 'service-not-allowed') setError('Microphone access is blocked. Allow it in your browser’s site settings.');
   else if (e.error === 'no-speech') setError('Didn’t catch anything. Try again a little closer to the mic.');
   else if (e.error !== 'aborted') setError('Dictation stopped. Try again.');
  };
  r.onend = () => { recognition.current = null; setListening(false); };
  recognition.current = r;
  setError('');
  try { r.start(); setListening(true); } catch { recognition.current = null; }
 }, [onChange]);

 const toggle = useCallback(() => { if (recognition.current) stop(); else start(); }, [start, stop]);
 useEffect(() => () => recognition.current?.abort(), []);
 return {supported, listening, error, toggle, stop};
}

// Shortcut label for this computer: ⌘ on Apple devices, Ctrl elsewhere.
export function useShortcutLabel() {
 const mac = useSyncExternalStore(noop, () => /Mac|iPhone|iPad/.test(navigator.platform), () => false);
 return mac ? '⌘ ⇧ Space' : 'Ctrl + Shift + Space';
}
