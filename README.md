# Undervisited Radar — Rank the Next Roblox Breakout

[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/4Quaranz/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/4Quaranz/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

A small offline forecaster that reads one snapshot of Roblox game records
and ranks the undervisited games most likely to blow up. Only games under
25,000 total visits can be picked; the program has to tell a genuine climb
from a single viral day.

## How it works

For every game it measures five signals from the last 14 days of visits:

- **Recent level** — upper median of the last 3 active days.
- **Trend** — Theil-Sen slope of log daily visits, so one spike day cannot
  fake momentum the way an ordinary least-squares line would.
- **Week ratio** — median of the second half of the window over the median
  of the first half.
- **Spike penalty** — biggest day over the typical day; a one-day wonder
  gets marked down.
- **Staying power** — favorites share and average session length.

Each signal is z-scored inside the snapshot, then combined:

```
score = 1.3*z(log10(level+1)) + 0.7*z(slope) + 0.5*log10(week_ratio)
      + 0.3*z(session) - 0.5*z(spike) + 0.3*z(log10(visits+1))
```

The shortlist length adapts to the whole platform's mood, read off the
median Theil-Sen slope over every game in the snapshot:

| median slope | picks |
| --- | --- |
| < -0.014 | 0 — a dead week, say nothing |
| < 0.000 | 4 |
| < 0.015 | 7 |
| otherwise | 10 |

A week where nothing breaks out is passed only by an empty list, so
staying silent on a dead week is worth as much as a good shortlist on a
live one.

## Run it

```sh
python3 main.py < snapshot.json
```

Contract (per RULES.txt): the grader mounts the case at `/input/<id>.in`
and reads the answer from `/output/<id>.out`. With no `/input` file the
program falls back to stdin/stdout, which is how you test it locally:

```sh
python3 main.py < examples/input/p01.in
# {"ranked":["g...","g...", ...]}
```

Pure Python 3.13 standard library — no dependencies, no network, no
randomness, deterministic byte-for-byte across runs.
