/** The logo (#704): lowercase `comeni`, drawn rather than typed.
 *
 *  Every letter is a monoline stroke of one weight on a grid whose x-height is 100 units. The `o`
 *  is a lens (a ring, a centre dot and a glint inside the glass) and the `c` and `e` are cut from
 *  the same circle, with the same opening. `co` wears the accent: the name keeps it from
 *  Comenius, and it is how the tool works, an analysis made together with every choice
 *  checkable. A product adds a monospace suffix (`comeni/labs`). Colours come from the tokens,
 *  so the logo follows the theme. The geometry was settled on the logo canvas (Round five). */

const STROKE = 20;
const WIDTH = 620;
/** The suffix's font size on the grid; JetBrains Mono's advance is 0.6 em. */
const SUFFIX_SIZE = 106;
const ADVANCE = SUFFIX_SIZE * 0.6;
const GLINT = "M141 41 A20 20 0 0 1 151 31";

export function Wordmark({ height = 26, suffix, className }: { height?: number; suffix?: string; className?: string }) {
  const tail = suffix ? 16 + (suffix.length + 1) * ADVANCE + 10 : 0;
  const width = WIDTH + tail;
  const label = suffix ? `comeni/${suffix}` : "comeni";
  return (
    <svg role="img" aria-label={label} viewBox={`-4 -52 ${width} 158`} height={height}
         width={Math.round((height * width) / 158)} className={className} style={{ overflow: "visible" }}>
      <g fill="none" strokeWidth={STROKE}>
        <path d="M84.2 23 A42 42 0 1 0 84.2 77" stroke="var(--action)" />
        <circle cx="160" cy="50" r="42" stroke="var(--action)" />
        <path d="M238 102 V33 A25 25 0 0 1 288 33 V102 M288 33 A25 25 0 0 1 338 33 V102" stroke="var(--ink)"
              strokeLinejoin="round" />
        <path d="M374 50 H458 A42 42 0 1 0 448.2 77" stroke="var(--ink)" />
        <path d="M494 102 V38 A30 30 0 0 1 554 38 V102" stroke="var(--ink)" />
        <path d="M600 102 V-2" stroke="var(--ink)" />
      </g>
      <circle cx="160" cy="50" r="10" fill="var(--action)" />
      <path d={GLINT} stroke="var(--glint)" strokeWidth="5.5" fill="none" strokeLinecap="round" />
      <circle cx="600" cy="-34" r="12" fill="var(--ink)" />
      {suffix && (
        <text x="636" y="102" fontFamily="var(--font-data)" fontWeight="500" fontSize={SUFFIX_SIZE}
              fill="var(--action)">/{suffix}</text>
      )}
    </svg>
  );
}

/** The lens alone: the app icon. Under 24 px the glint would only blur, so it is left out. */
export function Lens({ size = 24, className }: { size?: number; className?: string }) {
  return (
    <svg aria-hidden viewBox="3.5 3.5 93 93" width={size} height={size} className={className}>
      <circle cx="50" cy="50" r="38" stroke="var(--action)" strokeWidth="18" fill="none" />
      <circle cx="50" cy="50" r="10" fill="var(--action)" />
      {size >= 24 && (
        <path d="M31 41 A20 20 0 0 1 41 31" stroke="var(--glint)" strokeWidth="5.5" fill="none" strokeLinecap="round" />
      )}
    </svg>
  );
}
