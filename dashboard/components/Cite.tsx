"use client";
import { useState } from "react";

export function Cite({ bibtex }: { bibtex: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="cite">
      <div className="bar">
        <span>BibTeX</span>
        <button
          className="btn ghost"
          onClick={async () => {
            await navigator.clipboard.writeText(bibtex);
            setCopied(true);
            setTimeout(() => setCopied(false), 1600);
          }}
        >
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre>{bibtex}</pre>
    </div>
  );
}
