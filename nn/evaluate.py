"""Scores the Snake players on seeds that training never saw."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT.parent / "tensor-accelerator")]
from host.ta.model import load, run_batch
from nn.env import SIMPLE, TEACHER, Env, play
from nn.train import seeds

TEST_SEEDS = 2_000_000


def play_network(artifact, first, n):
    env, done, scores, over = Env(seeds(first, n)), np.zeros(n, bool), None, None
    while not done.all():
        inputs, _ = env.look()
        over, scores = env.step(run_batch(artifact, inputs)[0].argmax(1))
        done = over > 0
    return over, scores


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
    test = seeds(TEST_SEEDS, n)
    lines = [f"{n} games each on the same seeds, simulated on the PC. Apples eaten; the board is full at 213."]
    results = {"simple rules": play(SIMPLE, test), "network, INT8": play_network(load(ROOT / "nn/model.json"), TEST_SEEDS, n), "teacher": play(TEACHER, test)}
    for name, (over, s) in results.items():
        error = s.std(ddof=1) / np.sqrt(n)
        lines.append(f"{name}: mean {s.mean():.1f} (standard error {error:.1f}), median {np.median(s):.0f}, 10th to 90th percentile "
                     f"{np.percentile(s, 10):.0f} to {np.percentile(s, 90):.0f}, best {s.max()}; died {np.mean(over == 1):.1%}, "
                     f"starved {np.mean(over == 2):.1%}, full board {np.mean(over == 3):.1%}")
    wins = np.mean(results["network, INT8"][1] > results["simple rules"][1])
    lines.append(f"the network ate more than the simple player in {wins:.1%} of the games")
    (ROOT / "results/nn").mkdir(exist_ok=True)
    (ROOT / "results/nn/evaluation.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
