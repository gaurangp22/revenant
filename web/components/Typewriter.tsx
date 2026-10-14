"use client";
import { useEffect, useState } from "react";

export default function Typewriter({ text, speed = 12, caret = true }: { text: string; speed?: number; caret?: boolean }) {
  const [n, setN] = useState(0);
  useEffect(() => {
    setN(0);
    const id = setInterval(() => {
      setN((x) => {
        if (x >= text.length) {
          clearInterval(id);
          return x;
        }
        return x + 2;
      });
    }, speed);
    return () => clearInterval(id);
  }, [text, speed]);
  return (
    <>
      {text.slice(0, n)}
      {caret && <span className="caret" />}
    </>
  );
}
