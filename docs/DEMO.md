# Demo day guide

## Before the panel (30 minutes early)

1. Open **Docker Desktop** and wait for *Engine running*.
2. Double-click **`run_dashboard.bat`**. The first run installs everything and downloads two Qdrant versions.
   The browser opens at `http://localhost:8765`; both chips at the top right should be green
   (*latest: Qdrant 1.19.2*, *old: Qdrant 1.19.0*).
3. Click each Run button once to warm up, then refresh the page.

## During the demo (about 5 minutes, scroll top to bottom)

| Section | Click | What to say |
|---|---|---|
| Hero | nothing | "We test vector databases against their own written promises. We found three real bugs in Qdrant, and one of them is still in the latest release." |
| How it works | nothing (animated) | "The same random operations go to Qdrant and to a brute-force truth model; a judge compares every answer; a failure is shrunk into a short bug report." |
| Live demo 1 | **Run on Qdrant 1.19.0** | "Six steps our tool found by itself. Point 163 is deleted, then a setting changes during background work... and the deleted point comes back (red square). It stays after the database settles, after a restart and even after an upgrade." Then **Run on 1.19.2**: "Fixed in 1.19.1; every attempt is correct." |
| Live demo 2 | **Run on the latest Qdrant** | "This filter can never match anything. Without an index Qdrant is right. Add an index, which should only make it faster, and two points come back. Every release since 1.15 has this. The bar shows each release we tested." |
| Live demo 3 | pick F03, **Plant the bug and hunt** | "Here we know the answer: we plant a bug and watch the tool find it and shrink 25 operations to 2." |
| Live demo 4 | **Start stress test** | "Live against the latest release: hundreds of checked answers, about 80% of them while Qdrant reorganises itself, zero violations." |
| Results | hover the bars | "Two years of releases: blue bars vanish at 1.19.1 (bug D1 fixed), orange at 1.18.1 (bug D2 fixed). Removing any ingredient of the tool loses the bug; crash-oriented testing never sees it." |

The terminal version still works: `run_demo.bat` (now five steps, the last one shows bug D3).

## Questions you will probably get

**"Search is approximate. How do you know the right answer?"**
Most properties do not depend on approximation: a deleted point must never come back, every result must match
the filter, and exact-mode search must equal brute force. We check those exactly against a brute-force model,
and we only treat as a contract what the vendor's own documentation promises.

**"Are these bugs really new?"**
D1 and D2 were fixed by Qdrant in 1.19.1 and 1.18.1; we rediscovered them from the outside, without the source
code, and showed D1 survives restarts and upgrades. D3 is in every released version up to today (1.19.2); Qdrant
fixed it on its development branch four days before our run, but no release contains the fix yet.

**"How is this different from VDBFuzz (ICSE 2026)?"**
VDBFuzz finds crashes. Our tool finds silent wrong answers, which the bug studies show are the larger class
(43% of studied defects, against 23% crashes).

**"What are metamorphic relations?"**
Checks that compare the database with itself. Example: a collection that went through many inserts, deletes
and rebuilds must answer exactly like a fresh collection loaded with the same final contents.

**"What is next?"**
Adding Milvus and other databases, an oracle for time-bounded consistency levels, and testing asynchronous
writes and distributed deployments.

## If something goes wrong

| Problem | Fix |
|---|---|
| "Docker Desktop is not running" message | Start Docker Desktop, wait for *Engine running*, run again. Steps 1-2 still run without it. |
| `python` not found | Install Python 3.11 with "Add python.exe to PATH" ticked. |
| Installation failed | Delete the `.venv` folder and run `run_demo.bat` again. |
| Anything else live | Show `docs/demo_recorded_output.txt` and the result files in `results/`. |
