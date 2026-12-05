import { readFile } from "node:fs/promises";
import path from "node:path";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

/** Serves the latest build of the journal paper. */
export async function GET() {
  try {
    const pdf = await readFile(path.resolve(process.cwd(), "..", "paper", "journal", "main_tse.pdf"));
    return new Response(new Uint8Array(pdf), { headers: { "Content-Type": "application/pdf", "Cache-Control": "no-store" } });
  } catch {
    return new Response("Paper PDF not built yet: run paper/journal/build.sh", { status: 404 });
  }
}
