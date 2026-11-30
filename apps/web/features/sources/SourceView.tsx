'use client';
import Link from 'next/link';
import {Fragment, useEffect, useState} from 'react';
import {api, ApiError} from '@/lib/api';
import {useAccount} from '@/lib/account';
import {BookIcon, ExternalIcon} from '@/components/Icons';
import {KbImage} from '@/components/KbImage';
import {StepList} from '@/components/StepList';

type Section = {
 id: string; section_id: string; title: string; heading: string; section_text: string; steps: string[];
 step_images?: string[][]; images?: string[]; image_sizes?: Record<string, number[]>; procedure?: boolean;
 content_owner?: string; reviewed_at?: string; review_due?: string; source_url: string; corpus_version: string;
 is_synthetic: boolean; reference_links?: {title: string; url: string; checked_at: string}[]; applicability: Record<string, string>;
};

// Paragraphs are separated by blank lines; "• " lines are bullet lists.
function Prose({text}: {text: string}) {
 return <>{text.split(/\n{2,}/).map((block, i) => {
  const lines = block.split('\n');
  if (lines.every(l => l.trimStart().startsWith('•'))) {
   return <ul key={i}>{lines.map((l, j) => <li key={j} className={l.startsWith('  ') ? 'nested' : undefined}>{l.replace(/^\s*•\s*/, '')}</li>)}</ul>;
  }
  return <p key={i}>{block}</p>;
 })}</>;
}

// Fetched in the browser so the signed-in user's token goes with the request.
export function SourceView({id, version, section}: {id: string; version?: string; section?: string}) {
 const {ready} = useAccount();
 const [sections, setSections] = useState<Section[] | null>(null);
 const [status, setStatus] = useState<'loading' | 'ok' | 'signin' | 'missing'>('loading');

 useEffect(() => {
  if (!ready) return;
  const query = new URLSearchParams();
  if (version) query.set('version', version);
  api<Section[]>(`/api/guides/${encodeURIComponent(id)}?${query}`)
   .then(rows => { setSections(rows); setStatus(rows.length ? 'ok' : 'missing'); })
   .catch(e => setStatus(e instanceof ApiError && (e.status === 401 || e.status === 403) ? 'signin' : 'missing'));
 }, [ready, id, version]);

 // Open at the part of the article the chat used.
 useEffect(() => {
  if (status === 'ok' && section) document.getElementById(`section-${section}`)?.scrollIntoView({block: 'start'});
 }, [status, section]);

 if (status === 'loading') return <div aria-busy="true"><p role="status" className="sr-only">Loading guide…</p>
  <div className="skeleton" style={{width: '70%', height: 30}}/><div className="skeleton"/><div className="skeleton"/><div className="skeleton" style={{width: '60%'}}/></div>;
 if (status === 'signin') return <><h1>Sign in to read this article</h1>
  <p>TechSpot articles are available to signed-in Wentworth students and staff.</p><Link className="button primary" href="/">Go to sign in</Link></>;
 if (status === 'missing' || !sections) return <><h1>Source unavailable</h1>
  <p>This guide could not be loaded. It may have been replaced by a newer version.</p></>;

 const first = sections[0];
 const real = !first.is_synthetic;
 const shown = (s: Section) => !real || !!s.procedure;
 // A long procedure is stored in parts; keep numbering across its "(continued)" parts.
 const starts = sections.map((s, i) => {
  let start = 1;
  for (let j = i - 1; j >= 0 && sections[j + 1].heading.endsWith('(continued)'); j--) if (shown(sections[j])) start += sections[j].steps.length;
  return start;
 });
 return <>
  <p className="doc-kind"><BookIcon size={14}/> {real ? (first.content_owner ? 'Campus documentation' : (id.startsWith('kb') ? `TechSpot article ${id.split('-')[0].toUpperCase()}` : 'TechSpot instructions posted in classrooms')) : 'Synthetic source guide'}</p>
  <h1>{first.title}</h1>
  {real && first.content_owner && <p className="meta">Reviewed by {first.content_owner}. Last reviewed {first.reviewed_at}; review due {first.review_due}.</p>}
  {real
   ? <a className="official-reference" href={first.source_url} target="_blank" rel="noopener noreferrer"><ExternalIcon/><span>Open on TechSpot<small>The original article; Wentworth sign-in required</small></span><span className="sr-only">(opens in a new tab)</span></a>
   : <><p>This fictional guide is for local demonstration only.</p><span className="meta"><code>{first.source_url}</code> · {first.corpus_version}</span></>}
  {first.reference_links?.map(ref => <a className="official-reference" key={ref.url} href={ref.url} target="_blank" rel="noopener noreferrer"><ExternalIcon/><span>{ref.title}<small>Official vendor reference · checked {ref.checked_at}</small></span><span className="sr-only">(opens in a new tab)</span></a>)}
  {sections.map((s, i) => {
   const continued = s.heading.endsWith('(continued)');
   const showSteps = shown(s);
   const start = starts[i];
   const prose = s.section_text && s.section_text !== s.heading ? s.section_text : '';
   return <Fragment key={s.section_id}>
    <section id={`section-${s.section_id}`} className={`${continued ? 'continued' : ''}${s.section_id === section ? ' target' : ''}`}>
     {!continued && <h2>{s.heading}</h2>}
     {prose && <Prose text={prose}/>}
     {!!s.images?.length && <div className="shots">{s.images.map(img => <KbImage key={img} id={img} version={s.corpus_version} size={s.image_sizes?.[img]} alt={`Screenshot from ${s.heading}`}/>)}</div>}
     {showSteps && s.steps.length > 0 && <StepList steps={s.steps} images={s.step_images} sizes={s.image_sizes} start={start} version={s.corpus_version}/>}
     {!real && <p className="applies">Applies to: {Object.entries(s.applicability).map(([k, v]) => `${k}: ${v}`).join(' · ') || 'General diagnostic checks; confirm they fit your situation.'}</p>}
    </section>
   </Fragment>;
  })}
 </>;
}
