/** **A stepped chart** over a span of time: one curve filled, an optional second as a line over it.
 *  The run page draws what a run reserved and used; Home draws this computer's last ten minutes. */
export function Spark({ points, over, from, span, top }: {
  points: { at_ms: number; value: number }[]; over?: { at_ms: number; value: number }[];
  from: number; span: number; top: number;
}) {
  const W = 320, H = 40;
  const x = (ms: number) => ((ms - from) / span) * W;
  const y = (v: number) => H - (v / top) * (H - 2);
  const stepped = (pts: { at_ms: number; value: number }[]) => {
    let line = `M0 ${y(0).toFixed(1)}`;
    for (const p of pts) line += ` H${x(p.at_ms).toFixed(1)} V${y(p.value).toFixed(1)}`;
    return `${line} H${W}`;
  };
  const line = stepped(points);
  return (
    <svg aria-hidden viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="w-full h-[40px] rounded-xs bg-surface-2">
      <path d={`${line} V${H} H0 Z`} fill="var(--now-soft)" />
      <path d={line} fill="none" stroke="var(--now-mid)" strokeWidth={1.25} vectorEffect="non-scaling-stroke" />
      {over && over.length > 0 && (
        <path data-curve="used" d={stepped(over)} fill="none" stroke="var(--done)" strokeWidth={1.75}
              vectorEffect="non-scaling-stroke" />
      )}
    </svg>
  );
}
