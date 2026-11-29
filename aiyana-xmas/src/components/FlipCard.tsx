import type { ReactNode } from 'react';

export function FlipCard({ flipped, front, back, className = '' }: { flipped: boolean; front: ReactNode; back: ReactNode; className?: string }) {
  return (
    <div className={`flip ${flipped ? 'is-flipped' : ''} ${className}`}>
      <div className="flip-inner">
        <div className="flip-face flip-front" aria-hidden={flipped}>{front}</div>
        <div className="flip-face flip-back" aria-hidden={!flipped}>{back}</div>
      </div>
    </div>
  );
}
