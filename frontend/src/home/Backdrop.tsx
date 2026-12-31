import type { Example } from "./examples";

/** The quiet pipeline behind the question box (#702, board Backgrounds): the example's files fan
 *  in from the left to the box, its steps run in order down the right and end in a grey lens,
 *  the answer. It follows the example the placeholder is typing and lights up while the person
 *  types. Grey only: the accent is for the logo and the main action. Drawn beside the box, so it
 *  never sits under it; hidden where there is no room (`main.css`, `.backdrop`). */
export function Backdrop({ example, lit }: { example: Example; lit: boolean }) {
  return (
    <div data-backdrop aria-hidden="true" className={`backdrop${lit ? " lit" : ""}`}>
      <svg className="backdrop-in" viewBox="0 0 300 400" width="300" height="400">
        {example.inputs.map((name, i) => {
          const y = [20, 150, 280][i];
          const edge = `M${60 + width(name) / 2} ${y} C230 ${y} 240 150 300 150`;
          return (
            <g key={name}>
              <path className="backdrop-edge" d={edge} />
              <Node x={60} y={y} name={name} />
              <circle className="travel" r="2.4" style={{ offsetPath: `path('${edge}')`, animationDelay: `${i * 1.6}s` }} />
            </g>
          );
        })}
      </svg>
      <svg className="backdrop-out" viewBox="0 0 260 400" width="260" height="400">
        <path className="backdrop-edge" d="M0 150 C60 150 70 50 132 50" />
        <circle className="travel" r="2.4" style={{ offsetPath: "path('M0 150 C60 150 70 50 132 50')", animationDelay: ".6s" }} />
        {example.steps.map((name, i) => {
          const y = [50, 150, 250][i];
          const down = `M182 ${y + 14} L182 ${i < 2 ? y + 86 : 326}`;
          return (
            <g key={name}>
              <Node x={182} y={y} name={name} w={100} />
              <path className="backdrop-edge" d={down} />
              <circle className="travel" r="2.4" style={{ offsetPath: `path('${down}')`, animationDelay: `${1.8 + i * 1.4}s` }} />
            </g>
          );
        })}
        <circle className="backdrop-lens" cx="182" cy="338" r="10" fill="none" strokeWidth="3.8" />
        <circle className="backdrop-lens-dot" cx="182" cy="338" r="2.8" />
      </svg>
    </div>
  );
}

const width = (name: string) => name.length * 7.2 + 24;

function Node({ x, y, name, w }: { x: number; y: number; name: string; w?: number }) {
  const wide = w ?? width(name);
  return (
    <g>
      <rect className="backdrop-node" x={x - wide / 2} y={y - 14} width={wide} height="28" rx="8" />
      <text className="backdrop-label" x={x} y={y + 4} textAnchor="middle">{name}</text>
    </g>
  );
}
