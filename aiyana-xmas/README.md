# Christmas hunt site

Phone-first single page: PIN, matrix intro, gift hub, two quizzes, inside-jokes board, word heart, wax-sealed letter.

## Run it

```
npm install
npm run dev      # local preview
npm run build    # output in dist/
```

## Changing the words

Every word, the PIN, quiz answers, jokes, the heart words and the letter live in one file.

- `src/content.json` is a harmless sample that is safe to commit.
- `src/content.local.json` is the real one. It is git-ignored and wins whenever it exists.
  Keep it out of any public repo. In a private repo you can rename it to `content.json` instead.

## Assets to drop in

| File | Notes |
| --- | --- |
| `public/audio/rather-be.m4a` | Starts on the Open button. The site stays silent until this file exists. |
| `public/mascot/*.png` | Optional. Replaces the drawn pups: add `"image": { "wave": "mascot/jj-wave.png", "shake": ..., "happy": ..., "heart": ... }` to a mascot in the content file. |
| `public/photos/*.webp` | Optional photos for quiz 2: write an option as `{ "text": "Wedding day", "image": "photos/wedding.webp" }`. |

Mascot fur colours are in the content file under `mascots`.

## Going live on Netlify

1. Put the real content, the song and any art in place, then `npm run build`.
2. Drag the `dist/` folder onto https://app.netlify.com/drop. That keeps the real words off GitHub.
3. In Site settings, change the site name to something random (for example `ay-xmas-7k2q`).
4. `npm run qr -- https://<your-site>.netlify.app` writes `qr/qr-card.svg` for the printed card.

`netlify.toml` and `robots.txt` already tell search engines to stay away. The PIN is a game, not a lock: anyone with the link can read it in the page source, so don't share the link.
