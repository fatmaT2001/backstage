function Spotlight() {
  return (
    <svg className="spotlight" viewBox="0 0 280 200" aria-hidden="true">
      <defs>
        <linearGradient id="beam" x2="0" y2="1">
          <stop stopColor="#f5bf68" stopOpacity=".65" />
          <stop offset="1" stopColor="#ffdd94" stopOpacity=".08" />
        </linearGradient>
        <linearGradient id="shell" x2="0" y2="1">
          <stop stopColor="#a6b69a" />
          <stop offset=".54" stopColor="#6a886f" />
          <stop offset="1" stopColor="#425846" />
        </linearGradient>
      </defs>
      <ellipse cx="159" cy="178" rx="108" ry="11" fill="#e5dfc9" opacity=".5" />
      <path d="M98 113L138 72L274 174Q198 197 123 174Z" fill="url(#beam)" />
      <ellipse cx="198" cy="174" rx="76" ry="10" fill="#f9dfa2" opacity=".65" />
      <path d="M78 109V148M52 171L78 145L104 171" fill="none" stroke="#45594b" strokeWidth="9" strokeLinecap="round" />
      <g transform="rotate(28 88 85)">
        <rect x="33" y="49" width="97" height="72" rx="23" fill="url(#shell)" />
        <path d="M56 66V89M65 66V89M74 66V89" stroke="#435f4a" strokeLinecap="round" strokeWidth="4" />
        <path d="M106 56L132 40V130L106 114Z" fill="#3d5446" />
        <ellipse cx="132" cy="85" rx="14" ry="45" fill="#bb8c54" />
        <ellipse cx="134" cy="85" rx="10" ry="39" fill="#fff4c8" />
        <circle cx="89" cy="105" r="10" fill="#d5ab73" stroke="#415844" strokeWidth="4" />
      </g>
      <path d="M198 66Q198 84 180 84Q198 84 198 102Q198 84 216 84Q198 84 198 66M228 107Q228 117 218 117Q228 117 228 127Q228 117 238 117Q228 117 228 107" fill="#bd8247" />
    </svg>
  );
}

export default function Home() {
  return (
    <main className="preview">
      <Spotlight />
      <h1>Backstage<span>.</span></h1>
      <p className="tagline">Before the moments that matter.</p>
      <p className="intro">
        Rehearse an interview, negotiate an offer or practice a tricky conversation
        out loud with AI. Get feedback after every take.
      </p>
      <p className="coming-soon">Coming soon</p>
    </main>
  );
}
