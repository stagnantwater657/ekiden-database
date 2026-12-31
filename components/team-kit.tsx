import { useId } from "react";
import { kitDesign, type KitDesign } from "../lib/team-kits";

type Side = "left" | "right";

const neck = "M73 9C76 61 134 61 137 9";
const outline = "L165 15C163 63 173 85 197 94L190 122L186 158L190 185L188 206L193 237Q105 249 17 237L22 206L20 185L24 158L20 122L13 94C37 85 47 63 45 15Z";
const brush = '"Yu Mincho", "Hiragino Mincho ProN", "Noto Serif CJK JP", "Kaiti SC", KaiTi, serif';
const block = '"Yu Gothic", "Hiragino Kaku Gothic ProN", "Noto Sans CJK JP", sans-serif';

function Panels({ school, id }: { school: string; id: string }) {
  const dye = `url(#${id}-dye)`;
  const shoulders = (
    <path
      d="M40 41l38-17m-38 25 40-18m-40 26 43-19m87 3-38-17m38 25-40-18m40 26-43-19"
      fill="none" stroke="#fff" strokeWidth="5"
    />
  );
  switch (school) {
    case "青山学院大":
      return <>
        {shoulders}
        <path d="M34 80Q54 105 51 245M176 80Q156 105 159 245" fill="none" stroke="#35c2d9" strokeWidth="4" />
      </>;
    case "國學院大":
      return <>
        <linearGradient id={`${id}-dye`} x2="0" y2="1">
          <stop offset=".38" stopColor="#17060a" />
          <stop offset="1" stopColor="#c10916" />
        </linearGradient>
        <path fill="#c6121d" d="M8 75L76 32H134L202 75V129L157 245H53L8 129Z" />
        <path fill={dye} d="M72 42Q34 75 74 245H136Q176 75 138 42Z" />
        {shoulders}
      </>;
    case "順天堂大":
      return <>
        <pattern id={`${id}-dye`} width="6" height="6" patternUnits="userSpaceOnUse">
          <path d="M3 0v6M0 3h6" stroke="#8cc3e8" strokeWidth="2" opacity=".1" />
        </pattern>
        <rect width="210" height="250" fill={dye} />
      </>;
    case "駒澤大":
      return <rect width="210" y="89" height="41" fill="#7045a4" />;
    case "城西大":
      return <>
        <linearGradient id={`${id}-dye`} x2="0" y2="1">
          <stop offset=".15" stopColor="#d60413" />
          <stop offset=".55" stopColor="#e75831" />
          <stop offset="1" stopColor="#ffe0c2" />
        </linearGradient>
        <rect width="210" height="250" fill={dye} />
      </>;
    case "創価大":
      return <>
        <rect x="62" width="86" height="250" fill="#0055a2" />
        <path fill="#ed2536" d="M91 0h15v250H91zM121 0h27v250h-27z" />
      </>;
    case "帝京大":
      return <path fill="#fff" d="M49 0h5v64h-5zm7 0h8v64h-8zm90 0h8v64h-8zm10 0h5v64h-5zM44 94Q46 164 26 219Q55 167 44 94M166 94Q164 164 184 219Q155 167 166 94" />;
    case "中央学院大":
      return <>
        <path fill="#1a1822" opacity=".52" d="M41 22L78 31 51 29 74 34 44 31ZM135 29L170 33 149 32 179 40 148 36ZM17 75L85 97 63 92 72 98 26 84ZM30 119L147 164 88 146 96 152ZM86 169L167 185 127 184ZM33 204L91 216 70 214 130 241Z" />
        <path fill="#fff" opacity=".55" d="M25 31L90 64 21 42ZM39 132L163 172 77 141ZM60 200L190 249 165 229Z" />
      </>;
    case "東京農業大":
      return <>
        <linearGradient id={`${id}-dye`} x2="0" y2="1">
          <stop stopColor="#134938" />
          <stop offset=".8" stopColor="#2c721f" />
        </linearGradient>
        <rect width="210" height="250" fill={dye} />
        <path fill="#204a31" opacity=".4" d="M16 153L56 170 82 104 69 233ZM98 110L132 169 117 204 145 250 87 191 106 156ZM181 198L137 230 196 216Z" />
        <path fill="#fff" d="M0 0h210v21H0zM0 90H35L30 245H0ZM210 90H175L180 245H210Z" />
      </>;
    case "山梨学院大":
      return <>
        <linearGradient id={`${id}-dye`} x2="0" y2="1">
          <stop offset=".3" stopColor="#fff" />
          <stop offset=".9" stopColor="#14141a" />
        </linearGradient>
        <path fill={dye} d="M0 85H39V246H0ZM171 85H210V246H171Z" />
      </>;
    case "大東文化大":
      return <path fill="#f0441b" d="M18 86h8v160h-8zm15 0h8v160h-8zm136 0h8v160h-8zm15 0h8v160h-8z" />;
    case "神奈川大":
      return <>
        <rect width="210" y="85" height="9" fill="#288ac8" />
        <rect width="210" y="94" height="33" fill="#fff" />
      </>;
    case "日本体育大":
      return <rect width="210" y="93" height="34" fill="#1b81c6" />;
    default:
      return null;
  }
}

