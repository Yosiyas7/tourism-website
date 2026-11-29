import { motion } from 'framer-motion';

const PALETTE = [
  { box: '#FF8CC6', lid: '#FF4FA3', ribbon: '#FFF6E8' },
  { box: '#FFF6E8', lid: '#FBE3C4', ribbon: '#C2185B' },
  { box: '#C2185B', lid: '#8E1B2B', ribbon: '#C9A24A' },
  { box: '#C9A24A', lid: '#B38B36', ribbon: '#8E1B2B' },
];

export function GiftBox({ index, label, done, locked, lockedLabel, onOpen }: {
  index: number; label: string; done?: boolean; locked?: boolean; lockedLabel?: string; onOpen: () => void;
}) {
  const c = PALETTE[index % PALETTE.length];
  return (
    <motion.button
      className={`gift ${locked ? 'is-locked' : ''}`}
      whileTap={{ scale: 0.93 }}
      animate={locked ? {} : { y: [0, -4, 0] }}
      transition={{ y: { duration: 2.6 + index * 0.3, repeat: Infinity, ease: 'easeInOut' }, scale: { type: 'spring', stiffness: 500, damping: 18 } }}
      onClick={onOpen}
      aria-disabled={locked}
    >
      <svg viewBox="0 0 120 110" className="gift-art" aria-hidden>
        <rect x="16" y="44" width="88" height="60" rx="8" fill={c.box} />
        <rect x="52" y="44" width="16" height="60" fill={c.ribbon} />
        <rect x="10" y="30" width="100" height="20" rx="7" fill={c.lid} />
        <rect x="52" y="30" width="16" height="20" fill={c.ribbon} />
        <path d="M60 30c-6-16-28-18-26-6 1 8 16 8 26 6zM60 30c6-16 28-18 26-6-1 8-16 8-26 6z" fill={c.ribbon} stroke={c.lid} strokeWidth="1.5" />
        <circle cx="60" cy="29" r="5" fill={c.ribbon} stroke={c.lid} strokeWidth="1.5" />
        {locked && <rect x="8" y="66" width="104" height="14" rx="3" fill="#8E1B2B" transform="rotate(-8 60 73)" />}
      </svg>
      {done && (
        <motion.span className="gift-tick" initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: 'spring', stiffness: 400, damping: 14 }}>
          <svg viewBox="0 0 24 24" width="18" height="18"><path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="#fff" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" /></svg>
        </motion.span>
      )}
      <span className="gift-label">{locked ? lockedLabel : label}</span>
    </motion.button>
  );
}
