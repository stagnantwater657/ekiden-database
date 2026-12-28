import { guides, type GuideRace } from "../lib/section-guide";
import { relayCourses, type CourseLeg } from "./relay-courses";

// Original schematic, not GPS or sampled altitudes. Coordinates are viewBox units.
// The course descriptions, course maps and broadcast checkpoints are listed in
// data/research/batches/2026-12-27-hakone-course.md.
const course: (CourseLeg & { report: string })[] = [
  {
    title: "大集团起跑",
    note: "从东京市中心出发，经品川向南。大段平路利于跟跑，过了 17 公里，六乡桥的起伏常让第一集团分开。",
    path: "M0 94 L50 95 86 94 122 96 149 85 163 93 185 82 208 94 252 96 298 95 343 97 372 95 394 73 414 73 435 95 480 95",
    marker: [403,73,"六乡桥"], report:"3758frp5zotnxbf6zpcr",
  },
  {
    title: "花之二区",
    note: "经横滨站向户塚推进。约 13 公里开始爬权太坂，下坡后还要应付最后 3 公里的连续起伏。各校王牌常在这里交锋。",
    path: "M0 98 L45 100 84 96 126 99 170 96 212 99 249 97 270 95 297 67 318 41 332 45 352 65 377 72 406 71 423 51 438 62 448 55 460 60 480 35",
    marker: [318,41,"权太坂"], report:"3758297k2n5kdo2yhj8m",
  },
  {
    title: "湘南海岸",
    note: "前 9 公里以缓下坡为主。过藤泽转上国道 134 号后，左手是相模湾，迎面就是海风，队形和跟跑时机会影响后半程。",
    path: "M0 49 L22 52 38 45 62 55 88 56 117 71 146 74 169 80 188 93 215 98 236 93 265 97 303 94 323 97 363 96 380 81 400 96 439 99 480 97",
    marker: [323,97,"茅崎"], report:"3758rrii6r03vl396vvf",
  },
  {
    title: "山脚前的接力",
    note: "从平塚经大矶、二宫到小田原。沿线桥梁带来细碎起伏，第 93 回延长路线后，最后约 3 公里还要缓缓爬升。",
    path: "M0 94 L28 91 45 96 61 86 76 90 95 84 111 91 140 95 164 88 184 81 209 87 232 76 254 85 279 87 314 94 338 97 354 86 368 96 404 95 440 87 480 77",
    marker: [209,87,"二宫"], report:"3758dnskyxy13tt47xya",
  },
  {
    title: "箱根山上行",
    note: "从小田原一路攀升，约 16.2 公里抵达国道 1 号最高点。翻过山顶转入下坡，经过箱根神社大鸟居，在芦之湖畔结束往路。",
    path: "M0 105 L28 103 56 101 76 97 111 89 142 76 161 73 190 64 214 55 235 51 257 44 285 38 310 32 333 27 349 22 374 15 391 20 407 28 429 32 453 31 480 32",
    marker: [374,15,"最高点约 874 m"], report:"3758rlnk71pcempzkto0",
  },
  {
    title: "箱根山下行",
    note: "复路从芦之湖畔起跑，先上行约 4 公里，随后进入连续急弯和长下坡。最后 3 公里坡度减缓，考验下山后的提速能力。",
    path: "M0 32 L35 31 52 33 73 28 89 20 106 15 130 22 147 27 171 32 197 38 224 44 245 51 266 55 290 64 319 73 338 76 369 89 404 97 424 101 452 103 480 105",
    marker: [106,15,"国道最高点"], report:"3758dj0aecol9kr0d4k0",
  },
  {
    title: "迎向朝阳",
    note: "告别箱根山，沿海岸向平塚跑去。9 公里后连续的小坡打断节奏，从清晨山风到正面日晒，体感温度也在变化。",
    path: "M0 77 L51 87 70 93 116 97 130 88 144 95 175 95 203 90 229 84 250 76 267 83 288 80 311 88 336 95 357 90 385 84 413 94 448 90 480 94",
    marker: [267,83,"二宫"], report:"3758xtgtp42vdsc7slvx",
  },
  {
    title: "游行寺坂",
    note: "沿湘南海岸东行，在滨须贺转向内陆。后半程一路起伏上行，约 15.6 公里的游行寺坂是这一段的关键地标。",
    path: "M0 97 L43 99 80 96 100 81 117 96 157 97 194 94 236 97 263 93 290 97 309 88 322 85 336 78 350 54 370 62 392 60 424 49 449 59 480 49",
    marker: [350,54,"游行寺坂"], report:"3758rtqg8xzcdwmjv5o6",
  },
  {
    title: "重返横滨",
    note: "从户塚出发，前段下坡后翻越权太坂，经横滨站奔向鹤见。最后一个中继站前，争冠、种子权与能否亲手交襷同时牵动比赛。",
    path: "M0 35 L20 60 35 55 53 65 65 53 79 71 107 72 130 66 150 47 162 41 186 68 210 95 233 98 274 98 311 96 353 99 396 96 435 100 480 98",
    marker: [162,41,"权太坂"], report:"3758jngt8we7py8ens38",
  },
  {
    title: "决胜大手町",
    note: "从鹤见重返东京，过六乡桥后一路向北。穿过中央通与日本桥，终点就在大手町。最后的种子席位也在这里见分晓。",
    path: "M0 95 L36 96 61 94 79 73 96 73 111 95 158 97 206 95 247 96 277 82 297 93 311 85 337 96 379 94 412 98 447 96 461 92 480 94",
    marker: [277,82,"新八山桥"], report:"3758o5k9dq9spxo820lu",
  },
];

