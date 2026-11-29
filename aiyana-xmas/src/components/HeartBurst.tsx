import { motion } from 'framer-motion';
import { Heart } from './Heart';

const COLOURS = ['#FF4FA3', '#C2185B', '#FF8CC6', '#C9A24A'];

/** A one-off burst of hearts from the centre of its (relative) parent. Remount with a new key to replay. */
export function HeartBurst({ count = 14 }: { count?: number }) {
  return (
    <div className="burst" aria-hidden>
      {Array.from({ length: count }, (_, i) => {
        const a = (i / count) * Math.PI * 2 + Math.random() * 0.5;
        const d = 70 + Math.random() * 90;
        return (
          <motion.span
            key={i}
            initial={{ x: 0, y: 0, scale: 0.2, opacity: 1 }}
            animate={{ x: Math.cos(a) * d, y: Math.sin(a) * d - 30, scale: 1, opacity: 0, rotate: Math.random() * 80 - 40 }}
            transition={{ duration: 0.9 + Math.random() * 0.4, ease: 'easeOut' }}
          >
            <Heart size={14 + Math.random() * 14} fill={COLOURS[i % COLOURS.length]} />
          </motion.span>
        );
      })}
    </div>
  );
}
