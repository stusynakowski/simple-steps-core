"""What writing and reading a step's table to disk costs, by size: the
evidence for the data manager's tiers (object-model.md §18.8). Re-run it on
the machine (or container) that matters.

    .venv/bin/python docs/design/grid-probes/disk_tiers.py
"""
import time, os, tempfile
import numpy as np, pandas as pd
d = tempfile.mkdtemp()
print(f"{'rows':>10} {'MB in memory':>13} {'write s':>8} {'read s':>7} {'MB on disk':>11} {'read 1k rows s':>15}")
for n in (1_000, 10_000, 100_000, 1_000_000, 10_000_000):
    df = pd.DataFrame(np.random.rand(n, 10), columns=[f"c{i}" for i in range(10)])
    df["k"] = np.random.choice(["a", "b", "c"], n)
    mb = df.memory_usage(deep=True).sum() / 1e6
    p = os.path.join(d, f"t{n}.parquet")
    t = time.perf_counter(); df.to_parquet(p, row_group_size=100_000); w = time.perf_counter() - t
    t = time.perf_counter(); pd.read_parquet(p); r = time.perf_counter() - t
    import pyarrow.parquet as pq
    t = time.perf_counter(); pq.ParquetFile(p).read_row_group(0).slice(0, 1000).to_pandas(); r1 = time.perf_counter() - t
    print(f"{n:>10,} {mb:>13.1f} {w:>8.3f} {r:>7.3f} {os.path.getsize(p)/1e6:>11.1f} {r1:>15.4f}")
