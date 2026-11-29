export const HEART_PATH =
  'M12 21C5.2 15.4 2 11.6 2 7.8 2 4.9 4.3 3 6.9 3c2 0 3.9 1 5.1 2.9C13.2 4 15.1 3 17.1 3 19.7 3 22 4.9 22 7.8c0 3.8-3.2 7.6-10 13.2z';

export function Heart({ size = 24, fill = 'currentColor', stroke, className }: { size?: number; fill?: string; stroke?: string; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" className={className} aria-hidden>
      <path d={HEART_PATH} fill={fill} stroke={stroke} strokeWidth={stroke ? 1.6 : 0} strokeLinejoin="round" />
    </svg>
  );
}
