export default function GuideLoading() {
  return (
    <div className="mt-6" role="status">
      <p className="text-lg font-bold text-sky-200">正在加载区间图鉴…</p>
      <div aria-hidden="true" className="mt-4 grid gap-4 motion-safe:animate-pulse">
        <div className="h-16 rounded-xl bg-slate-800" />
        <div className="grid gap-4 md:grid-cols-3">
          <div className="h-64 rounded-2xl bg-slate-800 md:col-span-2" />
          <div className="h-64 rounded-2xl bg-slate-800" />
        </div>
      </div>
    </div>
  );
}
