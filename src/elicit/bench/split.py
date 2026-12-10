"""Fixed development and test task samples.

Prompts and policy settings are tuned on the development tasks only. The test
tasks are drawn from the remaining tasks with the same seed and are used once,
for the reported comparison.
"""

from __future__ import annotations

import random

from ..config import Config
from .fetch import bench_root


def all_tasks(config: Config) -> list[str]:
    root = bench_root() / "data" / "reconstruction" / config.benchmark["databench"] / "tasks"
    return sorted(p.name for p in root.iterdir() if p.is_dir() and p.name != "example")


def splits(config: Config) -> dict[str, list[str]]:
    tasks = all_tasks(config)
    rng = random.Random(int(config.benchmark["split_seed"]))
    shuffled = tasks[:]
    rng.shuffle(shuffled)
    n_dev = int(config.benchmark["dev_tasks"])
    n_test = int(config.benchmark["test_tasks"])
    dev = sorted(shuffled[:n_dev])
    test = sorted(shuffled[n_dev : n_dev + n_test])
    return {"dev": dev, "test": test}
