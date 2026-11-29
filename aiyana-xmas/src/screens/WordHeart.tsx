import { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { content } from '../content';
import { HEART_ASPECT, inHeart } from '../lib/heart';
import { tap } from '../lib/audio';

interface Placed { word: string; x: number; y: number; fs: number; from: { x: number; y: number; r: number }; tilt: number }

const FONT = (fs: number) => `600 ${fs}px Fredoka, system-ui, sans-serif`;
const STAGGER = 0.12;
const COLOURS = ['#FF4FA3', '#FF8CC6', '#FFD6E7', '#FFF6E8', '#C9A24A'];

/** Flow the words line by line through the heart's interior; returns null if they don't all fit at this size. */
function flow(words: string[], fs: number, W: number, H: number, g: CanvasRenderingContext2D): Omit<Placed, 'from' | 'tilt'>[] | null {
  const hw = Math.min(W * 0.96, (H * 0.9) / HEART_ASPECT);
  const hh = hw * HEART_ASPECT;
  const x0 = (W - hw) / 2, y0 = (H - hh) / 2;
  const lh = fs * 1.42, gap = fs * 0.55, pad = fs * 0.5;
  g.font = FONT(fs);
  const out: Omit<Placed, 'from' | 'tilt'>[] = [];
  let n = 0;
  for (let y = y0 + lh * 0.6; y < y0 + hh && n < words.length; y += lh) {
    // find the inside runs on this row (two at the lobes, one below)
    const runs: [number, number][] = [];
    let start: number | null = null;
    for (let x = x0; x <= x0 + hw + 2; x += 2) {
      const inside = inHeart((x - x0) / hw, (y - lh * 0.35 - y0) / hh) && inHeart((x - x0) / hw, (y + lh * 0.35 - y0) / hh);
      if (inside && start === null) start = x;
      if (!inside && start !== null) {
        runs.push([start + pad, x - pad]);
        start = null;
      }
    }
    for (const [a, b] of runs) {
      const line: { word: string; w: number }[] = [];
      let used = 0;
      while (n < words.length) {
        const w = g.measureText(words[n]).width;
        if (used + w + (line.length ? gap : 0) > b - a) break;
        used += w + (line.length ? gap : 0);
        line.push({ word: words[n++], w });
      }
      let x = a + (b - a - used) / 2;
      for (const item of line) {
        out.push({ word: item.word, x: x + item.w / 2, y, fs });
        x += item.w + gap;
      }
    }
  }
  return n >= words.length ? out : null;
}

export function WordHeart({ onMore }: { onMore: () => void }) {
  const c = content.heart;
  const reduce = useReducedMotion();
  const box = useRef<HTMLDivElement>(null);
  const [placed, setPlaced] = useState<Placed[]>([]);
  const [big, setBig] = useState<number | null>(null);
  const [landed, setLanded] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const run = async () => {
      try {
        await document.fonts.load(FONT(16));
      } catch { /* measure with the fallback face */ }
      if (cancelled || !box.current) return;
      const W = box.current.clientWidth, H = box.current.clientHeight;
      const g = document.createElement('canvas').getContext('2d')!;
      let lo = 6, hi = 30, best = flow(c.words, lo, W, H, g) ?? [];
      for (let k = 0; k < 12; k++) {
        const mid = (lo + hi) / 2;
        const r = flow(c.words, mid, W, H, g);
        if (r) { best = r; lo = mid; } else hi = mid;
      }
      setPlaced(best.map((p) => {
        const a = Math.random() * Math.PI * 2;
        return { ...p, tilt: Math.random() * 8 - 4, from: { x: W / 2 + Math.cos(a) * W * 1.1, y: H / 2 + Math.sin(a) * H * 0.9, r: Math.random() * 120 - 60 } };
      }));
    };
    run();
    return () => { cancelled = true; };
  }, [c.words]);

  useEffect(() => {
    if (!placed.length) return;
    const t = window.setTimeout(() => setLanded(true), reduce ? 900 : (placed.length * STAGGER + 1.1) * 1000);
    return () => window.clearTimeout(t);
  }, [placed, reduce]);

  return (
    <div className="screen night word-heart">
      <p className="eyebrow on-dark">{c.title}</p>
      <div className="heart-box" ref={box} onClick={() => setBig(null)}>
        {placed.map((p, i) => (
          <motion.button
            key={i}
            className="word"
            style={{ fontSize: p.fs, color: COLOURS[i % COLOURS.length], left: 0, top: 0 }}
            initial={reduce ? { x: p.x, y: p.y, opacity: 0 } : { x: p.from.x, y: p.from.y, rotate: p.from.r, opacity: 0 }}
            animate={{ x: p.x, y: p.y, rotate: big === i ? 0 : p.tilt, opacity: big !== null && big !== i ? 0.35 : 1, scale: big === i ? 2.6 : 1, zIndex: big === i ? 5 : 1 }}
            transition={{
              default: { type: 'spring', stiffness: 60, damping: 13, delay: reduce ? 0 : i * STAGGER },
              scale: { type: 'spring', stiffness: 320, damping: 18 },
              opacity: { duration: 0.4, delay: landed ? 0 : reduce ? i * 0.01 : i * STAGGER },
              rotate: { duration: 0.4, delay: landed ? 0 : i * STAGGER },
            }}
            onClick={(e) => {
              e.stopPropagation();
              tap(700);
              setBig(big === i ? null : i);
            }}
          >
            <span>{p.word}</span>
          </motion.button>
        ))}
      </div>
      <div className="heart-foot">
        <AnimatePresence>
          {landed && (
            <motion.button className="btn btn-glow" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 1.2 }} onClick={() => { tap(); onMore(); }}>
              {c.more}
            </motion.button>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}
