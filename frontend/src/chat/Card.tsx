import type { ReactNode } from "react";

const ICONS: Record<string, ReactNode> = {
  question: <path d="M6 6a2 2 0 1 1 3 1.7c-.6.4-1 .8-1 1.5V10 M8 12.5v.01 M8 1.5a6.5 6.5 0 1 1 0 13 6.5 6.5 0 0 1 0-13z" />,
  command: <path d="M2 3h12v10H2z M4.5 6l2 2-2 2 M8 10h3.5" />,
  failed: <path d="M8 1.5 15 14H1z M8 6v3.5 M8 11.5v.01" />,
  changed: <path d="M4 1.5h5.5L12 4v10.5H4z M6 7h4 M8 5v4 M6 11.5h4" />,
};

/** **One card, one anatomy** (audit, "Cards that wait for the person"): a small icon and a title,
 *  a sentence or two, and its actions on the right, divided by hairlines. Every card the chat
 *  draws is this shape, so a person learns it once. The safe choice is the primary button. */
export function Card({ icon, title, badge, children, actions }: {
  icon: keyof typeof ICONS;
  title: string;
  /** A mark beside the title (the AI badge). */
  badge?: ReactNode;
  children: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <section role="group" aria-label={title}
             className="flex flex-col rounded-panel border border-line overflow-hidden min-w-0"
             style={{ background: "var(--surface)" }}>
      <header className="flex items-center gap-2 px-3 py-2 border-b" style={{ borderColor: "var(--line)" }}>
        <svg aria-hidden width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor"
             strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" className="shrink-0 text-now-ink">
          {ICONS[icon]}
        </svg>
        <span className="text-[12.5px] font-semibold text-ink truncate">{title}</span>
        {badge}
      </header>
      <div className="px-3 py-[10px] flex flex-col gap-2 text-[13px] text-ink">{children}</div>
      {actions && (
        <footer data-testid="card-actions" className="flex flex-wrap items-center justify-end gap-2 px-3 py-2 border-t"
                style={{ borderColor: "var(--line)" }}>
          {actions}
        </footer>
      )}
    </section>
  );
}
