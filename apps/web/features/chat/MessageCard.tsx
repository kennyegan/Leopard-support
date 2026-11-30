'use client';
import Link from 'next/link';
import {isWalkthrough, outcomeLabel, type Message} from '@/lib/api';
import {RichText} from '@/components/RichText';
import {BookIcon, ExternalIcon, RetryIcon} from '@/components/Icons';
import {LeopardMark} from '@/components/LeopardMark';
import {StepList} from '@/components/StepList';
import {FeedbackRow, type FeedbackKind} from './FeedbackRow';
import {ExperienceCard} from './ExperienceCard';

type Props = {
 message: Message; latest: boolean; busy: boolean; ratings: Record<string, string>; showProvider: boolean; realGuides?: boolean;
 onReply: (text: string) => void; onRetry: () => void;
 onFeedback: (kind: FeedbackKind, value: string, reason?: string, comment?: string) => void;
};

// Where a linked reference lives, so a TechSpot link isn't called a vendor site.
function referenceKind(url: string) {
 const host = (() => { try { return new URL(url).hostname; } catch { return ''; } })();
 if (host === 'techspot.wit.edu') return 'TechSpot article';
 if (host.endsWith('papercut.com')) return 'PaperCut guide, linked from TechSpot';
 return 'Official vendor site';
}

const quiet = ['status', 'explanation', 'service_error'];

export function MessageCard({message: m, latest, busy, ratings, showProvider, realGuides, onReply, onRetry, onFeedback}: Props) {
 const r = m.response;
 if (m.role === 'user') {
  return <article className={`message user${m.failed ? ' failed' : ''}`}>
   <div className="message-label">You</div>
   <p><RichText text={m.text}/></p>
   {m.failed && <div className="send-failed"><span>Not sent.</span>
    <button type="button" className="ghost small" disabled={busy} onClick={onRetry}><RetryIcon/> Retry</button></div>}
  </article>;
 }
 return <article className="message assistant">
  <div className="message-label"><LeopardMark size={22} tile className="avatar"/>Leopard Support
   {r && <span className={`outcome ${r.action.toLowerCase()}`}>{outcomeLabel(r)}</span>}</div>
  <p><RichText text={m.text}/></p>
  {r && <>
   {r.heading && r.steps.length > 0 && <p className="part-heading">{r.heading.replace(/ \(continued\)$/, '')}</p>}
   {r.steps.length > 0 && <StepList plain={realGuides && !r.progress} steps={r.steps} images={r.step_images} sizes={r.image_sizes} start={r.step_start ?? 1} version={r.sources[0]?.corpus_version ?? r.corpus_version}/>}
   {r.progress && ['guide', 'check'].includes(r.response_kind || '') && <div className="next-check">
    {!isWalkthrough(r) && <small>Step {r.progress.current} of {r.progress.total}</small>}
    <div className="progress" aria-hidden="true"><span style={{width: `${Math.min(100, r.progress.current / r.progress.total * 100)}%`}}/></div>
    <p>{r.progress.prompt}</p>
   </div>}
   {(r.sources.length > 0 || !!r.references?.length) && <div className="sources">
    {r.sources.map((s, i) => <Link className="source" key={s.section_id || s.id} href={s.href} target="_blank">
     <BookIcon/><span>{r.grounding?.length ? `[${i + 1}] ` : ''}{s.title}<small>{realGuides ? (s.id.startsWith('kb') ? `TechSpot article · ${s.id.split('-')[0].toUpperCase()}` : 'TechSpot instructions posted in the room') : s.is_synthetic === false ? 'Campus documentation' : 'Sample TechSpot guide'}</small></span><ExternalIcon/><span className="sr-only">(opens in a new tab)</span></Link>)}
    {r.references?.map(ref => <a className="official-reference" key={ref.url} href={ref.url} target="_blank" rel="noopener noreferrer">
     <ExternalIcon/><span>{ref.title}<small>{referenceKind(ref.url)}</small></span><span className="sr-only">(opens in a new tab)</span></a>)}
   </div>}
   {!!r.grounding?.length && <details className="citation-evidence">
    <summary>Supporting passages</summary>
    {r.grounding.flatMap(statement => statement.citations).map((citation, i) => {
     const source = r.sources.find(s => s.section_id === citation.section_id);
     return <blockquote key={`${citation.section_id}-${i}`}><p>{citation.quote}</p>
      {source && <cite><Link href={source.href} target="_blank">{source.title}<span className="sr-only"> (opens in a new tab)</span></Link></cite>}
     </blockquote>;
    })}
   </details>}
   {r.options.length > 0 && <div className="quick-replies" role="group" aria-label="Suggested replies">
    {r.options.map((o, i) => <button type="button" className={i === 0 && isWalkthrough(r) ? 'lead' : undefined} disabled={busy || !latest} onClick={() => onReply(o)} key={o}>{o}</button>)}
   </div>}
   {realGuides
    ? (latest || ratings[`${r.id}-experience`]) && <ExperienceCard reply={r} rated={ratings[`${r.id}-experience`]} busy={busy}
     onSend={(value, reason, comment) => onFeedback('experience', value, reason, comment)}/>
    : r.action !== 'HANDOFF' && !quiet.includes(r.response_kind || '') &&
     <FeedbackRow reply={r} ratings={ratings} busy={busy} latest={latest} onFeedback={onFeedback}/>}
   {showProvider && <small className="provider-label">{r.provider}</small>}
  </>}
 </article>;
}
