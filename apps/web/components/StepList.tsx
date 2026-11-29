import {RichText} from '@/components/RichText';
import {KbImage} from '@/components/KbImage';

// A step can carry its article's sub-points ("• ...") on following lines.
function StepText({text}: {text: string}) {
 const [first, ...rest] = text.split('\n');
 const subs = rest.map(line => line.replace(/^\s*•\s*/, '')).filter(Boolean);
 return <>
  <RichText text={first}/>
  {subs.length > 0 && <ul className="sub-points">{subs.map((s, i) => <li key={i}><RichText text={s}/></li>)}</ul>}
 </>;
}

type Props = {steps: string[]; images?: string[][]; sizes?: Record<string, number[]>; start?: number; version?: string; plain?: boolean};

// `plain` is for points quoted from an article that are not a sequence to follow.
export function StepList({steps, images, sizes, start = 1, version, plain}: Props) {
 return <ol className={`steps${plain ? ' plain' : ''}`} start={start} style={{counterReset: `step ${start - 1}`}}>
  {steps.map((step, i) => <li key={i}>
   <div>
    <StepText text={step}/>
    {!!images?.[i]?.length && <div className="shots">{images[i].map(id =>
     <KbImage key={id} id={id} version={version} size={sizes?.[id]} alt={`Screenshot for step ${start + i}`}/>)}</div>}
   </div>
  </li>)}
 </ol>;
}
