'use client';
import type {Account} from '@/lib/account';
import {LeopardMark} from '@/components/LeopardMark';

type Props = {domain: string; ready: boolean; account: Account | null; onSignIn: () => void; onSignOut: () => void};

// Shown instead of the chat when only verified accounts in the school's domain may use it.
export function AccountRequired({domain, ready, account, onSignIn, onSignOut}: Props) {
 return <main className="conversation is-empty" id="main">
  <div className="scroller"><div className="column">
   <section className="welcome" aria-labelledby="account-title">
    <LeopardMark size={56} tile/>
    {!ready && <p role="status"><span className="spinner" aria-hidden="true"/> Checking your sign-in…</p>}
    {ready && !account && <>
     <h1 id="account-title">Sign in with your Wentworth account</h1>
     <p>Leopard Support answers from TechSpot’s knowledge base, which is for Wentworth students and staff. Sign in with your @{domain} Google account or an emailed link.</p>
     <div className="starters"><button type="button" className="primary" onClick={onSignIn}>Sign in</button></div>
    </>}
    {ready && account && <>
     <h1 id="account-title">Use your @{domain} account</h1>
     <p>You’re signed in as {account.detail || account.name}. Sign out, then sign in with your Wentworth address to continue.</p>
     <div className="starters"><button type="button" className="secondary" onClick={onSignOut}>Sign out</button></div>
    </>}
   </section>
  </div></div>
 </main>;
}
