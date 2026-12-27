"use client";

import { useSyncExternalStore } from "react";

const changed = "ekiden:local";
const memory = new Map<string,string>();
const server = () => "";

function listen(refresh: () => void) {
  window.addEventListener("storage", refresh);
  window.addEventListener(changed, refresh);
  return () => {
    window.removeEventListener("storage", refresh);
    window.removeEventListener(changed, refresh);
  };
}

function get(key: string) {
  if (memory.has(key)) return memory.get(key)!;
  try { return localStorage.getItem(key) ?? ""; }
  catch { return ""; }
}

// A blocked store should not break the page. In that case keep this session usable.
export function useBrowserList(key: string) {
  const raw = useSyncExternalStore(listen, () => get(key), server);
  let items: unknown = [];
  try { if (raw) items = JSON.parse(raw); } catch { items = []; }
  function save(list: readonly unknown[]) {
    const text = JSON.stringify(list);
    try { localStorage.setItem(key, text); memory.delete(key); }
    catch { memory.set(key, text); }
    window.dispatchEvent(new Event(changed));
  }
  return { items: Array.isArray(items) ? items as unknown[] : [], save, temporary: memory.has(key) };
}
