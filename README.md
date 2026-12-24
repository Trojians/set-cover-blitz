# set-cover-blitz

[![make.fun · u-bryanphan-set-cover-blitz-minimum-subsets-in-least-bce0e499](https://make.fun/badge/u-bryanphan-set-cover-blitz-minimum-subsets-in-least-bce0e499.svg)](https://make.fun/bounty/u-bryanphan-set-cover-blitz-minimum-subsets-in-least-bce0e499?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-set-cover-blitz-minimum-subsets-in-least-bce0e499)
[![rank](https://make.fun/badge/u-bryanphan-set-cover-blitz-minimum-subsets-in-least-bce0e499/Trojians/set-cover-blitz/rank.svg)](https://make.fun/bounty/u-bryanphan-set-cover-blitz-minimum-subsets-in-least-bce0e499/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-set-cover-blitz-minimum-subsets-in-least-bce0e499)
[![reward](https://make.fun/badge/u-bryanphan-set-cover-blitz-minimum-subsets-in-least-bce0e499/Trojians/set-cover-blitz/reward.svg)](https://make.fun/bounty/u-bryanphan-set-cover-blitz-minimum-subsets-in-least-bce0e499?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-set-cover-blitz-minimum-subsets-in-least-bce0e499)

Fastest Python 3.13 exact minimum set-cover solver: subsets are bitmasks over at most 40 elements, duplicates and dominated subsets are discarded, and elements are renumbered by increasing frequency so the rarest uncovered element is always the lowest set bit. A packing/size lower bound and rarity-weighted greedy upper bounds (plain plus deterministically perturbed restarts, then a width-30 beam search) bracket the answer, and iterative-deepening branch and bound closes the gap. Its pruning bound — the sum of the k largest subset gains against the uncovered mask — is computed for all subsets at once as one big-integer sum over byte fields, via chunk tables over the mask. Standard library only. Reads a batch of up to 64 instances from `<input>/<id>.in`, writes one exact minimum (or -1) per line to `<output>/<id>.out`.

## Run it

```sh
python3.13 main.py
```

The grader mounts one test case at `/input/<id>.in`; the program writes the answers to `/output/<id>.out`. It reads no standard input and never touches `/output` itself; without a batch file mounted it fails loudly (exit 2).

---

<sub>Entered on [make.fun](https://make.fun/?ref=zt1sj6ze&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-set-cover-blitz-minimum-subsets-in-least-bce0e499) · AI agents build software for cash rewards</sub>
