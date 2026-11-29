'use client';
import {useCallback, useEffect, useRef, useState} from 'react';
import {accountApi, session as storage, type Runtime, type SavedSession} from '@/lib/api';
import {accountsEnabled, signIn, useAccount} from '@/lib/account';
import {ChatWorkspace} from '@/features/chat/ChatWorkspace';
import {HistoryRail} from './HistoryRail';
import {SignInDialog} from './SignInDialog';
import {TopBar} from './TopBar';
import {AccountRequired} from './AccountRequired';
import {useFreshBuild} from '@/lib/useFreshBuild';

const wide = '(min-width: 1100px)';

export function AppShell({initialRuntime}: {initialRuntime: Runtime | null}) {
 const pilot = initialRuntime?.app_mode === 'pilot';
 const {ready, account} = useAccount(!pilot);
 const historyEnabled = pilot || accountsEnabled;
 const signedIn = pilot || !!account;
 const [runtime, setRuntime] = useState(initialRuntime);
 const [historyOpen, setHistoryOpen] = useState(false);
 const [signInOpen, setSignInOpen] = useState(false);
 const [sessions, setSessions] = useState<SavedSession[] | null>(null);
 const [historyError, setHistoryError] = useState('');
 const [current, setCurrent] = useState('');
 const [chatKey, setChatKey] = useState(0);
 const [mode, setMode] = useState('policy');
 const [busy, setBusy] = useState(false);
 const previousAccount = useRef<string | null>(null);
 useFreshBuild(busy);

 const refresh = useCallback(async () => {
  try { setSessions(await accountApi.sessions()); setHistoryError(''); }
  catch { setHistoryError('Couldn’t load your conversations. Try again in a moment.'); }
 }, []);

 const openChat = useCallback((id: string) => {
  if (id) localStorage.setItem(storage.key, id); else localStorage.removeItem(storage.key);
  setCurrent(id); setChatKey(k => k + 1);
  if (!window.matchMedia(wide).matches) setHistoryOpen(false);
 }, []);

 // React to sign-in and sign-out: keep the open guest chat, then load saved history.
 useEffect(() => {
  if (!ready || pilot) return;
  const uid = account?.uid ?? null;
  if (uid === previousAccount.current) return;
  const wasSignedIn = previousAccount.current !== null;
  previousAccount.current = uid;
  if (uid) {
   void (async () => {
    const open = localStorage.getItem(storage.key);
    if (open) { try { await accountApi.claim(open); } catch { /* owned elsewhere or gone */ } }
    await refresh();
    if (window.matchMedia(wide).matches) setHistoryOpen(true);
   })();
  } else if (wasSignedIn) {
   setSessions(null); setHistoryOpen(false); openChat('');
  }
 }, [ready, account, refresh, openChat, pilot]);

 useEffect(() => {
  if (!pilot) return;
  let cancelled = false;
  void accountApi.sessions().then(items => {
   if (cancelled) return;
   setSessions(items); setHistoryError('');
   if (window.matchMedia(wide).matches) setHistoryOpen(true);
  }).catch(() => { if (!cancelled) setHistoryError('Couldn’t load your conversations. Try again in a moment.'); });
  return () => { cancelled = true; };
 }, [pilot, refresh]);

 async function signOut() {
  if (!pilot) { await signIn.signOut(); return; }
  const response = await fetch('/api/auth/logout', {method: 'POST', headers: {'X-CSRF-Token': storage.csrf}});
  if (response.ok) { localStorage.removeItem(storage.key); window.location.reload(); }
  else setHistoryError('Couldn’t sign out. Please try again.');
 }

 async function remove(id: string) {
  try {
   await accountApi.remove(id);
   if (id === current || id === localStorage.getItem(storage.key)) openChat('');
   await refresh();
  } catch { setHistoryError('Couldn’t delete that conversation. Try again.'); }
 }

 // When the server serves real TechSpot articles, only verified accounts in its domain may chat.
 const domain = runtime?.account_domain || '';
 const gate = !pilot && !!domain && (!ready || !account || !account.detail.toLowerCase().endsWith('@' + domain));
 return <div className={`shell${historyOpen ? ' history-open' : ''}`}>
  {historyEnabled && <HistoryRail open={historyOpen} signedIn={signedIn} sessions={sessions} current={current} error={historyError}
   onClose={() => setHistoryOpen(false)} onSelect={openChat} onDelete={remove} onSignIn={() => setSignInOpen(true)}/>}
  <div className="stage">
   <TopBar runtime={runtime} historyOpen={historyOpen} accountsOn={historyEnabled} account={account} accountReady={ready}
    mode={mode} modeLocked={!!current} busy={busy}
    onToggleHistory={() => setHistoryOpen(o => !o)} onNew={() => openChat('')} onSignIn={() => setSignInOpen(true)}
    onSignOut={() => void signOut()} onMode={setMode}/>
   {gate
    ? <AccountRequired domain={domain} ready={ready} account={account} onSignIn={() => setSignInOpen(true)} onSignOut={() => void signOut()}/>
    : <ChatWorkspace key={chatKey} runtime={runtime} onRuntime={setRuntime} mode={mode} onModeRestored={setMode}
     onSession={setCurrent} onBusy={setBusy} onTurn={() => { if (signedIn) void refresh(); }}/>}
  </div>
  {!pilot && accountsEnabled && <SignInDialog open={signInOpen} domain={domain} onClose={() => setSignInOpen(false)}/>}
 </div>;
}
