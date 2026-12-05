"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { NAV } from "@/lib/meta";

export function Toc() {
  const path = usePathname();
  return (
    <nav className="toc">
      <div className="toc-h">Contents</div>
      {NAV.map((n) => (
        <Link key={n.href} href={n.href} className={path === n.href ? "on" : ""}>
          <span className="n">§{n.num}</span>
          <span>{n.label}</span>
        </Link>
      ))}
    </nav>
  );
}
