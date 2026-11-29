'use client';
import {useState} from 'react';
import {hasEnded, type Reply} from '@/lib/api';
import {ThumbDownIcon, ThumbUpIcon} from '@/components/Icons';

const reasons = ['Steps didn’t match my screen', 'Hard to follow', 'Wrong article', 'Too many questions', 'Too slow'];

type Props = {
 reply: Reply; rated?: string; busy: boolean;
 onSend: (value: 'yes' | 'no', reason: string, comment: string) => void;
};

// Asked once, when the conversation ends, instead of a rating under every message.
export function ExperienceCard({reply, rated, busy, onSend}: Props) {
 const [unhappy, setUnhappy] = useState(false);
 const [reason, setReason] = useState('');
 const [comment, setComment] = useState('');
 if (!hasEnded(reply)) return null;
 const fixed = reply.rule === 'resolved';

 if (rated) return <div className="experience thanks" role="status"><p>Thanks for the feedback. It goes straight to the team improving Leopard Support.</p></div>;
 if (unhappy) return <div className="experience" role="group" aria-label="What could be better">
  <p>Sorry about that. What got in the way? <span className="muted">Optional</span></p>
  <div className="chips">{reasons.map(r =>
   <button type="button" key={r} className="chip" aria-pressed={reason === r} onClick={() => setReason(reason === r ? '' : r)}>{r}</button>)}
  </div>
  <label htmlFor={`experience-${reply.id}`} className="sr-only">Anything else</label>
  <textarea id={`experience-${reply.id}`} value={comment} maxLength={500} placeholder="Anything else? Leave out personal details." onChange={e => setComment(e.target.value)}/>
  <div className="feedback-actions">
   <button type="button" disabled={busy} onClick={() => onSend('no', reason, comment)}>Send feedback</button>
   <button type="button" className="ghost" disabled={busy} onClick={() => onSend('no', '', '')}>Skip</button>
  </div>
 </div>;
 return <div className="experience" role="group" aria-labelledby={`experience-q-${reply.id}`}>
  <p id={`experience-q-${reply.id}`}>{fixed ? 'Before you go, how did that go?' : 'While you wait for TechSpot: was this helpful so far?'}</p>
  <div className="experience-choices">
   <button type="button" disabled={busy} onClick={() => onSend('yes', '', '')}><ThumbUpIcon/> {fixed ? 'It was easy' : 'Yes, it helped'}</button>
   <button type="button" disabled={busy} onClick={() => setUnhappy(true)}><ThumbDownIcon/> {fixed ? 'Could be better' : 'Not really'}</button>
  </div>
 </div>;
}
