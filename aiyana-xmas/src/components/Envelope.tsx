/** CSS 3D envelope: the seal splits, the flap swings back on X, the letter slides up. */
export function Envelope({ open, seal, onTap }: { open: boolean; seal: string; onTap: () => void }) {
  return (
    <button className={`envelope ${open ? 'is-open' : ''}`} onClick={onTap} aria-label="Open the envelope">
      <span className="env-back" />
      <span className="env-letter"><i /><i /><i /><i /></span>
      <span className="env-front" />
      <span className="env-flap" />
      <span className="env-seal">
        <span className="seal-half seal-l"><b>{seal}</b></span>
        <span className="seal-half seal-r"><b>{seal}</b></span>
      </span>
    </button>
  );
}
