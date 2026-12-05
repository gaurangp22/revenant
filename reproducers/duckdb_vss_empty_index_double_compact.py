"""Minimal reproducer: DuckDB + vss segfaults when an empty HNSW index is
compacted twice.

Found by VecContract (MR1_idempotence repeats every write, so a single
"rebuild" became two PRAGMA hnsw_compact_index calls). Further reduction by
hand showed that no inserts, CHECKPOINT or persistence setting are needed.

Observed (Dec 2026): DuckDB 2.0.1 on Linux x86_64 (SIGSEGV) and Windows 11
(0xc0000005 / 0xc0000374), and DuckDB 1.5.6 and 1.4.4 on Linux. The crash is
intermittent (roughly 45-80% of runs), so the script runs the statements in
fresh subprocesses and reports how many crashed.

Usage: python duckdb_vss_empty_index_double_compact.py [runs]
"""
import subprocess
import sys

WORKER = r"""
import duckdb
con = duckdb.connect(":memory:")
con.execute("INSTALL vss; LOAD vss")
con.execute("CREATE TABLE pts (id BIGINT PRIMARY KEY, vec FLOAT[8])")
con.execute("CREATE INDEX idx_vec ON pts USING HNSW (vec)")
con.execute("PRAGMA hnsw_compact_index('idx_vec')")
con.execute("PRAGMA hnsw_compact_index('idx_vec')")  # crashes here
print("OK")
"""


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    crashes = 0
    for i in range(n):
        p = subprocess.run([sys.executable, "-c", WORKER], capture_output=True, text=True, timeout=60)
        if p.returncode != 0 and "Error" in p.stderr:
            print(p.stderr.strip().splitlines()[-1])
            sys.exit(2)
        crashed = p.returncode != 0
        crashes += crashed
        print(f"run {i + 1}/{n}: {'CRASH rc=' + hex(p.returncode & 0xFFFFFFFF) if crashed else 'OK'}")
    print(f"crashed in {crashes} of {n} runs")
    sys.exit(1 if crashes else 0)


if __name__ == "__main__":
    main()
