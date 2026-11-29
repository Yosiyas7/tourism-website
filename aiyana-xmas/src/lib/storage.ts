const KEY = 'ay-xmas-v1';

export interface Progress {
  unlocked: boolean;
  introSeen: boolean;
  done: { quiz1: boolean; quiz2: boolean; jokes: boolean };
  jokesOpened: number[];
  muted: boolean;
}

export const freshProgress = (): Progress => ({
  unlocked: false,
  introSeen: false,
  done: { quiz1: false, quiz2: false, jokes: false },
  jokesOpened: [],
  muted: false,
});

export function loadProgress(): Progress {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return freshProgress();
    const p = JSON.parse(raw);
    const f = freshProgress();
    return { ...f, ...p, done: { ...f.done, ...(p.done ?? {}) } };
  } catch {
    return freshProgress();
  }
}

export function saveProgress(p: Progress) {
  try {
    localStorage.setItem(KEY, JSON.stringify(p));
  } catch {
    /* private mode or blocked storage: the site still works, it just won't resume */
  }
}
