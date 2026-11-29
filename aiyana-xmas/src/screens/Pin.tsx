import { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { content } from '../content';
import { Keypad } from '../components/Keypad';
import { Heart } from '../components/Heart';
import { Pups, Mascot } from '../components/Mascot';
import { buzz, tap } from '../lib/audio';

type Result = { ok: boolean; text: string } | null;

export function Pin({ onUnlock }: { onUnlock: () => void }) {
  const c = content.pin;
  const len = c.code.length;
  const [digits, setDigits] = useState('');
  const [result, setResult] = useState<Result>(null);
  const [shake, setShake] = useState(0);

  const add = (d: string) => {
    if (result || digits.length >= len) return;
    const next = digits + d;
    setDigits(next);
    if (next.length < len) return;
    window.setTimeout(() => {
      if (next === c.code) {
        setResult({ ok: true, text: c.right });
      } else {
        buzz(60);
        setShake((s) => s + 1);
        setResult({ ok: false, text: c.special[next] ?? c.wrong });
      }
    }, 220);
  };

  const retry = () => {
    tap();
    setDigits('');
    setResult(null);
  };

  return (
    <div className="screen pin">
      <h1 className="display">{c.heading}</h1>
      <motion.div
        key={shake}
        className="slots"
        animate={shake ? { x: [0, -14, 12, -9, 7, -3, 0] } : {}}
        transition={{ duration: 0.45 }}
      >
        {Array.from({ length: len }, (_, i) => (
          <motion.span key={i} className="slot" animate={{ scale: digits.length === i + 1 ? [1, 1.25, 1] : 1 }} transition={{ duration: 0.25 }}>
            <Heart size={54} fill={i < digits.length ? '#C2185B' : '#fff'} stroke="#C2185B" />
            {i < digits.length && <b>{digits[i]}</b>}
          </motion.span>
        ))}
      </motion.div>
      <p className="hint">{c.hint}</p>
      <div className="pin-pad">
        <Mascot who={0} pose="wave" size={58} />
        <Keypad onDigit={add} onDelete={() => !result && setDigits((d) => d.slice(0, -1))} disabled={!!result} />
        <Mascot who={1} pose="wave" size={58} />
      </div>

      <AnimatePresence>
        {result && (
          <motion.div className="overlay" initial={{ opacity: 0 }} animate={{ opacity: 1, pointerEvents: "auto" }} exit={{ opacity: 0, pointerEvents: "none", transition: { duration: 0.15 } }}>
            <motion.div
              className="card pin-card"
              role="alertdialog"
              initial={{ y: 60, scale: 0.8, opacity: 0 }}
              animate={{ y: 0, scale: 1, opacity: 1 }}
              exit={{ y: 40, opacity: 0 }}
              transition={{ type: 'spring', stiffness: 380, damping: 22 }}
            >
              <Pups pose={result.ok ? 'happy' : 'shake'} size={92} />
              <p className="display card-text">{result.text}</p>
              {result.ok ? (
                <button className="btn" onClick={onUnlock}>{c.open}</button>
              ) : (
                <button className="btn btn-soft" onClick={retry}>{c.retry}</button>
              )}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
