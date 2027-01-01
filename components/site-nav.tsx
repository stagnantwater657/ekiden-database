"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { squads } from "../lib/compare-schools";
import { nameSearchKey, schoolSearchKey } from "../lib/search-key";
import { RaceIcon } from "./race-icon";

const pages = [
  ["/compare","大学对比"],
  ["/compare/athletes","选手对比"],
  ["/compare/sections/5","区间百杰"],
  ["/compare/lineup","模拟布阵"],
];
const archive = [
  ["/races","赛事年鉴"],["/athletes","选手档案"],["/universities","大学档案"],["/results","高级检索 ↗"],
];

type Suggestion = { id: string; name: string; schools: string[] };

function AthleteSuggestions({ query, visibleIds }: { query: string; visibleIds: ReadonlySet<string | null> }) {
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      try {
        const response = await fetch("/api/athlete-suggestions?" + new URLSearchParams({ q: query }), {
          signal: controller.signal,
        });
        if (!response.ok) return;
        const matches: Suggestion[] = await response.json();
        if (controller.signal.aborted || !Array.isArray(matches)) return;
        setSuggestions(matches.filter(p => typeof p?.id === "string" && typeof p.name === "string" && Array.isArray(p.schools)));
      } catch {
        // The search form and local roster remain usable if suggestions fail.
      }
    }, 200);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [query]);

  const additional = suggestions.filter(p => !visibleIds.has(p.id));
  if (!additional.length) return null;
  return <>
    <small>全库选手</small>
    {additional.map(p => <Link key={p.id} prefetch={false} href={"/athletes/" + p.id}>
      {p.name}<small>{p.schools.join("、") || "—"}</small>
    </Link>)}
  </>;
}

function QuickSearch(){
  const ref=useRef<HTMLDialogElement>(null);
  const [query,setQuery]=useState("");
  const show=()=>ref.current?.showModal();
  useEffect(()=>{
    function shortcut(event:KeyboardEvent) {
      if (event.key!=="/" || event.metaKey || event.altKey || event.ctrlKey ||
        document.querySelector("dialog[open]") ||
        (event.target instanceof HTMLElement && event.target.closest("input,textarea,select,[contenteditable]"))) return;
      event.preventDefault();
      show();
    }
    window.addEventListener("keydown",shortcut);
    return ()=>window.removeEventListener("keydown",shortcut);
  },[]);
  const term=schoolSearchKey(query);
  const schools=squads.filter(t=>schoolSearchKey(t.name).includes(term));
  const athletes=term?squads.flatMap(t=>t.runners.filter(p=>p.athleteId && schoolSearchKey(t.name+p.name).includes(term))
    .map(p=>({school:t.name,...p}))):[];
  return <>
    <button type="button" className="fast-open" onClick={show} aria-label="搜索大学或选手"><RaceIcon name="search"/><span>搜索</span><kbd>/</kbd></button>
    <dialog ref={ref} className="race-modal" aria-label="搜索大学或选手" onClose={()=>setQuery("")}>
      <div className="race-heading"><h2>搜索大学或选手</h2>
        <button aria-label="关闭" onClick={()=>ref.current?.close()}><RaceIcon name="close"/></button>
      </div>
      <form className="fast-field" action="/athletes" onSubmit={()=>ref.current?.close()}>
        <input type="search" name="q" autoFocus maxLength={100} autoComplete="off" placeholder="输入学校或选手姓名" value={query} onChange={e=>setQuery(e.target.value)} aria-label="姓名或大学"/>
        <button type="submit">全库检索</button>
      </form>
      <div className="fast-list" onClick={ev=>{if((ev.target as HTMLElement).closest("a"))ref.current?.close()}}>
        {(schools.length > 0 || athletes.length > 0) && <small>第 103 回箱根报名阵容</small>}
        {schools.map(t=><Link prefetch={false} key={t.name} href={"/compare?left="+encodeURIComponent(t.name)}>{t.name}<small>大学对比 ↗</small></Link>)}
        {athletes.map(p=><Link prefetch={false} key={p.athleteId} href={"/athletes/"+p.athleteId}>{p.name}<small>{p.school} · {p.grade}年</small></Link>)}
        {[...nameSearchKey(query)].length >= 2 && <AthleteSuggestions
          key={query} query={query} visibleIds={new Set(athletes.map(p => p.athleteId))}
        />}
        {term && <Link prefetch={false} href={"/athletes?q="+encodeURIComponent(query)}>在全库查找「{query}」<RaceIcon name="arrow"/></Link>}
      </div>
    </dialog>
  </>;
}

export function SiteNav(){
  const here=usePathname();
  return <>
    <nav className="site-nav" aria-label="主导航">
      {pages.map(([href,label])=><Link key={href} prefetch={false} href={href} aria-current={here===href||(href==="/compare/sections/5" && here.startsWith("/compare/sections"))?"page":undefined}>{label}</Link>)}
    </nav>
    <div className="race-tools">
      <QuickSearch/>
      <Link href="/compare/following" className="star-nav" aria-label="我的关注" aria-current={here==="/compare/following"?"page":undefined}>
        <RaceIcon name="star"/><span>我的关注</span>
      </Link>
    </div>
    <nav className="archive-nav" aria-label="资料库导航">
      {archive.map(([href,label])=><Link key={href} prefetch={false} href={href} aria-current={here.startsWith(href)?"page":undefined}>{label}</Link>)}
    </nav>
  </>;
}
