"""Replays the board's Snake log and checks every network output against the integer model."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT.parent / "tensor-accelerator")]
from host.ta.model import load, run_batch
from nn.env import Env


class Mismatch(Exception):
    pass


def replay(lines, artifact=None):
    artifact = artifact or load(ROOT / "nn/model.json")
    env, steps, scores, times, step, over, score = None, 0, [], [], 0, 0, 0
    for line in lines:
        words = line.split()
        if words[:2] == ["AI", "seed"]:
            if env and not over:
                raise Mismatch(f"a new game began after step {step}, but the game was not over")
            env, step, over, score = Env([int(words[2]) & 0xFFFFFFFF]), 0, 0, 0
        elif words[:2] == ["AI", "step"] and env:
            number, had, *out = map(int, words[2:7])
            if over or number != step or had != score:
                raise Mismatch(f"step {number} score {had}, expected step {step} score {score}, over {over}")
            expected = run_batch(artifact, env.look()[0])[0][0]
            if list(expected) != out:
                raise Mismatch(f"step {number}: outputs {out}, expected {list(expected)}")
            if int(words[10]):
                raise Mismatch(f"step {number}: the board counted {words[10]} differences between accelerator and CPU")
            (over,), (score,) = env.step([int(np.argmax(expected))])
            step, steps = step + 1, steps + 1
            times.append(tuple(map(int, words[7:10])))
            if over:
                scores.append(int(score))
    return {"games": len(scores), "steps": steps, "scores": scores, "times": times}


if __name__ == "__main__":
    result = replay(Path(sys.argv[1]).read_text().splitlines())
    print(f"REPLAY_PASS {result['games']} games, {result['steps']} steps, scores {result['scores']}")
