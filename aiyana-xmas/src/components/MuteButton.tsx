export function MuteButton({ muted, onToggle, dark }: { muted: boolean; onToggle: () => void; dark?: boolean }) {
  return (
    <button className={`chrome-btn mute ${dark ? 'on-dark' : ''}`} onClick={onToggle} aria-label={muted ? 'Turn sound on' : 'Turn sound off'} aria-pressed={muted}>
      <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5z" fill="currentColor" />
        {muted ? <path d="M16 9.5l5 5M21 9.5l-5 5" /> : <path d="M15.5 9a4 4 0 010 6M18 6.5a7.5 7.5 0 010 11" />}
      </svg>
    </button>
  );
}

export function BackButton({ onBack, dark }: { onBack: () => void; dark?: boolean }) {
  return (
    <button className={`chrome-btn back ${dark ? 'on-dark' : ''}`} onClick={onBack} aria-label="Back to the gifts">
      <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
        <path d="M14.5 5.5L8 12l6.5 6.5" />
      </svg>
    </button>
  );
}