function Chest({ school, kit }: { school: string; kit: KitDesign }) {
  // Letterforms are drawn in local coordinates, centred at the chest.
  switch (school) {
    case "順天堂大":
      return <path fill="none" stroke="#fff" strokeWidth="6" d="M-12 17A20 20 0 1 1 12 17M-6-23V23M6-23V23" />;
    case "早稲田大":
      return <path d="M-34-26H-19L-14 11-9-26H9L14 11 19-26H34L24 26H5L0-8-5 26H-24Z" />;
    case "中央大":
      return <path fill="#eb1622" stroke="#ffb70d" strokeWidth="2.4" d="M39-3C19-31-21-30-40 0C-21 30 19 31 39 3H25Q0 23-27 0Q0-23 25-3Z" />;
    case "城西大":
      return <>
        <rect x="-29" y="-20" width="58" height="40" rx="1" fill="#fffbb0" stroke="#fff" strokeWidth="3" />
        <text x="0" y="-11" textLength="48" lengthAdjust="spacingAndGlyphs" fontFamily="Arial, sans-serif" fontSize="5.5" fill="#003187">JOSAI UNIVERSITY</text>
        <path fill="#07398d" d="M-24-8H-2V-2H-5V9L-9 15H-24V7H-14V-2H-24Z" />
        <path stroke="#07398d" fill="#ffeb32" strokeWidth="1.8" d="M1-8H9V4Q9 8 16 8V-8H24V15H12Q1 15 1 5Z" />
      </>;
    case "日本大":
      return <path d="M-29-24H-12V-20L-15-19L-2-12L5-1L16 6L13 0L16-5V-20H13V-24H29V-20H26V-5L29 0L26 5V24H13V20H16L1 10L-5 0L-16-7L-13 0L-16 5V20H-13V24H-29V20H-26V5L-29 0L-26-5V-20H-29Z" />;
    case "東洋大":
      return <path stroke="#fff" strokeWidth="2.8" fill="none" d="M-19-24H19V-16H5V7H-5V-16H-19ZM-19-12H-10V6Q-10 15 0 15Q10 15 10 6V-12H19V7Q19 23 0 23Q-19 23-19 7Z" />;
    case "東海大":
      return <path stroke="#fff" strokeWidth="5" fill="none" d="M-24-19H24M-24-10H-15L-3-7M-15-19L8-11Q12-9 6-6L-8 0Q-12 2-6 5L11 12M6-10H24M-6 5L11 0M-10 12L11 21" />;
    case "専修大":
      return <path fill="#00654c" fillRule="evenodd" d="M-32-17L-24-22H32V-3H19Q13-12-3-10Q-17-7-8-3L32 1V17L24 22H-32V3H-19Q-13 12 3 10Q17 7 8 3L-32-1Z" />;
    case "大東文化大":
      return <g transform="translate(31 -4)">
        <path d="M-15-13H14C32-13 32 13 14 13H-19L-30 2L-14-1L-12-4H-23Z" />
        <path fill="#df5227" d="M-4-7H13C22-7 22 7 13 7H-12Z" />
        <path d="M-3-6H12C19-6 19 5 12 5H-9Z" />
      </g>;
    case "法政大":
      return <path stroke="#fff" strokeWidth="5" fill="#f57e28" d="M-37-23H-10V-17H-14V-7H14V-17H10V-23H37V-17H33V17H37V23H10V17H14V7H-14V17H-10V23H-37V17H-33V-17H-37Z" />;
    default: {
      const sans = ["創価大", "帝京大", "日本体育大", "关东学生联合"].includes(school);
      const long = (kit.chest?.length ?? 0) > 4;
      return (
        <text
          y={long ? 8 : 9} fontFamily={sans ? block : brush} fontSize={long ? 23 : 27}
          textLength={long ? 122 : 110} lengthAdjust="spacingAndGlyphs"
          fill={kit.ink ?? "#fff"} stroke={school === "創価大" ? "#16141a" : kit.ink ?? "#fff"}
          strokeWidth={school === "創価大" ? 3.5 : .55} paintOrder="stroke"
        >
          {kit.chest}
        </text>
      );
    }
  }
}

