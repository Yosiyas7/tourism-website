import { useEffect, useRef } from 'react';
import { inHeart, HEART_ASPECT } from '../lib/heart';

export type Shape = { kind: 'text'; text: string } | { kind: 'heart' } | null;

const GLYPHS = '0123456789ABCDEFGHJKLMNPQRSTUVWXYZ<>+*=#%&';
const BG = '11,7,16';

/** Build a cols×rows mask (1 = part of the shape) by drawing the shape bold on a hidden canvas. */
function buildMask(shape: Shape, cols: number, rows: number): Uint8Array | null {
  if (!shape) return null;
  const mask = new Uint8Array(cols * rows);
  if (shape.kind === 'heart') {
    const w = cols * 0.74;
    const h = w * HEART_ASPECT * 0.92; // cells are square, keep the heart's proportions
    const x0 = (cols - w) / 2;
    const y0 = (rows - h) / 2;
    for (let r = 0; r < rows; r++)
      for (let c = 0; c < cols; c++)
        if (inHeart((c + 0.5 - x0) / w, (r + 0.5 - y0) / h)) mask[r * cols + c] = 1;
    return mask;
  }
  const S = 4; // supersample so thin strokes survive
  const cv = document.createElement('canvas');
  cv.width = cols * S;
  cv.height = rows * S;
  const g = cv.getContext('2d', { willReadFrequently: true })!;
  const short = shape.text.length <= 2;
  const stretch = short ? 1.15 : 1.7;
  g.font = '900 100px Arial Black, Arial, Helvetica, sans-serif';
  const targetW = cv.width * (short ? 0.42 : 0.92);
  const size = Math.min((100 * targetW) / g.measureText(shape.text).width, (cv.height * 0.5) / stretch);
  g.font = `900 ${size}px Arial Black, Arial, Helvetica, sans-serif`;
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillStyle = '#fff';
  g.translate(cv.width / 2, cv.height / 2);
  g.scale(1, stretch);
  g.fillText(shape.text, 0, 0);
  const data = g.getImageData(0, 0, cv.width, cv.height).data;
  for (let r = 0; r < rows; r++)
    for (let c = 0; c < cols; c++) {
      const px = (r * S + S / 2) * cv.width + c * S + S / 2;
      if (data[px * 4 + 3] > 110) mask[r * cols + c] = 1;
    }
  return mask;
}

/**
 * Falling characters. Cells inside the current shape light up as drops pass through and the
 * drops slow down there, so the word grows out of the rain instead of sitting on top of it.
 */
export function MatrixRain({ shape }: { shape: Shape }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const shapeRef = useRef<Shape>(shape);
  const dirty = useRef(true);
  if (shapeRef.current !== shape) {
    shapeRef.current = shape;
    dirty.current = true;
  }

  useEffect(() => {
    const cv = ref.current!;
    const g = cv.getContext('2d')!;
    let cols = 0, rows = 0, cell = 10, W = 0, H = 0;
    let drops = new Float32Array(0), speed = new Float32Array(0);
    let lit = new Float32Array(0), glyph = new Uint8Array(0);
    let mask: Uint8Array | null = null;
    let raf = 0, last = 0;

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      W = cv.clientWidth;
      H = cv.clientHeight;
      cv.width = Math.round(W * dpr);
      cv.height = Math.round(H * dpr);
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      cell = Math.max(7, Math.min(13, W / 50));
      cols = Math.ceil(W / cell);
      rows = Math.ceil(H / cell);
      drops = Float32Array.from({ length: cols }, () => -Math.random() * rows);
      speed = Float32Array.from({ length: cols }, () => 14 + Math.random() * 22);
      lit = new Float32Array(cols * rows);
      glyph = Uint8Array.from({ length: cols * rows }, () => Math.random() * GLYPHS.length);
      g.fillStyle = `rgb(${BG})`;
      g.fillRect(0, 0, W, H);
      dirty.current = true;
    };

    const frame = (now: number) => {
      raf = requestAnimationFrame(frame);
      const dt = Math.min(0.05, (now - last) / 1000 || 0.016);
      last = now;
      if (dirty.current) {
        mask = buildMask(shapeRef.current, cols, rows);
        dirty.current = false;
      }
      g.fillStyle = `rgba(${BG},0.16)`;
      g.fillRect(0, 0, W, H);
      g.font = `700 ${cell}px "Space Mono", ui-monospace, Menlo, monospace`;
      g.textAlign = 'center';
      g.textBaseline = 'top';

      for (let c = 0; c < cols; c++) {
        const r = Math.floor(drops[c]);
        let slow = 1;
        if (r >= 0 && r < rows) {
          const i = r * cols + c;
          if (mask?.[i]) {
            lit[i] = 1;
            slow = 0.45;
          }
          g.fillStyle = '#FF8CC6';
          g.fillText(GLYPHS[(Math.random() * GLYPHS.length) | 0], c * cell + cell / 2, r * cell);
        }
        drops[c] += speed[c] * slow * dt;
        if (drops[c] > rows + 4) {
          drops[c] = -Math.random() * 12;
          speed[c] = 14 + Math.random() * 22;
        }
      }

      for (let i = 0; i < lit.length; i++) {
        if (mask?.[i]) lit[i] = Math.min(1, lit[i] + dt * Math.random() * 2.6);
        else if (lit[i] > 0) lit[i] = Math.max(0, lit[i] - dt * 2.8);
        const v = lit[i];
        if (v < 0.04) continue;
        const x = (i % cols) * cell, y = ((i / cols) | 0) * cell;
        if (Math.random() < 0.03) glyph[i] = (Math.random() * GLYPHS.length) | 0;
        g.fillStyle = `rgb(${BG})`;
        g.fillRect(x, y, cell, cell);
        g.fillStyle = `rgba(255,79,163,${0.38 * v})`;
        g.fillRect(x, y, cell, cell);
        g.fillStyle = `rgba(255,236,245,${v})`;
        g.fillText(GLYPHS[glyph[i]], x + cell / 2, y);
      }
    };

    const start = () => {
      cancelAnimationFrame(raf);
      last = performance.now();
      raf = requestAnimationFrame(frame);
    };
    const onVis = () => (document.hidden ? cancelAnimationFrame(raf) : start());

    resize();
    start();
    window.addEventListener('resize', resize);
    document.addEventListener('visibilitychange', onVis);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('resize', resize);
      document.removeEventListener('visibilitychange', onVis);
    };
  }, []);

  return <canvas ref={ref} className="matrix-canvas" />;
}
