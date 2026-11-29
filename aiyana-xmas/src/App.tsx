import { useCallback, useEffect, useState } from 'react';
import { AnimatePresence, MotionConfig, motion } from 'framer-motion';
import { content } from './content';
import { freshProgress, loadProgress, saveProgress, type Progress } from './lib/storage';
import { initAudio, setMuted, startMusic, stopMusic, tap } from './lib/audio';
import { BackButton, MuteButton } from './components/MuteButton';
import { Pin } from './screens/Pin';
import { MatrixIntro } from './screens/MatrixIntro';
import { Hub } from './screens/Hub';
import { QuizKnowYos } from './screens/QuizKnowYos';
import { QuizYosPick } from './screens/QuizYosPick';
import { InsideJokes } from './screens/InsideJokes';
import { WordHeart } from './screens/WordHeart';
import { Mail } from './screens/Mail';
import { Final } from './screens/Final';

type Screen = 'pin' | 'intro' | 'hub' | 'quiz1' | 'quiz2' | 'jokes' | 'heart' | 'mail' | 'final';
const DARK: Screen[] = ['intro', 'heart'];
const SUB: Screen[] = ['quiz1', 'quiz2', 'jokes', 'heart', 'mail', 'final'];

export function App() {
  const [progress, setProgress] = useState<Progress>(loadProgress);
  // A refresh or swipe-away after the PIN lands back on the hub, never the PIN.
  const [screen, setScreen] = useState<Screen>(() => (progress.unlocked ? 'hub' : 'pin'));

  const update = useCallback((fn: (p: Progress) => Progress) => {
    setProgress((p) => {
      const next = fn(p);
      saveProgress(next);
      return next;
    });
  }, []);

  useEffect(() => {
    initAudio(progress.muted);
    if (!progress.unlocked) return;
    // Resumed session: the browser needs a fresh tap before it will play anything.
    const kick = () => startMusic();
    window.addEventListener('pointerdown', kick, { once: true });
    return () => window.removeEventListener('pointerdown', kick);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const unlock = () => {
    startMusic(); // must run inside this tap for iPhone to allow it
    tap(880);
    update((p) => ({ ...p, unlocked: true }));
    setScreen('intro');
  };

  const introDone = useCallback(() => {
    update((p) => ({ ...p, introSeen: true }));
    setScreen('hub');
  }, [update]);

  const markDone = (g: keyof Progress['done']) => update((p) => (p.done[g] ? p : { ...p, done: { ...p.done, [g]: true } }));

  const openJoke = (i: number) =>
    update((p) => (p.jokesOpened.includes(i) ? p : { ...p, jokesOpened: [...p.jokesOpened, i] }));

  const replay = () => {
    stopMusic();
    const fresh = { ...freshProgress(), muted: progress.muted };
    saveProgress(fresh);
    setProgress(fresh);
    setScreen('pin');
  };

  const toggleMute = () => {
    const muted = !progress.muted;
    setMuted(muted);
    update((p) => ({ ...p, muted }));
  };

  const toHub = () => setScreen('hub');
  const dark = DARK.includes(screen);

  let view;
  switch (screen) {
    case 'pin': view = <Pin onUnlock={unlock} />; break;
    case 'intro': view = <MatrixIntro canSkip={progress.introSeen} onDone={introDone} />; break;
    case 'hub': view = <Hub done={progress.done} onOpen={setScreen} />; break;
    case 'quiz1': view = <QuizKnowYos onDone={() => markDone('quiz1')} onBack={toHub} />; break;
    case 'quiz2': view = <QuizYosPick onDone={() => markDone('quiz2')} onBack={toHub} />; break;
    case 'jokes': view = <InsideJokes opened={progress.jokesOpened} onOpen={openJoke} />; break;
    case 'heart': view = <WordHeart onMore={() => setScreen('mail')} />; break;
    case 'mail': view = <Mail onNext={() => setScreen('final')} />; break;
    case 'final': view = <Final onReplay={replay} />; break;
  }

  // The jokes gift is done once enough pills have been opened.
  useEffect(() => {
    if (progress.jokesOpened.length >= Math.min(content.jokes.needed, content.jokes.pills.length)) markDone('jokes');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [progress.jokesOpened.length]);

  return (
    <MotionConfig reducedMotion="user">
      <div className="stage">
        <AnimatePresence mode="wait">
          <motion.div key={screen} className="stage-layer" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.3 }}>
            {view}
          </motion.div>
        </AnimatePresence>
        {SUB.includes(screen) && <BackButton onBack={() => { tap(); toHub(); }} dark={dark} />}
        {screen !== 'pin' && <MuteButton muted={progress.muted} onToggle={toggleMute} dark={dark} />}
      </div>
    </MotionConfig>
  );
}
