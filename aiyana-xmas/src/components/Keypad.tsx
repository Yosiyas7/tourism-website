import { tap } from '../lib/audio';

const KEYS = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '', '0', 'DEL'];

export function Keypad({ onDigit, onDelete, disabled }: { onDigit: (d: string) => void; onDelete: () => void; disabled?: boolean }) {
  return (
    <div className="keypad">
      {KEYS.map((k, i) =>
        k === '' ? (
          <span key={i} />
        ) : (
          <button
            key={i}
            className={`key ${k === 'DEL' ? 'key-del' : ''}`}
            disabled={disabled}
            onClick={() => {
              tap(k === 'DEL' ? 440 : 600 + Number(k) * 30);
              k === 'DEL' ? onDelete() : onDigit(k);
            }}
          >
            {k}
          </button>
        ),
      )}
    </div>
  );
}