export function CourseProfile({race, leg, distance}:{race:GuideRace;leg:number;distance:number}) {
  const guide = race==="hakone" ? course[leg-1] : relayCourses[race].legs[leg-1];
  const {stops:stations, course:source} = guides[race];
  const route = race==="hakone" ? (leg<=5?"往路":"复路") : relayCourses[race].label;
  const reference = race==="hakone"
    ? ([1,5,6].includes(leg) ? source : "https://www.ntv.co.jp/hakone/articles/"+course[leg-1].report+".html")
    : relayCourses[race].reference;
  const [x,y,caption]=guide.marker;
  const start=stations[leg-1], end=stations[leg];
  const diagram=guide.landmarkOnly?"沿途示意":"地势示意";
  const markerIsHigh=y<55;
  const labelY=markerIsHigh?y+44:y-34;
  // Only the label shifts inward at the edge, keeping the marker on the line.
  const labelLeft="clamp(60px,"+x/4.8+"%,calc(100% - 60px))";
  return <div className="leg-profile">
    <div className="leg-profile-line">
      <span>{route}　{leg} 区　{distance.toFixed(1)} km</span>
      <a href={source} target="_blank" rel="noreferrer">官方路线 ↗</a>
    </div>
    <h2>{start} → {end}</h2>
    <p><strong>{guide.title}</strong>　{guide.note}</p>
    <figure aria-label={guide.title+diagram}>
      <div className="leg-graph">
        <svg viewBox="0 0 480 120" preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <linearGradient id="land" x2="0" y2="1">
              <stop stopColor="currentColor" stopOpacity=".5"/>
              <stop offset="1" stopColor="currentColor" stopOpacity=".03"/>
            </linearGradient>
          </defs>
          {[25,50,75,100].map(n=><path d={"M0 "+n+"H480"} stroke="#7ca2cd" strokeOpacity=".22" strokeDasharray="2 4" key={n}/>)}
          {guide.landmarkOnly && <path className="leg-scenery" d={race==="all-japan"
            ? "M0 89 V79 H28 V72 H67 V81 H93 V65 H132 V89 H254 V77 H273 V48 H280 V76 H289 V31 H297 V77 H314 V58 H339 V25 H346 V58 H358 V78 H384 V66 L400 77 V66 L416 77 V66 L432 77 H480 V89 Z"
            : "M0 89 L45 61 67 66 98 47 142 70 168 75 204 87 277 83 321 63 339 67 371 39 394 53 408 48 452 67 480 59 V89 Z"}/>}
          <path d={guide.path+" V120 H0 Z"} fill="url(#land)"/>
          <path d={guide.path} stroke="currentColor" fill="none" strokeWidth="2.8" strokeLinejoin="round" vectorEffect="non-scaling-stroke"/>
          <path d={"M"+x+" "+y+" V"+labelY} stroke="currentColor" strokeDasharray="3 2"/>
        </svg>
        <i style={{left:x/4.8+"%",top:y/1.2+"%"}}/>
        <a style={{left:labelLeft,top:labelY/1.2+"%"}} href={reference} target="_blank" rel="noreferrer">{caption} ↗</a>
      </div>
      <figcaption><b>{start}</b>{diagram} · 非等比<b>{end}</b></figcaption>
    </figure>
  </div>;
}
