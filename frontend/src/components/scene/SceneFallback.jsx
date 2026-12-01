export default function SceneFallback({ reason = 'WebGL unavailable' }) {
  return (
    <div className="scene-fallback">
      <svg viewBox="0 0 600 340" className="scene-fallback__art" aria-hidden="true">
        <defs>
          <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#120c0b" />
            <stop offset="72%" stopColor="#3d1b14" />
            <stop offset="100%" stopColor="#7a3422" />
          </linearGradient>
          <linearGradient id="ground" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#8e422c" />
            <stop offset="100%" stopColor="#2b120d" />
          </linearGradient>
        </defs>
        <rect width="600" height="340" fill="url(#sky)" />
        <circle cx="470" cy="88" r="26" fill="#e8a16a" opacity="0.55" />
        <path d="M0 232 L70 208 L140 228 L210 186 L280 226 L350 196 L430 230 L520 190 L600 224 L600 340 L0 340 Z" fill="url(#ground)" />
        <g fill="#1b1716" stroke="#d98a62" strokeWidth="1.2">
          <path d="M198 232 a38 38 0 0 1 76 0 z" />
          <rect x="196" y="228" width="80" height="7" />
          <rect x="330" y="210" width="46" height="27" />
          <path d="M402 236 L404 164 L408 164 L410 236" />
          <path d="M412 176 q20 -12 0 -24" fill="none" />
        </g>
        <g stroke="#f0b86a" strokeWidth="1" opacity="0.8">
          <path d="M216 222 h38" />
          <path d="M340 218 h18" />
        </g>
        <g transform="translate(296 196)" fill="none" stroke="#d8d0c2" strokeWidth="2">
          <circle cx="0" cy="-22" r="8" />
          <path d="M-9 -12 L9 -12 L12 12 L-12 12 Z" />
          <path d="M-12 -6 L-20 8 M12 -6 L20 8 M-6 12 L-7 28 M6 12 L7 28" />
        </g>
      </svg>
      <div className="scene-fallback__body">
        <div className="scene-fallback__title">TELEMETRY VIEW · 3D OFFLINE</div>
        <div className="scene-fallback__detail">{reason}. Colony systems remain fully operational in the command panels.</div>
      </div>
    </div>
  )
}
