/** The start button (#702): the logo's lens with a `>` in it. An outlined grey lens while there
 *  is nothing to start; a filled accent lens once there is, so it reads as "go" and still
 *  belongs to the logo. */
export function LensButton({ ready, busy, label }: { ready: boolean; busy: boolean; label: string }) {
  return (
    <button type="submit" disabled={!ready || busy} aria-label={label} title={label}
            className="lens-button shrink-0 w-11 h-11 p-0 border-0 bg-transparent rounded-full cursor-pointer
                       disabled:cursor-not-allowed">
      <svg viewBox="0 0 100 100" width="44" height="44" aria-hidden>
        {ready ? (
          <>
            <circle cx="50" cy="50" r="46" fill="var(--action)" />
            <circle cx="50" cy="50" r="30" fill="none" stroke="var(--on-action)" strokeOpacity=".22" strokeWidth="5" />
            <path d="M44 35 L59 50 L44 65" stroke="var(--on-action)" strokeWidth="10" fill="none"
                  strokeLinecap="round" strokeLinejoin="round" />
            <path d="M27 39 A25 25 0 0 1 39 27" stroke="var(--glint)" strokeWidth="5" fill="none" strokeLinecap="round" />
          </>
        ) : (
          <>
            <circle cx="50" cy="50" r="40" stroke="var(--line-2)" strokeWidth="12" fill="none" />
            <path d="M44 35 L59 50 L44 65" stroke="var(--line-2)" strokeWidth="10" fill="none"
                  strokeLinecap="round" strokeLinejoin="round" />
          </>
        )}
      </svg>
    </button>
  );
}
