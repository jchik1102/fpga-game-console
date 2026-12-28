"""Trains the Snake network by imitating a path-finding player."""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nn.env import INPUTS, Env


def seeds(first, n):
    return (np.arange(first, first + n, dtype=np.uint64) * 2654435769 % 2**32).astype(np.uint32) | 1


def network(hidden):
    sizes, layers = [INPUTS, *hidden, 3], []
    for a, b in zip(sizes, sizes[1:]):
        layers += [nn.Linear(a, b), nn.ReLU()]
    return nn.Sequential(*layers[:-1])


def play(model, first, n):
    env, scores, done = Env(seeds(first, n)), None, None
    while done is None or not done.all():
        inputs, _ = env.look()
        with torch.no_grad():
            turns = model(torch.from_numpy(inputs).float() / 127).argmax(1).numpy()
        over, scores = env.step(turns)
        done = over > 0
    return scores, over


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--minutes", type=float, default=40)
    parser.add_argument("--hidden", type=int, nargs="+", default=[72, 32])
    parser.add_argument("--games", type=int, default=2048)
    parser.add_argument("--threads", type=int, default=10)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", default="build/nn")
    args = parser.parse_args()
    torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed)
    chooser = np.random.default_rng(args.seed)
    model = network(args.hidden)
    print("weights:", sum(m.weight.numel() for m in model if isinstance(m, nn.Linear)), flush=True)
    optimizer = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-4)
    capacity = 3_000_000
    pool_x, pool_y, filled, at = np.zeros((capacity, INPUTS), np.int8), np.zeros(capacity, np.uint8), 0, 0
    env = Env(seeds(10_000_000 * args.seed, args.games))
    Path(args.out).mkdir(parents=True, exist_ok=True)
    start, best, round_ = time.time(), -1.0, 0
    while (spent := (time.time() - start) / 60) < args.minutes:
        help_ = 1.0 if round_ < 10 else 0.3 if round_ < 30 else 0.02
        for _ in range(32):
            x, y = env.look(teach=True)
            with torch.no_grad():
                turns = model(torch.from_numpy(x).float() / 127).argmax(1).numpy().astype(np.uint8)
            env.step(np.where(chooser.random(args.games) < help_, y, turns), again=True)
            where = np.arange(at, at + args.games) % capacity
            pool_x[where], pool_y[where] = x, y
            at, filled = (at + args.games) % capacity, min(filled + args.games, capacity)
        for group in optimizer.param_groups:
            group["lr"] = 2e-3 * 0.5 * (1 + np.cos(np.pi * spent / args.minutes)) + 2e-5
        total = 0.0
        for _ in range(48):
            pick = chooser.integers(0, filled, 4096)
            loss = nn.functional.cross_entropy(model(torch.from_numpy(pool_x[pick]).float() / 127), torch.from_numpy(pool_y[pick]).long())
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            total += loss.item()
        round_ += 1
        if round_ % 20 == 0:
            scores, over = play(model, 1_000_000, 500)
            print(f"{spent:.1f} min, round {round_}: loss {total / 48:.3f}, validation mean {scores.mean():.1f} median {np.median(scores):.0f}, "
                  f"died {np.mean(over == 1):.2f} starved {np.mean(over == 2):.2f}", flush=True)
            if scores.mean() > best:
                best = scores.mean()
                torch.save({"hidden": args.hidden, "state": model.state_dict(), "validation": best}, Path(args.out) / "model.pt")
    print(f"TRAINED best validation mean {best:.1f}", flush=True)


if __name__ == "__main__":
    main()
