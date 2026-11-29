// Music may only start inside a tap handler on iPhone, so nothing here plays on its own.
const TARGET_VOLUME = 0.6;
const FADE_MS = 2000;

let music: HTMLAudioElement | null = null;
let started = false;
let muted = false;
let fadeTimer: number | undefined;
let ctx: AudioContext | null = null;

export function initAudio(initialMuted: boolean) {
  muted = initialMuted;
  if (music) return;
  music = new Audio(`${import.meta.env.BASE_URL}audio/rather-be.m4a`);
  music.loop = true;
  music.preload = 'auto';
  music.volume = 0;
  music.muted = muted;
  document.addEventListener('visibilitychange', () => {
    if (!music || !started) return;
    if (document.hidden) music.pause();
    else music.play().catch(() => {});
  });
}

export function startMusic() {
  if (!music || started) return;
  started = true;
  music.play().catch(() => {
    started = false; // file missing or blocked: a later tap will try again
  });
  const t0 = performance.now();
  window.clearInterval(fadeTimer);
  fadeTimer = window.setInterval(() => {
    if (!music) return;
    const k = Math.min(1, (performance.now() - t0) / FADE_MS);
    music.volume = TARGET_VOLUME * k; // ignored on iOS, where volume is hardware-only
    if (k >= 1) window.clearInterval(fadeTimer);
  }, 50);
}

export function stopMusic() {
  if (!music) return;
  window.clearInterval(fadeTimer);
  music.pause();
  music.currentTime = 0;
  music.volume = 0;
  started = false;
}

export function setMuted(m: boolean) {
  muted = m;
  if (music) music.muted = m;
}

/** Soft tap blip, synthesised so there is no extra file to load. */
export function tapSound(pitch = 660) {
  if (muted) return;
  try {
    const AC = window.AudioContext ?? (window as any).webkitAudioContext;
    if (!AC) return;
    ctx ??= new AC();
    if (ctx.state === 'suspended') ctx.resume();
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.type = 'sine';
    o.frequency.value = pitch;
    g.gain.setValueAtTime(0.08, ctx.currentTime);
    g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.12);
    o.connect(g).connect(ctx.destination);
    o.start();
    o.stop(ctx.currentTime + 0.13);
  } catch {
    /* no sound is fine */
  }
}

export function buzz(ms = 10) {
  try {
    navigator.vibrate?.(ms);
  } catch {
    /* unsupported */
  }
}

export function tap(pitch?: number) {
  tapSound(pitch);
  buzz();
}
