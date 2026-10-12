import { cn } from '../lib/styles'

// Decorative, hand-built SVG food illustrations. They are purely visual
// (aria-hidden) and are used instead of stock photos, which we can't yet source reliably.

function Leaf({ x, y, rotate, scale = 1, fill }: { x: number; y: number; rotate: number; scale?: number; fill: string }) {
  return (
    <g transform={`translate(${x} ${y}) rotate(${rotate}) scale(${scale})`}>
      <path d="M0-40C24-24 24 24 0 40-24 24-24-24 0-40Z" fill={fill} />
      <path d="M0-34V34" stroke="#ffffff" strokeOpacity="0.45" strokeWidth="2.5" strokeLinecap="round" />
    </g>
  )
}

/** Whole cherry tomato with a green calyx and a soft highlight. */
function CherryTomato({ x, y, r = 24 }: { x: number; y: number; r?: number }) {
  return (
    <g transform={`translate(${x} ${y})`}>
      <circle r={r} fill="#e85d24" />
      <circle r={r} fill="#c94a17" opacity="0.25" transform={`translate(${r * 0.18} ${r * 0.18}) scale(0.9)`} />
      <ellipse cx={-r * 0.38} cy={-r * 0.32} rx={r * 0.22} ry={r * 0.13} fill="#ffffff" opacity="0.55" transform={`rotate(-35 ${-r * 0.38} ${-r * 0.32})`} />
      <g transform={`translate(0 ${-r * 0.82})`} fill="#3f8752">
        {[0, 72, 144, 216, 288].map((a) => (
          <ellipse key={a} cx="0" cy={-r * 0.18} rx={r * 0.1} ry={r * 0.22} transform={`rotate(${a})`} />
        ))}
        <circle r={r * 0.1} fill="#265937" />
      </g>
    </g>
  )
}

/** Large hero illustration: a colourful bowl of fresh food on a plate. */
export function HeroIllustration({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 400 400" aria-hidden="true" focusable="false" className={className}>
      <circle cx="200" cy="200" r="190" fill="#ddeedd" />
      <circle cx="320" cy="70" r="26" fill="#fde18a" />
      <circle cx="58" cy="318" r="16" fill="#fdc6a5" />

      {/* plate */}
      <circle cx="200" cy="206" r="152" fill="#1f1b17" opacity="0.06" />
      <circle cx="200" cy="200" r="150" fill="#ffffff" />
      <circle cx="200" cy="200" r="122" fill="#fbf6ec" />

      {/* greens */}
      <Leaf x={150} y={150} rotate={-35} fill="#3f8752" />
      <Leaf x={190} y={130} rotate={10} scale={0.9} fill="#5fa36d" />
      <Leaf x={128} y={205} rotate={-80} scale={0.85} fill="#5fa36d" />
      <Leaf x={250} y={265} rotate={60} scale={0.8} fill="#3f8752" />
      <Leaf x={165} y={275} rotate={-10} scale={0.75} fill="#8fc297" />

      {/* egg */}
      <g transform="translate(250 150) rotate(-20)">
        <ellipse rx="40" ry="31" fill="#ffffff" stroke="#efe9e0" strokeWidth="3" />
        <circle r="17" fill="#fbcd4d" />
        <circle r="17" fill="none" stroke="#df970f" strokeWidth="3" />
      </g>

      {/* avocado slices */}
      <g transform="translate(270 220) rotate(25)">
        <path d="M-38 0a38 22 0 0 0 76 0z" fill="#265937" />
        <path d="M-33 1a33 17 0 0 0 66 0z" fill="#bcdcbf" />
      </g>
      <g transform="translate(232 230) rotate(40)">
        <path d="M-34 0a34 20 0 0 0 68 0z" fill="#265937" />
        <path d="M-29 1a29 15 0 0 0 58 0z" fill="#ddeedd" />
      </g>

      {/* tomatoes */}
      <CherryTomato x={185} y={205} r={26} />
      <CherryTomato x={205} y={270} r={20} />

      {/* chickpeas / grains */}
      {[
        [140, 250],
        [152, 238],
        [128, 236],
        [146, 262],
        [118, 252],
      ].map(([cx, cy]) => (
        <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r="8" fill="#f5b524" stroke="#df970f" strokeWidth="2" />
      ))}

      {/* lemon wedge outside plate */}
      <g transform="translate(70 120) rotate(-20)">
        <circle r="34" fill="#fbcd4d" />
        <circle r="27" fill="#fde18a" />
        {[0, 60, 120, 180, 240, 300].map((a) => (
          <path key={a} d="M0 0L0-25" stroke="#fbcd4d" strokeWidth="3" transform={`rotate(${a})`} />
        ))}
      </g>

      {/* herb sprig outside plate */}
      <g transform="translate(345 300) rotate(30)">
        <path d="M0-50V50" stroke="#265937" strokeWidth="4" strokeLinecap="round" />
        <Leaf x={-14} y={-28} rotate={-40} scale={0.38} fill="#3f8752" />
        <Leaf x={14} y={-8} rotate={40} scale={0.38} fill="#5fa36d" />
        <Leaf x={-14} y={14} rotate={-40} scale={0.38} fill="#5fa36d" />
        <Leaf x={14} y={34} rotate={40} scale={0.38} fill="#3f8752" />
      </g>
    </svg>
  )
}

/** Simple bowl artwork used as an image placeholder on recipe cards and pages. */
export function BowlIllustration({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 200 140" aria-hidden="true" focusable="false" className={className}>
      <Leaf x={78} y={58} rotate={-50} scale={0.55} fill="#3f8752" />
      <Leaf x={112} y={50} rotate={30} scale={0.5} fill="#5fa36d" />
      <CherryTomato x={96} y={70} r={14} />
      <circle cx="130" cy="72" r="9" fill="#fbcd4d" stroke="#df970f" strokeWidth="2" />
      <path d="M30 76h140c0 34-31 52-70 52S30 110 30 76z" fill="#ffffff" />
      <path d="M30 76h140" stroke="#e2dacf" strokeWidth="4" strokeLinecap="round" />
      <path d="M58 98c12 10 26 14 42 14" stroke="#efe9e0" strokeWidth="4" strokeLinecap="round" fill="none" />
    </svg>
  )
}

/** Colourful framed placeholder that stands in for a recipe photo. */
export function RecipeImagePlaceholder({ className, label = 'Recipe photo' }: { className?: string; label?: string }) {
  return (
    <div
      className={cn(
        'relative flex items-center justify-center overflow-hidden bg-linear-to-br from-saffron-100 via-cream-100 to-herb-100',
        className,
      )}
    >
      <div className="absolute -top-8 -left-8 h-28 w-28 rounded-full bg-paprika-100" aria-hidden="true" />
      <div className="absolute -right-10 -bottom-10 h-32 w-32 rounded-full bg-herb-200/70" aria-hidden="true" />
      <BowlIllustration className="relative w-1/2 max-w-48" />
      <span className="absolute bottom-3 left-3 rounded-full bg-white/85 px-2.5 py-1 text-xs font-semibold text-ink-600">
        {label}
      </span>
    </div>
  )
}
