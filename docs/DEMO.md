# Demo day guide

## Before the panel (do this 30 minutes early)

1. Open **Docker Desktop** and wait until it says *Engine running*.
2. Double-click **`run_demo.bat`** (Windows) or run `./run_demo.sh` (macOS/Linux) once. The first run installs
   everything and downloads the Qdrant database; later runs start in seconds.
3. Check the last lines show the summary with four rows. If they do, you are ready.
4. Keep `docs/demo_recorded_output.txt` open in a second window as a backup.

## During the demo (about 80 seconds of running)

Run `run_demo.bat` again (or `python scripts/demo.py` in a terminal where `.venv` is activated) and talk
through the four steps as they appear.

| Step | What appears | What to say |
|---|---|---|
| 1 | `63 passed` | "Every part of the tool has unit tests: the filter semantics, the reference model, every oracle and the shrinker." |
| 2 | fault detected, 40 -> 4 operations | "We plant a bug where deleted points come back after an index rebuild. The tool finds it from random operation sequences and shrinks the failing run to the four operations that matter: insert, delete, rebuild, read. That short script is the bug report." |
| 3 | 600 operations, 0 violations | "Now the real Qdrant engine. We force it to vacuum, merge and re-index during the test; in our measurements 78% of queries ran mid-reorganisation. Every documented guarantee held." |
| 4 | the side-by-side null example | "Here is what we did find. The same null value is stored by `upsert` but deletes the key with `set_payload`. The documentation never says this, the vendor's own client library behaves differently, and it changes what the `is_null` filter returns. It is in every release from 1.10 to 1.19." |

## Questions you will probably get

**"Search is approximate. How do you know the right answer?"**
Most properties do not depend on approximation: a deleted point must never come back, every result must match
the filter, and exact-mode search must equal brute force. We check those exactly against a brute-force model,
and we only treat as a contract what the vendor's own documentation promises.

**"Why didn't you find a real engine bug?"**
That is itself the result for Qdrant 1.19.1 under heavy background reorganisation. We did find a documentation
gap, and the tool catches every one of the 14 planted faults, while plain random API testing with a crash
check catches none of them.

**"How is this different from VDBFuzz (ICSE 2026)?"**
VDBFuzz finds crashes. Our tool finds silent wrong answers, which the bug studies show are the larger class
(43% of studied defects, against 23% crashes).

**"What are metamorphic relations?"**
Checks that compare the database with itself. Example: a collection that went through many inserts, deletes
and rebuilds must answer exactly like a fresh collection loaded with the same final contents.

**"What is next?"**
Running the same campaign across older Qdrant releases (preliminary runs show many violations before 1.19),
adding Milvus, and testing asynchronous writes and distributed deployments.

## If something goes wrong

| Problem | Fix |
|---|---|
| "Docker Desktop is not running" message | Start Docker Desktop, wait for *Engine running*, run again. Steps 1-2 still run without it. |
| `python` not found | Install Python 3.11 with "Add python.exe to PATH" ticked. |
| Installation failed | Delete the `.venv` folder and run `run_demo.bat` again. |
| Anything else live | Show `docs/demo_recorded_output.txt` and the result files in `results/`. |
