"""Measures the scanner on new random photos.  Run:  python samples/measure.py 200

A result is counted as correct if every corner is closer to the true corner than 1% of the photo's diagonal.
"""

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from samples.make_samples import make_photo  # noqa: E402
from scanner import find_paper  # noqa: E402

TABLES = {"dark table": (40, 110), "middle table": (110, 175), "very bright table": (205, 235)}


def one_photo(job):
    name, seed = job
    rng = np.random.default_rng(seed)
    low, high = TABLES[name]
    color = np.clip(rng.uniform(low, high) + rng.uniform(-15, 15, 3), 0, 255)
    size = (900, 1200)
    photo, truth = make_photo(rng, table=color, shadow=rng.uniform(0, 0.6), noise=rng.uniform(2, 10), angle=30, size=size)
    answer = find_paper(photo)
    # The list may start at another corner, which only turns the page. Compare the best turn.
    errors = [np.linalg.norm((np.roll(answer["corners"], k, axis=0) - truth) * size, axis=1).max() for k in range(4)]
    return name, answer["found"], min(errors) / np.hypot(*size) < 0.01


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    jobs = [(name, 1000 + number) for name in TABLES for number in range(count)]
    with ProcessPoolExecutor(max_workers=4) as pool:
        answers = list(pool.map(one_photo, jobs, chunksize=10))
    for name in TABLES:
        own = [a for a in answers if a[0] == name]
        correct = sum(a[1] and a[2] for a in own)
        wrong = sum(a[1] and not a[2] for a in own)
        print(f"{name:18} correct {correct:4}/{count}   wrong {wrong:4}   not found {count - correct - wrong:4}")


if __name__ == "__main__":
    main()
