"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { NAV } from "@/lib/meta";

/** Previous / next links at the foot of each page, like turning a page. */
export function PageNav() {
  const path = usePathname();
  const i = NAV.findIndex((n) => n.href === path);
  if (i < 0) return null;
  const prev = NAV[i - 1];
  const next = NAV[i + 1];
  return (
    <nav className="pagenav">
      {prev ? (
        <Link href={prev.href} className="pn prev">
          <span className="d">← Previous · §{prev.num}</span>
          <span className="t">{prev.label}</span>
        </Link>
      ) : (
        <span />
      )}
      {next ? (
        <Link href={next.href} className="pn next">
          <span className="d">Next · §{next.num} →</span>
          <span className="t">{next.label}</span>
        </Link>
      ) : (
        <span />
      )}
    </nav>
  );
}
