// Usage: npm run qr -- https://your-site.netlify.app
import QRCode from 'qrcode';
import { writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const url = process.argv[2];
if (!url || !/^https:\/\//.test(url)) {
  console.error('Give the live site URL, e.g. npm run qr -- https://example.netlify.app');
  process.exit(1);
}
const svg = await QRCode.toString(url, {
  type: 'svg',
  errorCorrectionLevel: 'Q',
  margin: 4,
  color: { dark: '#000000', light: '#ffffff' },
});
const out = fileURLToPath(new URL('./qr-card.svg', import.meta.url));
writeFileSync(out, svg);
console.log(`Wrote ${out} for ${url}. Print it at 35 mm or wider.`);
