import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { REPROS } from "@/lib/reproducers";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const ROOT = path.resolve(process.cwd(), "..");

function python(): string {
  const cands = [path.join(ROOT, ".venv", "Scripts", "python.exe"), path.join(ROOT, ".venv", "bin", "python")];
  return cands.find((p) => existsSync(p)) ?? "python";
}

export async function POST(req: Request) {
  const body = (await req.json().catch(() => ({}))) as { id?: string; runs?: number; url?: string };
  const r = REPROS.find((x) => x.id === body.id);
  if (!r) return new Response("unknown reproducer", { status: 400 });

  const args = [path.join(ROOT, "reproducers", r.file)];
  if (r.args === "runs") args.push(String(Math.min(50, Math.max(1, Math.floor(Number(body.runs) || r.defaultRuns || 10)))));
  if (r.args === "url") {
    const u = String(body.url || "http://localhost:6333");
    if (!/^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?\/?$/.test(u)) return new Response("only a localhost Qdrant URL is allowed", { status: 400 });
    args.push(u);
  }

  const enc = new TextEncoder();
  const stream = new ReadableStream({
    start(ctrl) {
      const t0 = Date.now();
      const child = spawn(python(), ["-u", ...args], { cwd: ROOT, env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
      const send = (s: string) => {
        try {
          ctrl.enqueue(enc.encode(s));
        } catch {
          /* client went away */
        }
      };
      send(`$ python ${path.relative(ROOT, args[0]).replace(/\\/g, "/")} ${args.slice(1).join(" ")}\n`);
      child.stdout.on("data", (d) => send(d.toString()));
      child.stderr.on("data", (d) => send(d.toString()));
      child.on("error", (e) => {
        send(`\n[failed to start python: ${e.message}]\n`);
        ctrl.close();
      });
      child.on("close", (code) => {
        send(`\n[exit ${code} · ${((Date.now() - t0) / 1000).toFixed(1)} s]\n`);
        ctrl.close();
      });
      req.signal.addEventListener("abort", () => child.kill());
    },
  });
  return new Response(stream, { headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store", "X-Accel-Buffering": "no" } });
}