function Sash({ sash, side, id }: { sash: KitDesign["sash"]; side: Side; id: string }) {
  const right = side === "right";
  const path = "M55 6Q104 60 197 107";
  const trim = sash.pattern;
  return (
    <g>
      <g transform={right ? "translate(210 0) scale(-1 1)" : undefined} fill="none">
        <path d={path} transform="translate(-2 3)" stroke="#000b23" opacity=".35" strokeWidth="24" />
        <path d={path} stroke={sash.color} strokeWidth="22" />
        {trim === "border" && <path d={path} stroke={sash.trim} strokeWidth="22" />}
        {trim === "border" && <path d={path} stroke={sash.color} strokeWidth="16" />}
        {trim === "center" && <path d={path} stroke={sash.trim} strokeWidth="10" />}
        {trim === "half" && <path d={path} transform="translate(4 -4)" stroke={sash.trim} strokeWidth="11" />}
        {trim === "edge" && <path d={path} transform="translate(6 -6)" stroke={sash.trim} strokeWidth="5" />}
        {trim === "quarters" && <>
          <path d={path} transform="translate(6 -6)" stroke={sash.trim} strokeWidth="5.5" />
          <path d={path} transform="translate(-2 2)" stroke={sash.trim} strokeWidth="5.5" />
        </>}
        <path d={path} stroke={`url(#${id}-ribbon)`} strokeWidth="22" />
        <path d={path} transform="translate(7 -7)" stroke="#fff" strokeWidth=".8" opacity=".45" />
        <path d={path} transform="translate(-7 7)" stroke="#000" strokeWidth=".8" opacity=".18" />
      </g>
      <g fontFamily={brush} fontSize="13.5" fontWeight="900" fill={sash.ink} stroke="#091733" strokeOpacity=".6" strokeWidth="1.3" paintOrder="stroke">
        {Array.from(sash.name, (glyph, index) => {
          // Positions and tangent angles on the quadratic above. Keep the lettering upright on both sides.
          const t = .46 + (index - (sash.name.length - 1) / 2) * .098;
          const x = 55 + 98 * t + 44 * t * t;
          const y = 6 + 108 * t - 7 * t * t;
          const angle = Math.atan2(98 + 88 * t, 108 - 14 * t) * 180 / Math.PI;
          return (
            <text key={index} y="4.8" transform={`translate(${right ? 210 - x : x} ${y}) rotate(${(right ? angle : -angle).toFixed(5)})`}>
              {glyph}
            </text>
          );
        })}
      </g>
    </g>
  );
}

function EditionBib() {
  return (
    <g fontFamily="Arial, sans-serif" fontWeight="900">
      <path fill="#06152c" opacity=".16" d="M70 146H141V196H70Z" />
      <path fill="#fff" stroke="#c2ccd7" strokeWidth=".7" d="M70 143H140V193H70Z" />
      <path fill="#d92b33" d="M70 143H140V156H70Z" />
      <text x="105" y="153" fontSize="9.5" letterSpacing="1.5" fill="#fff">HAKONE</text>
      <text x="105" y="186" fontSize="32" letterSpacing="-.8" fill="#0b182c">103</text>
      <path fill="none" stroke="#9499a5" strokeWidth=".9" d="M71 147l4-3m60 0 4 3m-68 42 4 3m60 0 4-3" />
    </g>
  );
}

