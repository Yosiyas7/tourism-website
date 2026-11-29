import { useState } from 'react';
import { motion } from 'framer-motion';
import { content } from '../content';
import { GiftBox } from '../components/GiftBox';
import { Pups } from '../components/Mascot';
import { Sparkles } from '../components/Sparkles';
import { buzz, tap } from '../lib/audio';
import type { Progress } from '../lib/storage';

type Gift = 'quiz1' | 'quiz2' | 'jokes' | 'heart';

export function Hub({ done, onOpen }: { done: Progress['done']; onOpen: (g: Gift) => void }) {
  const c = content.hub;
  const allDone = done.quiz1 && done.quiz2 && done.jokes;
  const [nudge, setNudge] = useState(0);
  const gifts: Gift[] = ['quiz1', 'quiz2', 'jokes', 'heart'];

  return (
    <div className="screen hub">
      <Sparkles />
      <motion.h1 className="display hub-title" initial={{ scale: 0.6, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ type: 'spring', stiffness: 300, damping: 16 }}>
        {c.title}
      </motion.h1>
      <div className="gift-grid">
        {gifts.map((g, i) => {
          const locked = g === 'heart' && !allDone;
          return (
            <motion.div key={g} animate={locked && nudge ? { rotate: [0, -5, 5, -3, 0] } : {}} transition={{ duration: 0.4 }} {...(locked ? { 'data-n': nudge } : {})}>
              <GiftBox
                index={i}
                label={c.gifts[g]}
                done={g !== 'heart' && done[g]}
                locked={locked}
                lockedLabel={c.locked}
                onOpen={() => {
                  if (locked) {
                    buzz(40);
                    setNudge((n) => n + 1);
                    return;
                  }
                  tap(720);
                  onOpen(g);
                }}
              />
            </motion.div>
          );
        })}
      </div>
      <div className="hub-foot">
        <Pups pose="heart" size={88} />
        <p className="hint">{c.sub.replace('{names}', content.mascots.map((m) => m.name).join(' and '))}</p>
      </div>
    </div>
  );
}
