import { motion } from 'framer-motion';
import { content } from '../content';
import { Pups } from '../components/Mascot';
import { Sparkles } from '../components/Sparkles';

export function Final({ onReplay }: { onReplay: () => void }) {
  const c = content.final;
  return (
    <div className="screen mail final">
      <Sparkles count={12} />
      <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 1.2 }} className="final-body">
        <Pups pose="happy" size={96} />
        <h1 className="display">{c.title}</h1>
        <p className="final-sub">{c.sub}</p>
      </motion.div>
      <button className="link" onClick={onReplay}>{c.replay}</button>
    </div>
  );
}
