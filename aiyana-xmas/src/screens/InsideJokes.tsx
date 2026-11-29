import { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { content } from '../content';
import { FlipCard } from '../components/FlipCard';
import { tap } from '../lib/audio';

function Bouquet() {
  const blooms: [number, number, string][] = [
    [60, 34, '#FF4FA3'], [36, 50, '#FF8CC6'], [84, 50, '#C2185B'], [48, 70, '#FFF6E8'], [74, 72, '#FF8CC6'], [60, 54, '#C9A24A'],
  ];
  return (
    <svg className="bouquet" viewBox="0 0 120 170" width="120" height="170" aria-hidden>
      <path d="M60 150 40 70M60 150 60 60M60 150 82 70" stroke="#7C9A6B" strokeWidth="3" strokeLinecap="round" fill="none" />
      {blooms.map(([x, y, col], i) => (
        <g key={i} transform={`translate(${x} ${y})`}>
          {[0, 72, 144, 216, 288].map((a) => <ellipse key={a} cx="0" cy="-9" rx="6.5" ry="9" fill={col} transform={`rotate(${a})`} />)}
          <circle r="4.5" fill={col === '#C9A24A' ? '#FFF6E8' : '#C9A24A'} />
        </g>
      ))}
      <path d="M34 92 60 164 86 92Q60 108 34 92z" fill="#FFF6E8" stroke="#F7A8C8" strokeWidth="2" />
      <path d="M48 128q12 8 24 0" stroke="#C2185B" strokeWidth="4" fill="none" strokeLinecap="round" />
    </svg>
  );
}

export function InsideJokes({ opened, onOpen }: { opened: number[]; onOpen: (i: number) => void }) {
  const c = content.jokes;
  const [active, setActive] = useState<number | null>(null);
  const [flipped, setFlipped] = useState(false);
  const half = Math.ceil(c.pills.length / 2);
  const tilt = useMemo(() => c.pills.map(() => ({ r: Math.random() * 12 - 6, y: Math.random() * 10 - 5 })), [c.pills]);
  const done = opened.length >= Math.min(c.needed, c.pills.length);

  useEffect(() => {
    if (active === null) return;
    const t = window.setTimeout(() => setFlipped(true), 180);
    return () => window.clearTimeout(t);
  }, [active]);

  const open = (i: number) => {
    tap(560 + (i % 7) * 40);
    setFlipped(false);
    setActive(i);
    onOpen(i);
  };

  const pill = (i: number) => (
    <motion.button
      key={i}
      className={`pill ${opened.includes(i) ? 'is-lit' : ''}`}
      style={{ rotate: tilt[i].r, y: tilt[i].y }}
      initial={{ scale: 0 }}
      animate={{ scale: 1 }}
      transition={{ type: 'spring', stiffness: 320, damping: 16, delay: i * 0.04 }}
      whileTap={{ scale: 0.9 }}
      onClick={() => open(i)}
    >
      {c.pills[i].pill}
    </motion.button>
  );

  return (
    <div className="screen soft jokes">
      <p className="eyebrow">{c.title}</p>
      <p className="hint">{done ? c.done : c.hint.replace('{needed}', String(c.needed))}</p>
      <div className="pill-cloud">{c.pills.slice(0, half).map((_, i) => pill(i))}</div>
      <Bouquet />
      <div className="pill-cloud">{c.pills.slice(half).map((_, i) => pill(i + half))}</div>
      <p className="count">{opened.length} / {c.pills.length}</p>

      <AnimatePresence>
        {active !== null && (
          <motion.div className="overlay" initial={{ opacity: 0 }} animate={{ opacity: 1, pointerEvents: "auto" }} exit={{ opacity: 0, pointerEvents: "none", transition: { duration: 0.15 } }} onClick={() => setActive(null)}>
            <motion.div initial={{ scale: 0.6 }} animate={{ scale: 1 }} exit={{ scale: 0.8, opacity: 0 }} transition={{ type: 'spring', stiffness: 340, damping: 22 }} onClick={(e) => e.stopPropagation()}>
              <FlipCard
                className="joke-flip"
                flipped={flipped}
                front={<div className="card joke-card joke-front"><p className="display">{c.pills[active].pill}</p></div>}
                back={
                  <div className="card joke-card">
                    <p className="eyebrow">{c.pills[active].pill}</p>
                    <p className="joke-text">{c.pills[active].card}</p>
                    <button className="btn btn-soft" onClick={() => { tap(); setActive(null); }}>{c.close}</button>
                  </div>
                }
              />
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
