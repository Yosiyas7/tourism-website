import sample from './content.json';

export type Option = string | { text: string; image?: string };

export interface Content {
  mascots: { name: string; fur: string; ear: string; muzzle: string; image?: Partial<Record<Pose, string>> }[];
  pin: {
    code: string;
    heading: string;
    hint: string;
    special: Record<string, string>;
    wrong: string;
    retry: string;
    right: string;
    open: string;
  };
  intro: { countdown: string[]; words: string[]; skip: string };
  hub: { title: string; sub: string; gifts: { quiz1: string; quiz2: string; jokes: string; heart: string }; locked: string };
  quiz1: {
    title: string;
    questions: { q: string; correct: string; others: string[]; reveal: string }[];
    titles: { min: number; text: string }[];
    next: string;
    finish: string;
    back: string;
  };
  quiz2: {
    title: string;
    questions: { q: string; options: Option[]; pick: number; note: string }[];
    pickLabel: string;
    match: string;
    end: string;
    next: string;
    finish: string;
    back: string;
  };
  jokes: { title: string; hint: string; needed: number; done: string; close: string; pills: { pill: string; card: string }[] };
  heart: { title: string; words: string[]; more: string };
  mail: { title: string; tap: string; seal: string; letter: string[]; showAll: string; next: string };
  final: { title: string; sub: string; replay: string };
}

export type Pose = 'wave' | 'shake' | 'happy' | 'heart';

// content.local.json (git-ignored) wins over the sample when it exists.
const local = import.meta.glob('./content.local.json', { eager: true, import: 'default' });
export const content = (Object.values(local)[0] ?? sample) as Content;

export const optText = (o: Option) => (typeof o === 'string' ? o : o.text);
export const optImage = (o: Option) => (typeof o === 'string' ? undefined : o.image);
