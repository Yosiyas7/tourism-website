import { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { content } from '../content';
import { MatrixRain, type Shape } from '../components/MatrixRain';
import { Heart } from '../components/Heart';

/** About 12 s: rain, 3-2-1, the words, a heart, then out. */
export function MatrixIntro({ canSkip, onDone }: { canSkip: boolean; onDone: () => void }) {
  const reduce = useReducedMotion();
  const steps = useMemo(() => {
    const s: { shape: Shape; ms: number }[] = [{ shape: null, ms: 1300 }];
    content.intro.countdown.forEach((text) => s.push({ shape: { kind: 'text', text }, ms: 1000 }));
    content.intro.words.forEach((text) => s.push({ shape: { kind: 'text', text }, ms: 1600 }));
    s.push({ shape: { kind: 'heart' }, ms: 2300 }, { shape: null, ms: 700 });
    return s;
  }, []);
  const [i, setI] = useState(0);

  useEffect(() => {
    if (i >= steps.length) {
      onDone();
      return;
    }
    const t = window.setTimeout(() => setI((n) => n + 1), steps[i].ms);
    return () => window.clearTimeout(t);
  }, [i, steps, onDone]);

  const shape = steps[Math.min(i, steps.length - 1)].shape;

  return (
    <div className="screen intro" onClick={canSkip ? onDone : undefined}>
      {reduce ? (
        <AnimatePresence mode="wait">
          <motion.div key={i} className="intro-plain" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.3 }}>
            {shape?.kind === 'text' ? shape.text : shape?.kind === 'heart' ? <Heart size={160} fill="#FF4FA3" /> : null}
          </motion.div>
        </AnimatePresence>
      ) : (
        <MatrixRain shape={shape} />
      )}
      {canSkip && <p className="skip">{content.intro.skip}</p>}
    </div>
  );
}
