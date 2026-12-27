import type { CSSProperties, ReactNode } from "react";
import Link from "next/link";
import { getRepository } from "../../../../lib/repository";
import { squads, normalizeSchool } from "../../../../lib/compare-schools";
import { kitSource, kitColor } from "../../../../lib/team-kits";
import { TeamKit } from "../../../../components/team-kit";
import { FavoriteButton } from "../../../../components/race-favorites";

export default async function ProfileLayout({params,children}:{
  params: Promise<{id:string}>;children:ReactNode;
}) {
  const {id}=await params;
  const school=(await getRepository().catalog()).universities.find(u=>u.id===id);
  const name=school && normalizeSchool(school.name);
  if (!school || !name || !squads.some(t=>t.name===name)) return children;
  const source=kitSource(name);
  return <div className="team-archive" style={{"--school-accent":kitColor(name)} as CSSProperties}>
    {source && <a href={source.url} target="_blank" rel="noreferrer" className="archive-kit"
      aria-label={name+" · 箱根官网队服参考"} title="第 103 回箱根驿传 · 查看官网队服图">
      <TeamKit school={name} side="right"/>
    </a>}
    <div className="archive-actions">
      <Link href={"/compare?left="+encodeURIComponent(name)}>大学对比 ↗</Link>
      <Link href={"/compare/lineup?school="+encodeURIComponent(name)}>模拟布阵 ↗</Link>
      <FavoriteButton id={school.id} kind="school" name={name}/>
    </div>
    {children}
  </div>;
}
