/** x = 16 sin³t, y = 13 cos t − 5 cos 2t − 2 cos 3t − cos 4t, normalised to a 0..1 box (y down). */
const RAW: [number, number][] = [];
for (let i = 0; i < 240; i++) {
  const t = (i / 240) * Math.PI * 2;
  RAW.push([
    16 * Math.sin(t) ** 3,
    -(13 * Math.cos(t) - 5 * Math.cos(2 * t) - 2 * Math.cos(3 * t) - Math.cos(4 * t)),
  ]);
}
const xs = RAW.map((p) => p[0]);
const ys = RAW.map((p) => p[1]);
const minX = Math.min(...xs), maxX = Math.max(...xs);
const minY = Math.min(...ys), maxY = Math.max(...ys);
export const HEART: [number, number][] = RAW.map(([x, y]) => [
  (x - minX) / (maxX - minX),
  (y - minY) / (maxY - minY),
]);
export const HEART_ASPECT = (maxY - minY) / (maxX - minX);

/** Is the point (0..1, 0..1) inside the heart? */
export function inHeart(x: number, y: number): boolean {
  let inside = false;
  for (let i = 0, j = HEART.length - 1; i < HEART.length; j = i++) {
    const [xi, yi] = HEART[i];
    const [xj, yj] = HEART[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}
