import { useEffect, useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import { content } from '../content';
import { Envelope } from '../components/Envelope';
import { buzz, tap } from '../lib/audio';

const CPS = 40;

export function Mail({ onNext }: { onNext: () => void }) {
  const c = content.mail;
  const [stage, setStage] = useState<'slot' | 'opening' | 'letter'>('slot');
  const full = useMemo(() => c.letter.join('\n'), [c.letter]);
  const [shown, setShown] = useState(0);
  const typed = shown >= full.length;

  useEffect(() => {
    if (stage !== 'opening') return;
    const t = window.setTimeout(() => setStage('letter'), 2700);
    return () => window.clearTimeout(t);
  }, [stage]);

  useEffect(() => {
    if (stage !== 'letter' || typed) return;
    const t = window.setInterval(() => setShown((n) => Math.min(full.length, n + 1)), 1000 / CPS);
    return () => window.clearInterval(t);
  }, [stage, typed, full.length]);

  if (stage === 'letter') {
    const lines = full.slice(0, shown).split('\n');
    return (
      <div className="screen mail letter-view" onClick={() => setShown(full.length)}>
        <motion.div className="paper" initial={{ scaleY: 0.15, opacity: 0, y: 80 }} animate={{ scaleY: 1, opacity: 1, y: 0 }} transition={{ duration: 0.9, ease: [0.2, 0.8, 0.2, 1] }}>
          {/* invisible full text reserves the height so nothing jumps while typing */}
          <div className="letter-size" aria-hidden>{c.letter.map((l, i) => <p key={i}>{l}</p>)}</div>
          <div className="letter-typed">{lines.map((l, i) => <p key={i}>{l}{i === lines.length - 1 && !typed && <i className="caret" />}</p>)}</div>
        </motion.div>
        {typed ? (
          <motion.button className="btn" initial={{ opacity: 0 }} animate={{ opacity: 1 }} onClick={(e) => { e.stopPropagation(); tap(); onNext(); }}>{c.next}</motion.button>
        ) : (
          <p className="hint">{c.showAll}</p>
        )}
      </div>
    );
  }

  return (
    <div className="screen mail">
      <h1 className="display mail-title">{c.title}</h1>
      <div className="slot-wrap">
        <div className="mail-slot"><span /></div>
        <motion.div className="env-drop" initial={{ y: -230 }} animate={{ y: stage === 'opening' ? 96 : 0 }} transition={stage === 'opening' ? { duration: 0.5, ease: 'easeOut' } : { type: 'spring', stiffness: 38, damping: 11, delay: 0.5 }}>
          <Envelope
            open={stage === 'opening'}
            seal={c.seal}
            onTap={() => {
              if (stage !== 'slot') return;
              tap(260);
              buzz(30);
              setStage('opening');
            }}
          />
        </motion.div>
      </div>
      <motion.p className="hint" animate={{ opacity: stage === 'slot' ? [0.4, 1, 0.4] : 0 }} transition={{ duration: 2.2, repeat: Infinity }}>{c.tap}</motion.p>
    </div>
  );
}
