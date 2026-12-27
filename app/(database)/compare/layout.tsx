import type { ReactNode } from "react";
import "./comparison.css";

export default function CompareLayout({children}:{children:ReactNode}) {
  return <div className="race-lab">{children}</div>;
}