export function TeamKit({ school, side, className }: { school: string; side: Side; className?: string }) {
  const id = `kit-${side}-${useId()}`;
  const kit = kitDesign(school);
  if (!kit) return null;
  return (
    <svg className={className} viewBox="0 0 210 257" aria-hidden="true" focusable="false"
      textAnchor="middle" fontWeight="900" lang="ja">
      <defs>
        <clipPath id={`${id}-shirt`}><path d={neck + outline} /></clipPath>
        <clipPath id={`${id}-outer`}><path d={`M73 9Q105 21 137 9${outline}`} /></clipPath>
        <linearGradient id={`${id}-fold`} x1=".06" x2=".94" y2=".04">
          <stop stopColor="#061025" stopOpacity=".58" />
          <stop offset=".09" stopColor="#081328" stopOpacity=".17" />
          <stop offset=".17" stopColor="#fff" stopOpacity=".16" />
          <stop offset=".29" stopColor="#fff" stopOpacity=".03" />
          <stop offset=".51" stopColor="#fff" stopOpacity=".07" />
          <stop offset=".78" stopColor="#061637" stopOpacity=".24" />
          <stop offset=".9" stopColor="#c8dffa" stopOpacity=".17" />
          <stop offset="1" stopColor="#010817" stopOpacity=".56" />
        </linearGradient>
        <linearGradient id={`${id}-light`} x2=".08" y2="1">
          <stop stopColor="#fff" stopOpacity=".18" />
          <stop offset=".4" stopColor="#fff" stopOpacity="0" />
          <stop offset=".69" stopColor="#051429" stopOpacity=".04" />
          <stop offset="1" stopColor="#040e23" stopOpacity=".34" />
        </linearGradient>
        <linearGradient id={`${id}-ribbon`} x2="1" y2=".8">
          <stop stopColor="#010918" stopOpacity=".46" />
          <stop offset=".13" stopColor="#fff" stopOpacity=".18" />
          <stop offset=".36" stopColor="#010918" stopOpacity=".05" />
          <stop offset=".65" stopColor="#fff" stopOpacity=".1" />
          <stop offset="1" stopColor="#010918" stopOpacity=".36" />
        </linearGradient>
        <pattern id={`${id}-weave`} width="3" height="3" patternUnits="userSpaceOnUse">
          <ellipse cx="1" cy="1" rx=".48" ry=".65" fill="#020b1d" opacity=".26" />
        </pattern>
      </defs>
      <path fill={kit.fabric} d="M68 10Q105 23 142 10L128 56H82Z" />
      <path fill="#05152a" opacity=".65" d="M68 13Q105 27 142 13L128 56H82Z" />
      <g clipPath={`url(#${id}-shirt)`}>
        <rect width="210" height="250" fill={kit.fabric} />
        <Panels school={school} id={id} />
        <g fill="none">
          <path d={`${neck}M45 15C47 63 37 85 13 94M165 15C163 63 173 85 197 94`} stroke="#04152e" strokeOpacity=".22" strokeWidth="8" />
          <path d="M68 9C70 68 140 68 142 9M50 13C52 65 41 89 13 99M160 13C158 65 169 89 197 99" stroke="#fff" strokeOpacity=".4" strokeWidth=".9" />
        </g>
        <g transform="translate(105 112)" fill="#fff">
          <Chest school={school} kit={kit} />
        </g>
        <path fill="#000e27" opacity=".12" d="M11 96L65 76 27 94 56 93 23 99ZM197 100L144 73 183 98 157 101 185 108ZM19 202L72 168 33 189 52 134 23 170ZM191 212L141 202 178 201 151 154 190 188ZM48 144L43 103 58 128ZM157 166L175 115 163 149ZM64 249L57 183 78 239ZM139 249L148 167 153 229Z" />
        <path fill="#fff" opacity=".1" d="M20 218L64 180 23 206ZM189 193L155 164 186 204ZM94 249L87 200 79 245ZM172 239L162 190 161 220Z" />
        <rect width="210" height="250" fill={`url(#${id}-weave)`} />
        {school !== "关东学生联合" && <EditionBib />}
        <rect width="210" height="250" fill={`url(#${id}-fold)`} />
        <rect width="210" height="250" fill={`url(#${id}-light)`} />
        <path d="M17 230Q105 242 193 230" stroke="#06162f" strokeOpacity=".4" fill="none" />
        <path d="M17 232Q105 244 193 232" stroke="#fff" strokeOpacity=".4" strokeDasharray="1 1" fill="none" />
      </g>
      <g clipPath={`url(#${id}-outer)`}>
        <Sash sash={kit.sash} side={side} id={id} />
      </g>
    </svg>
  );
}
