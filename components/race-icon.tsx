const paths = {
  star: "M12 2l3 6.5 7 1-5 5 1.2 7L12 18l-6.2 3.5 1.2-7-5-5 7-1Z",
  search: "M21 21l-5-5M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0",
  down: "M5 9l7 7 7-7", arrow:"M3 12h17m-6-6 6 6-6 6",
  chart:"M3 17l6-7 5 4 7-10m-6 0h6v6M3 21h18",
  menu:"M3 5h18M3 12h18M3 19h18",
  close:"M5 5l14 14M5 19L19 5",plus:"M12 4v16M4 12h16",
  medal:"M6 2h12v5a6 6 0 1 1-12 0ZM6 4H2q0 6 5 6m11-6h4q0 6-5 6m-5 4v6m-5 1h10",
  jersey:"M4 3l5-1c0 5 6 5 6 0l5 1c-2 5 0 7 2 8l-2 10H4L2 11c2-1 4-3 2-8ZM6 12h12",
  runners:"M9 17l4-7 4 3h4M2 21l6-3m-1-7 4-4 5 1-2 6 4 3-1 5M19 4a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  swap:"M3 7h16l-4-4m6 14H5l4 4",
};
export function RaceIcon({name,size=18}:{name:keyof typeof paths;size?:number}) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24"
    fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
    <path d={paths[name]} />
  </svg>;
}
