import { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { content, optImage, optText } from '../content';
import { FlipCard } from '../components/FlipCard';
import { HeartBurst } from '../components/HeartBurst';
import { Tree } from './QuizKnowYos';
import { tap } from '../lib/audio';

export function QuizYosPick({ onDone, onBack }: { onDone: () => void; onBack: () => void }) {
  const c = content.quiz2;
  const total = c.questions.length;
  const [i, setI] = useState(0);
  const [picked, setPicked] = useState<number | null>(null);
  const [matches, setMatches] = useState(0);
  const finished = i >= total;
  const q = c.questions[Math.min(i, total - 1)];
  const isMatch = picked !== null && optText(q.options[picked]) === optText(q.options[q.pick]);
  const photoGrid = q.options.every((o) => optImage(o));

  const pick = (n: number) => {
    if (picked !== null) return;
    const match = optText(q.options[n]) === optText(q.options[q.pick]);
    tap(match ? 880 : 520);
    setPicked(n);
    if (match) setMatches((m) => m + 1);
  };

  const next = () => {
    tap();
    setPicked(null);
    if (i + 1 >= total) onDone();
    setI(i + 1);
  };

  if (finished) {
    return (
      <div className="screen soft quiz">
        <motion.div className="card score-card" initial={{ scale: 0.7, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ type: 'spring', stiffness: 260, damping: 18 }}>
          <Tree />
          <p className="display card-text">{c.end.replace('{n}', String(matches)).replace('{total}', String(total))}</p>
          <button className="btn" onClick={() => { tap(); onBack(); }}>{c.back}</button>
        </motion.div>
      </div>
    );
  }

  return (
    <div className="screen soft quiz">
      <p className="eyebrow">{c.title}</p>
      <div className="dots">{c.questions.map((_, n) => <i key={n} className={n < i ? 'past' : n === i ? 'now' : ''} />)}</div>
      <AnimatePresence mode="wait">
        <motion.div key={i} className="quiz-body" initial={{ x: 40, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: -40, opacity: 0 }} transition={{ duration: 0.25 }}>
          <h2 className="display question">{q.q}</h2>
          <FlipCard
            flipped={picked !== null}
            front={
              <div className={`options ${photoGrid ? 'photo-grid' : ''}`}>
                {q.options.map((o, n) => (
                  <motion.button key={n} className="option" whileTap={{ scale: 0.96 }} onClick={() => pick(n)} tabIndex={picked !== null ? -1 : 0}>
                    {optImage(o) && <img src={`${import.meta.env.BASE_URL}${optImage(o)}`} alt="" loading="lazy" />}
                    <span>{optText(o)}</span>
                  </motion.button>
                ))}
              </div>
            }
            back={
              <div className="card pick-card">
                {isMatch && <span className="badge">{c.match}</span>}
                <p className="eyebrow">{c.pickLabel}</p>
                {optImage(q.options[q.pick]) && <img src={`${import.meta.env.BASE_URL}${optImage(q.options[q.pick])}`} alt="" />}
                <p className="display pick-text">{optText(q.options[q.pick])}</p>
                <p className="note">{q.note}</p>
                <button className="btn" onClick={next} tabIndex={picked === null ? -1 : 0}>{i + 1 >= total ? c.finish : c.next}</button>
                {isMatch && <HeartBurst />}
              </div>
            }
          />
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
