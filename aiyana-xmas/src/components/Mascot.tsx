import { content, type Pose } from '../content';
import { HEART_PATH } from './Heart';

/**
 * Original cartoon pup drawn in SVG. To use real art instead, put PNGs in public/mascot/
 * and set "image": { "wave": "mascot/jj-wave.png", ... } on that mascot in the content file.
 */
export function Mascot({ who = 0, pose, size = 96 }: { who?: number; pose: Pose; size?: number }) {
  const m = content.mascots[who % content.mascots.length];
  const img = m.image?.[pose];
  if (img) {
    return <img className={`mascot mascot-${pose}`} src={`${import.meta.env.BASE_URL}${img}`} width={size} height={size} alt={m.name} />;
  }
  const dark = '#2B1A1F';
  return (
    <svg className={`mascot mascot-${pose}`} width={size} height={size} viewBox="0 0 120 120" role="img" aria-label={m.name}>
      {/* tail */}
      <path d="M86 96c12-2 16-12 12-20" fill="none" stroke={m.fur} strokeWidth="9" strokeLinecap="round" className="mascot-tail" />
      {/* body */}
      <ellipse cx="60" cy="97" rx="29" ry="21" fill={m.fur} />
      <ellipse cx="60" cy="101" rx="15" ry="13" fill={m.muzzle} opacity=".7" />
      {/* paws */}
      <ellipse cx="44" cy="113" rx="9" ry="6" fill={m.muzzle} />
      <ellipse cx="76" cy="113" rx="9" ry="6" fill={m.muzzle} />
      {pose === 'wave' && (
        <g className="mascot-arm">
          <path d="M84 92 98 70" stroke={m.fur} strokeWidth="11" strokeLinecap="round" />
          <circle cx="99" cy="68" r="7" fill={m.muzzle} />
        </g>
      )}
      <g className="mascot-head">
        {/* ears */}
        <ellipse cx="29" cy="54" rx="11" ry="20" fill={m.ear} transform="rotate(18 29 54)" />
        <ellipse cx="91" cy="54" rx="11" ry="20" fill={m.ear} transform="rotate(-18 91 54)" />
        {/* fluffy head */}
        <circle cx="60" cy="50" r="31" fill={m.fur} />
        <circle cx="46" cy="24" r="10" fill={m.fur} />
        <circle cx="60" cy="19" r="11" fill={m.fur} />
        <circle cx="74" cy="24" r="10" fill={m.fur} />
        <circle cx="33" cy="64" r="9" fill={m.fur} />
        <circle cx="87" cy="64" r="9" fill={m.fur} />
        {/* muzzle */}
        <ellipse cx="60" cy="62" rx="15" ry="11.5" fill={m.muzzle} />
        <ellipse cx="60" cy="56.5" rx="5.5" ry="4" fill={dark} />
        {pose === 'happy' || pose === 'heart' ? (
          <>
            <path d="M41 49q6-8 12 0M67 49q6-8 12 0" fill="none" stroke={dark} strokeWidth="3" strokeLinecap="round" />
            <path d="M52 63q8 8 16 0" fill="none" stroke={dark} strokeWidth="2.4" strokeLinecap="round" />
            <path d="M56 66.5q4 9 8 0z" fill="#FF7FA8" />
            <circle cx="40" cy="58" r="4.5" fill="#FF8CC6" opacity=".6" />
            <circle cx="80" cy="58" r="4.5" fill="#FF8CC6" opacity=".6" />
          </>
        ) : pose === 'shake' ? (
          <>
            <path d="M42 44l9 4-9 4M78 44l-9 4 9 4" fill="none" stroke={dark} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M53 67q7-5 14 0" fill="none" stroke={dark} strokeWidth="2.4" strokeLinecap="round" />
          </>
        ) : (
          <>
            <circle cx="47" cy="47" r="4.6" fill={dark} />
            <circle cx="73" cy="47" r="4.6" fill={dark} />
            <circle cx="48.6" cy="45.4" r="1.5" fill="#fff" />
            <circle cx="74.6" cy="45.4" r="1.5" fill="#fff" />
            <path d="M53 63q7 6 14 0" fill="none" stroke={dark} strokeWidth="2.4" strokeLinecap="round" />
          </>
        )}
      </g>
      {pose === 'heart' && (
        <g className="mascot-held">
          <g transform="translate(43 78) scale(1.42)">
            <path d={HEART_PATH} fill="#FF4FA3" stroke="#C2185B" strokeWidth="1" />
          </g>
          <circle cx="45" cy="96" r="6" fill={m.muzzle} />
          <circle cx="75" cy="96" r="6" fill={m.muzzle} />
        </g>
      )}
    </svg>
  );
}

export function Pups({ pose, size = 84 }: { pose: Pose; size?: number }) {
  return (
    <div className="pups">
      {content.mascots.map((_, i) => (
        <Mascot key={i} who={i} pose={pose} size={size} />
      ))}
    </div>
  );
}
