import { useMemo } from 'react';

/** Soft falling sparkle. Pure CSS animation, so it costs nothing while off-screen. */
export function Sparkles({ count = 16 }: { count?: number }) {
  const bits = useMemo(
    () => Array.from({ length: count }, () => ({
      left: Math.random() * 100,
      size: 4 + Math.random() * 6,
      delay: -Math.random() * 12,
      dur: 9 + Math.random() * 8,
      gold: Math.random() < 0.4,
    })),
    [count],
  );
  return (
    <div className="sparkles" aria-hidden>
      {bits.map((b, i) => (
        <i key={i} className={b.gold ? 'gold' : ''} style={{ left: `${b.left}%`, width: b.size, height: b.size, animationDelay: `${b.delay}s`, animationDuration: `${b.dur}s` }} />
      ))}
    </div>
  );
}
