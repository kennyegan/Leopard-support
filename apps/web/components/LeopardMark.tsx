// Leopard Support mark: a leopard with a typing bubble. Small sizes drop the bubble and show the face only.
type Props = {size?: number; tile?: boolean; className?: string};

export function LeopardMark({size = 32, tile = false, className}: Props) {
 const small = size < 30;
 const face = <>
   <circle cx="76" cy="70" r="30" fill="url(#fur)"/><circle cx="180" cy="70" r="30" fill="url(#fur)"/>
   <circle cx="78" cy="73" r="16" fill="#2B1D05"/><circle cx="178" cy="73" r="16" fill="#2B1D05"/>
   <path d="M128 54C172 54 208 82 208 124C208 146 200 162 186 176C170 192 150 204 128 204C106 204 86 192 70 176C56 162 48 146 48 124C48 82 84 54 128 54Z" fill="url(#fur)"/>
   <g fill="#D98F08" stroke="#2B1D05" strokeWidth="5.5" strokeLinecap="round">
   <circle cx="128" cy="76" r="9" strokeDasharray="19.2 9.0" transform="rotate(20 128 76)"/>
   <circle cx="100" cy="88" r="7.5" strokeDasharray="16.0 7.5" transform="rotate(140 100 88)"/>
   <circle cx="156" cy="88" r="7.5" strokeDasharray="16.0 7.5" transform="rotate(-60 156 88)"/>
   <circle cx="66" cy="138" r="8" strokeDasharray="17.1 8.0" transform="rotate(60 66 138)"/>
   <circle cx="190" cy="138" r="8" strokeDasharray="17.1 8.0" transform="rotate(200 190 138)"/>
   <circle cx="82" cy="168" r="7" strokeDasharray="15.0 7.0" transform="rotate(-20 82 168)"/>
   </g>
   <g fill="#2B1D05"><circle cx="113" cy="104" r="3.5"/><circle cx="143" cy="104" r="3.5"/><circle cx="62" cy="112" r="3.5"/><circle cx="194" cy="112" r="3.5"/><circle cx="128" cy="96" r="3"/></g>
   <path d="M128 138C142 138 160 146 160 164C160 180 146 192 128 192C110 192 96 180 96 164C96 146 114 138 128 138Z" fill="#FFF1CC"/>
   <path d="M78 124C86 110 104 108 114 122C104 132 88 134 78 124Z" fill="#17181C"/>
   <path d="M178 124C170 110 152 108 142 122C152 132 168 134 178 124Z" fill="#17181C"/>
   <ellipse cx="97" cy="121" rx="6.5" ry="8" fill="#B8E06A"/><ellipse cx="159" cy="121" rx="6.5" ry="8" fill="#B8E06A"/>
   <ellipse cx="97" cy="121" rx="2.4" ry="6.5" fill="#17181C"/><ellipse cx="159" cy="121" rx="2.4" ry="6.5" fill="#17181C"/>
   <path d="M116 148C116 144 140 144 140 148C140 154 132 160 128 160C124 160 116 154 116 148Z" fill="#2B1D05"/>
   <path d="M128 160V168M128 168C124 176 114 176 110 170M128 168C132 176 142 176 146 170" fill="none" stroke="#2B1D05" strokeWidth="4" strokeLinecap="round"/>
   <g fill="#C9A45C"><circle cx="108" cy="160" r="2"/><circle cx="103" cy="166" r="2"/><circle cx="148" cy="160" r="2"/><circle cx="153" cy="166" r="2"/></g>
 </>;
 return <svg className={className} width={size} height={size} viewBox={tile ? '0 0 256 256' : small ? '40 30 176 186' : '40 30 196 206'} aria-hidden="true">
   <defs>
    <linearGradient id="fur" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#FBC94B"/><stop offset="1" stopColor="#E79F0C"/></linearGradient>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#23262E"/><stop offset="1" stopColor="#111216"/></linearGradient>
   </defs>
   {tile && <rect width="256" height="256" rx="58" fill="url(#bg)"/>}
   {small && tile ? <g transform="translate(-51 -40) scale(1.4)">{face}</g> : face}
   {!small && <>
   <path d="M168 168h44a18 18 0 0 1 18 18v12a18 18 0 0 1 -18 18h-8l-12 14v-14h-24a18 18 0 0 1 -18 -18v-12a18 18 0 0 1 18 -18z" fill="#FFFFFF" stroke="#15171C" strokeWidth="7" strokeLinejoin="round"/>
   <g fill="#15171C"><circle cx="174" cy="192" r="5"/><circle cx="190" cy="192" r="5"/><circle cx="206" cy="192" r="5"/></g>
   </>}
 </svg>;
}
