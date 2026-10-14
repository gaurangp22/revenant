"use client";
import { motion } from "framer-motion";
import { cmpVer, useData } from "@/lib/data";
import { TITLE } from "./Results";
import { Section, Tip, useTip } from "./ui";

const CAUSE: Record<string, string> = {
  D1: "Deletions recorded on the optimiser's proxy segment are dropped when an index-setting change cancels the optimisation, so the old copies become live again.",
  D2: "A deleted-mask snapshot is taken too early when an optimisation starts, so exact filtered search treats newly inserted points as deleted; scroll and count still see them.",
  D3: "An index shortcut skips post-filtering when all conditions are primary clauses; the check also iterated must_not conditions and compared them by value only.",
};
const ORACLE: Record<string, string> = {
  D1: "O1 phantom point, O4 count",
  D2: "O5 exact top-k",
  D3: "MR5 index transparency",
};

export default function Bugs() {
  const d = useData();
  const { tip, show, hide } = useTip();
  const rel = d?.d3_versions.map((v) => v.server) ?? [];
  return (
    <Section id="bugs" num="08" eyebrow="The three bugs" red title="Three silent wrong answers in a production database" lede="None of them raises an error. Each one returns data that the documentation says cannot be returned, or hides data that must be returned. VecContract shrank each one to a self-checking reproducer of a few operations.">
      <div className="bugs">
        {(d?.defects ?? []).map((b, i) => {
          const open = b.status === "open";
          return (
            <motion.div
              key={b.id}
              className={"panel corner bug-card" + (open ? " open" : "")}
              initial={{ opacity: 0, y: 30 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: "-60px" }}
              transition={{ duration: 0.7, delay: i * 0.12, ease: [0.2, 0.7, 0.2, 1] }}
            >
              <div className="row" style={{ justifyContent: "space-between" }}>
                <span className="bug-id">{b.id}</span>
                {open ? <span className="badge red">in the latest release</span> : <span className="badge green">fixed in {b.fixed}</span>}
              </div>
              <h3 className="bug-title">{TITLE[b.id] ?? b.title}</h3>
              <div className="bug-range">
                <div className="mono small muted" style={{ marginBottom: 8 }}>
                  affected {b.from} to {b.to}
                </div>
                <div className="relbar">
                  {rel.map((v) => {
                    const hit = cmpVer(v, b.from) >= 0 && cmpVer(v, b.to) <= 0;
                    return (
                      <div
                        key={v}
                        className={"rel " + (hit ? "hit" : cmpVer(v, b.to) > 0 ? "after" : "")}
                        onMouseMove={(e) => show(e, <><div className="t-h">QDRANT {v}</div><div style={{ color: hit ? "var(--red)" : "var(--green)" }}>{hit ? `affected by ${b.id}` : "not affected"}</div></>)}
                        onMouseLeave={hide}
                      />
                    );
                  })}
                </div>
                <div className="relaxis mono">
                  <span>{rel[0]}</span>
                  <span>{rel[rel.length - 1]}</span>
                </div>
              </div>
              <p className="bug-cause">{CAUSE[b.id] ?? b.what}</p>
              <div className="bug-foot">
                <div>
                  <span className="k">caught by</span>
                  <span>{ORACLE[b.id]}</span>
                </div>
                <div>
                  <span className="k">fix</span>
                  <span>{b.fix_ref}</span>
                </div>
              </div>
            </motion.div>
          );
        })}
      </div>
      <Tip tip={tip} />
    </Section>
  );
}
