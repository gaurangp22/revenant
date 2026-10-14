"use client";
import { AnimatePresence, motion, useInView } from "framer-motion";
import { useRef, useState } from "react";
import { useData } from "@/lib/data";
import { useStatus } from "@/lib/status";
import { useStream, type Ev } from "@/lib/stream";
import { Check, Offline, Reveal, Section, Spinner, Tip, useTip } from "./ui";

type Res = { indexed: boolean; ids: number[]; count: number; ok: boolean };
const DEFAULT_POINTS = [
  { id: 1, tag: "a" },
  { id: 2, tag: "a" },
  { id: 3, tag: "b" },
];

export default function LiveD3() {
  const data = useData();
  const st = useStatus();
  const { running, start } = useStream();
  const { tip, show, hide } = useTip();
  const [points, setPoints] = useState(DEFAULT_POINTS);
  const [ver, setVer] = useState("");
  const [res, setRes] = useState<Res[]>([]);
  const [indexing, setIndexing] = useState(false);
  const [err, setErr] = useState("");
  const [loaded, setLoaded] = useState(false);
  const [target, setTarget] = useState<"new" | "old">("new");
  const tlRef = useRef<HTMLDivElement>(null);
  const tlIn = useInView(tlRef, { once: true, margin: "-40px" });

  const run = (t: "new" | "old") => {
    setTarget(t);
    setRes([]);
    setErr("");
    setLoaded(false);
    setIndexing(false);
    start(`/api/run/mustnot?target=${t}`, (e: Ev) => {
      if (e.kind === "points") {
        setPoints(e.points);
        setVer(e.version);
        setLoaded(true);
        return 1200;
      }
      if (e.kind === "info") {
        setIndexing(true);
        return 1500;
      }
      if (e.kind === "result") {
        setRes((r) => [...r, e as unknown as Res]);
        if (e.indexed) setIndexing(false);
        return 1400;
      }
      if (e.kind === "error") {
        setErr(e.text);
        return 0;
      }
      return 0;
    });
  };

  const hit = new Set(res.find((r) => r.indexed)?.ids ?? []);
  const off = st.loaded && !st.new.version;
  const vers = data?.d3_versions ?? [];
  const rowFor = (indexed: boolean) => res.find((r) => r.indexed === indexed);

  return (
    <Section
      id="live-d3"
      num="04"
      eyebrow="Live demo · D3 · still in the latest release"
      red
      title="An impossible filter that returns data"
      lede="The filter below asks for points whose tag is a and whose tag is not a. No point can satisfy it, so the only correct answer is empty. Qdrant gets this right, until a payload index exists on the field. An index is only supposed to make queries faster."
    >
      <Reveal>
        <div className="d3-grid">
          <div className="stack">
            <div className="panel corner panel-pad">
              <div className="panel-title">
                <span>The filter</span>
                <span className="badge grey">matches nothing</span>
              </div>
              <div className="code" style={{ fontSize: 15.5 }}>
                <span className="k">Filter</span>(
                {"\n  "}
                <span className="n">must</span>
                {"     = ["}
                <span className="k">FieldCondition</span>(key=<span className="s">&quot;tag&quot;</span>, match=<span className="s">&quot;a&quot;</span>)],
                {"\n  "}
                <span className="n">must_not</span>
                {" = ["}
                <span className="k">FieldCondition</span>(key=<span className="s">&quot;tag&quot;</span>, match=<span className="s">&quot;a&quot;</span>)],
                {"\n)"}
              </div>
              <div className="logic">
                <span className="mono">tag = a</span>
                <span className="op">∧</span>
                <span className="mono">¬(tag = a)</span>
                <span className="op">⇒</span>
                <span className="mono" style={{ color: "var(--green)" }}>∅</span>
              </div>
            <p className="small muted" style={{ margin: "18px 0 0" }}>
              Step 1 runs the filter on a fresh collection. Step 2 adds a payload index on <span className="mono">tag</span> and
              runs the exact same filter again. Both answers should be empty.
            </p>
            <div className="row" style={{ gap: 12, marginTop: 18 }}>
              <button className="btn red" disabled={running || off} onClick={() => run("new")}>
                {running && target === "new" ? <Spinner /> : null}
                Run on Qdrant 1.19.2 <span className="sub">latest release</span>
              </button>
              <button className="btn ghost" disabled={running || (st.loaded && !st.old.version)} onClick={() => run("old")}>
                {running && target === "old" ? <Spinner /> : null}
                Run on 1.19.0
              </button>
            </div>
            </div>
            {off && <Offline what="Qdrant 1.19.2 (port 6333)" />}
          </div>

          <div className="panel corner panel-pad">
            <div className="panel-title">
              <span>Collection {ver ? `on Qdrant ${ver}` : ""}</span>
              <span>3 points</span>
            </div>
            <div className="pcards">
              {points.map((p, i) => {
                const isHit = hit.has(p.id);
                return (
                  <motion.div
                    key={p.id}
                    className={"pcard" + (isHit ? " hit" : "")}
                    initial={{ opacity: 0, y: 14 }}
                    animate={{ opacity: loaded || res.length === 0 ? 1 : 0.6, y: 0 }}
                    transition={{ delay: i * 0.12 }}
                  >
                    <div className="pid">point {p.id}</div>
                    <div className="mono ptag">
                      tag: <span style={{ color: p.tag === "a" ? "#f0a77f" : "#8fb8ee" }}>&quot;{p.tag}&quot;</span>
                    </div>
                    <div className="pvec mono">vector [1.0, {p.id}.0]</div>
                    <AnimatePresence>
                      {isHit && (
                        <motion.div className="pwrong" initial={{ opacity: 0, scale: 0.6 }} animate={{ opacity: 1, scale: 1 }} transition={{ type: "spring", stiffness: 300, damping: 16 }}>
                          returned
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </motion.div>
                );
              })}
            </div>

            <div className="results">
              {[false, true].map((indexed) => {
                const r = rowFor(indexed);
                return (
                  <div key={String(indexed)} className={"rrow" + (r ? (r.ok ? " ok" : " bad") : "")}>
                    <div className="rlabel">
                      <div className="mono small" style={{ color: "var(--muted)" }}>
                        {indexed ? "step 2" : "step 1"}
                      </div>
                      {indexed ? (
                        <>
                          after <span className="mono">create_payload_index(&quot;tag&quot;)</span>
                        </>
                      ) : (
                        "without a payload index"
                      )}
                    </div>
                    <div className="rval">
                      <AnimatePresence mode="wait">
                        {r ? (
                          <motion.div key="v" className="row" style={{ gap: 12, flexWrap: "nowrap" }} initial={{ opacity: 0, x: 16 }} animate={{ opacity: 1, x: 0 }}>
                            <span style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", lineHeight: 1.2 }}>
                              <span className="mono rids">[{r.ids.join(", ")}]</span>
                              <span className="mono muted" style={{ fontSize: 12.5 }}>count {r.count}</span>
                            </span>
                            <Check ok={r.ok} size={24} />
                            <span className={"badge " + (r.ok ? "green" : "red")}>{r.ok ? "correct" : "wrong"}</span>
                          </motion.div>
                        ) : indexed && indexing ? (
                          <motion.div key="i" className="row mono small" style={{ color: "var(--orange)" }} initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
                            <Spinner /> building payload index on &quot;tag&quot;
                          </motion.div>
                        ) : (
                          <motion.span key="w" className="mono small muted" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
                            {running ? "querying ..." : "not run yet"}
                          </motion.span>
                        )}
                      </AnimatePresence>
                    </div>
                  </div>
                );
              })}
            </div>
            {err && <div className="log-line red" style={{ marginTop: 12 }}>{err}</div>}
          </div>
        </div>

        <div className="d3-bottom">
            <div className="panel corner panel-pad">
              <div className="panel-title">Why it happens</div>
              <p style={{ margin: 0, color: "var(--text-2)" }}>
                With an index, Qdrant takes a shortcut: if <i>all conditions are primary clauses</i> answered by the index, it
                skips the post-filter. The check also iterated the <span className="mono">must_not</span> conditions and compared
                them by value only, so the negation was treated as one more positive clause.
              </p>
              <p className="small muted" style={{ marginBottom: 0 }}>
                Fixed on Qdrant&apos;s development branch (PR #11075). No release has the fix yet.
              </p>
            </div>
        <div className="panel corner panel-pad">
          <div className="panel-title">
            <span>The same check on 22 Qdrant releases (recorded)</span>
          </div>
          <div className="legend" style={{ fontSize: 14, marginTop: -6, marginBottom: 14 }}>
              <span>
                <i style={{ background: "var(--green)" }} />
                correct (empty)
              </span>
              <span>
                <i style={{ background: "var(--red)" }} />
                returns points 1, 2
              </span>
              <span>
                <i style={{ border: "1px dashed var(--green)" }} />
                fixed, unreleased
              </span>
          </div>
          <div className="timeline" ref={tlRef}>
            {vers.map((v, i) => (
              <motion.div
                key={v.server}
                className={"tl-cell " + (v.bug ? "bad" : "ok")}
                initial={{ opacity: 0, scaleY: 0.2 }}
                animate={tlIn ? { opacity: 1, scaleY: 1 } : {}}
                transition={{ delay: i * 0.04, duration: 0.4 }}
                onMouseMove={(e) =>
                  show(
                    e,
                    <>
                      <div className="t-h">QDRANT {v.server}</div>
                      <div>without index: [{v.plain.scroll.join(", ")}] count {v.plain.count}</div>
                      <div>with index: [{v.indexed.scroll.join(", ")}] count {v.indexed.count}</div>
                      <div style={{ marginTop: 4, color: v.bug ? "var(--red)" : "var(--green)" }}>{v.bug ? "wrong answer" : "correct"}</div>
                    </>
                  )
                }
                onMouseLeave={hide}
              >
                <span>{v.server}</span>
              </motion.div>
            ))}
            <div className="tl-cell dev" onMouseMove={(e) => show(e, <><div className="t-h">DEV BRANCH</div><div>fixed by PR #11075, not released yet</div></>)} onMouseLeave={hide}>
              <span>dev</span>
            </div>
          </div>
          <div className="tl-notes">
            <span>first wrong: 1.15.0</span>
            <span>still wrong in the latest release, 1.19.2</span>
          </div>
        </div>
        </div>
      </Reveal>
      <Tip tip={tip} />
    </Section>
  );
}
