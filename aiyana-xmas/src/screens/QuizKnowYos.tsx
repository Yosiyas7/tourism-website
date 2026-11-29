import { useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { content } from '../content';
import { HeartBurst } from '../components/HeartBurst';
import { Mascot } from '../components/Mascot';
import { buzz, tap } from '../lib/audio';

function shuffle<T>(a: T[]): T[] {
  const b = [...a];
  for (let i = b.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [b[i], b[j]] = [b[j], b[i]];
  }
  return b;
}

export function Tree() {
  return (
    <svg className="tree" viewBox="0 0 80 96" width="72" height="86" aria-hidden>
      <rect x="35" y="78" width="10" height="14" rx="2" fill="#8E1B2B" />
      <path d="M40 6 62 38H50l16 22H52l18 22H10l18-22H14l16-22H18z" fill="#C2185B" />
      <circle cx="40" cy="8" r="5" fill="#C9A24A" />
      <circle cx="33" cy="34" r="3.2" fill="#FFD6E7" /><circle cx="48" cy="52" r="3.2" fill="#C9A24A" />
      <circle cx="30" cy="62" r="3.2" fill="#FFF6E8" /><circle cx="52" cy="72" r="3.2" fill="#FFD6E7" /><circle cx="24" cy="76" r="3.2" fill="#C9A24A" />
    </svg>
  );
}

export function QuizKnowYos({ onDone, onBack }: { onDone: () => void; onBack: () => void }) {
  const c = content.quiz1;
  const total = c.questions.length;
  const [i, setI] = useState(0);
  const [picked, setPicked] = useState<string | null>(null);
  const [score, setScore] = useState(0);
  const finished = i >= total;
  const q = c.questions[Math.min(i, total - 1)];
  const options = useMemo(() => shuffle([q.correct, ...q.others]), [q]);

  const pick = (o: string) => {
    if (picked) return;
    setPicked(o);
    if (o === q.correct) {
      tap(880);
      setScore((s) => s + 1);
    } else {
      tap(300);
      buzz(50);
    }
  };
  const next = () => {
    tap();
    setPicked(null);
    if (i + 1 >= total) onDone(); // counts as finished as soon as the score shows
    setI(i + 1);
  };

  if (finished) {
    const title = c.titles.find((t) => score >= t.min)?.text ?? '';
    return (
      <div className="screen soft quiz">
        <motion.div className="card score-card" initial={{ scale: 0.7, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ type: 'spring', stiffness: 260, damping: 18 }}>
          <Tree />
          <p className="score display">{score}<small>/{total}</small></p>
          <p className="display card-text">{title}</p>
          <button className="btn" onClick={() => { tap(); onBack(); }}>{c.back}</button>
          {score === total && <HeartBurst count={22} />}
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
          <div className="options">
            {options.map((o) => {
              const state = !picked ? '' : o === q.correct ? 'is-right' : o === picked ? 'is-wrong' : 'is-dim';
              return (
                <motion.button key={o} className={`option ${state}`} whileTap={picked ? {} : { scale: 0.96 }} onClick={() => pick(o)} disabled={!!picked}>
                  {o}
                </motion.button>
              );
            })}
            {picked === q.correct && <HeartBurst />}
          </div>
          {picked && (
            <motion.div className="reveal" initial={{ y: 16, opacity: 0 }} animate={{ y: 0, opacity: 1 }}>
              <Mascot who={i % 2} pose={picked === q.correct ? 'happy' : 'shake'} size={56} />
              <p>{q.reveal}</p>
              <button className="btn" onClick={next}>{i + 1 >= total ? c.finish : c.next}</button>
            </motion.div>
          )}
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
