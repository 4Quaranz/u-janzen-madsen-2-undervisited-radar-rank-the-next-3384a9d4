#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot of Roblox game records and writes a ranked shortlist
of the eligible games (under 25,000 total visits) most likely to pass
100,000 visits within the next 30 days.

Contract (RULES.txt wins over the brief): read /input/<id>.in, write
/output/<id>.out. When no /input file exists (local testing), read the
snapshot from stdin and write the answer to stdout.

Method, per game:
  * level   -- upper median of the last 3 active (non-zero) daily visits.
  * slope   -- Theil-Sen slope of log daily visits over the active days,
               so one viral day cannot fake a trend.
  * week_ratio -- median of the second half of the 14 days over the
               median of the first half.
  * spike   -- max daily visits over the median daily visits.
  * fav_rate / session -- favorites share and average session length,
               the staying-power signals.

Score (z-scores taken inside the snapshot, over the eligible games):

    1.3*z(log10(level+1)) + 0.7*z(slope) + 0.5*log10(week_ratio)
    + 0.3*z(session) - 0.5*z(spike) + 0.3*z(log10(visits+1))

Shortlist length adapts to the whole platform's mood, measured by the
median Theil-Sen slope over every game in the snapshot:

    median slope < -0.014 -> 0 picks (a dead week: say nothing)
    median slope <  0.000 -> 4 picks
    median slope <  0.015 -> 7 picks
    otherwise            -> 10 picks

Pure Python 3.13 standard library, deterministic: no randomness, no
clock, no network. Ties break on favorites rate, then on numeric id.
"""

import json
import math
import os
import sys

MAX_VISITS = 25000
MAX_PICKS = 10


def median(values):
    """Ordinary median of a non-empty list of numbers."""
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def upper_median(values):
    """Upper median: the higher middle value for even counts."""
    ordered = sorted(values)
    return float(ordered[len(ordered) // 2])


def theil_sen(points):
    """Median of all pairwise slopes of (x, y) points.

    With fewer than two points there is no slope; return 0.0.
    """
    if len(points) < 2:
        return 0.0
    slopes = []
    for i in range(len(points)):
        xi, yi = points[i]
        for j in range(i + 1, len(points)):
            xj, yj = points[j]
            if xj != xi:
                slopes.append((yj - yi) / (xj - xi))
    if not slopes:
        return 0.0
    return median(slopes)


def zscores(values):
    """Population z-scores; a flat column scores 0 for every game."""
    n = len(values)
    if n == 0:
        return []
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / n
    sd = math.sqrt(var)
    if sd == 0.0:
        return [0.0] * n
    return [(v - mean) / sd for v in values]


def game_features(game):
    """Per-game signals, computed once and reused for scoring."""
    daily = [max(0, int(v)) for v in game.get("daily_visits") or []]
    visits = int(game.get("visits") or 0)
    active = [(i, v) for i, v in enumerate(daily) if v > 0]

    # Recent level: upper median of the last three active days.
    if active:
        recent = [v for _, v in active[-3:]]
        level = upper_median(recent)
    else:
        level = 0.0

    # Trend: Theil-Sen slope of log daily visits on the active days.
    if len(active) >= 2:
        log_points = [(i, math.log(v)) for i, v in active]
        slope = theil_sen(log_points)
    else:
        slope = 0.0

    # Week ratio: second-half median over first-half median.
    if daily:
        half = len(daily) // 2
        first, second = daily[:half], daily[half:]
        med_first = median(first) if first else 0.0
        med_second = median(second) if second else 0.0
        if med_first > 0:
            week_ratio = med_second / med_first
        elif med_second > 0:
            week_ratio = 2.0
        else:
            week_ratio = 1.0
        week_ratio = max(week_ratio, 0.05)
    else:
        week_ratio = 1.0

    # Spike: biggest day against the typical day.
    if daily:
        med_daily = median(daily)
        peak = max(daily)
        if med_daily > 0:
            spike = peak / med_daily
        elif peak > 0:
            spike = 2.0
        else:
            spike = 1.0
    else:
        spike = 1.0

    fav_rate = 0.0
    if visits > 0:
        fav_rate = int(game.get("favorites") or 0) / visits
    session = float(game.get("avg_session_min") or 0.0)

    return {
        "id": str(game.get("id")),
        "visits": visits,
        "level": level,
        "slope": slope,
        "week_ratio": week_ratio,
        "spike": spike,
        "fav_rate": fav_rate,
        "session": session,
    }


def shortlist_size(all_slopes):
    """Adaptive shortlist length from the platform-wide median slope."""
    if not all_slopes:
        return 0
    med = median(all_slopes)
    if med < -0.014:
        return 0
    if med < 0.0:
        return 4
    if med < 0.015:
        return 7
    return MAX_PICKS


def rank(snapshot):
    games = snapshot.get("games") or []

    # Platform mood first: median slope over every game in the snapshot.
    all_features = [game_features(g) for g in games]
    size = shortlist_size([f["slope"] for f in all_features])
    if size == 0:
        return []

    eligible = [f for f in all_features if f["visits"] < MAX_VISITS]
    if not eligible:
        return []

    z_level = zscores([math.log10(f["level"] + 1.0) for f in eligible])
    z_slope = zscores([f["slope"] for f in eligible])
    z_session = zscores([f["session"] for f in eligible])
    z_spike = zscores([f["spike"] for f in eligible])
    z_visits = zscores([math.log10(f["visits"] + 1.0) for f in eligible])

    scored = []
    for i, f in enumerate(eligible):
        score = (
            1.3 * z_level[i]
            + 0.7 * z_slope[i]
            + 0.5 * math.log10(f["week_ratio"])
            + 0.3 * z_session[i]
            - 0.5 * z_spike[i]
            + 0.3 * z_visits[i]
        )
        scored.append((score, f))

    def sort_key(item):
        score, f = item
        digits = "".join(ch for ch in f["id"] if ch.isdigit())
        num = int(digits) if digits else 0
        return (-score, -f["fav_rate"], num, f["id"])

    scored.sort(key=sort_key)
    return [f["id"] for _, f in scored[:size]]


def find_case_file():
    """Return (case_id, input_path) from /input, or None for stdin mode."""
    in_dir = "/input"
    if os.path.isdir(in_dir):
        names = sorted(n for n in os.listdir(in_dir) if n.endswith(".in"))
        if names:
            case_id = names[0][:-3]
            return case_id, os.path.join(in_dir, names[0])
    return None


def main(argv):
    out_path = None
    try:
        if len(argv) > 1 and argv[1].endswith(".in"):
            with open(argv[1], "rb") as fh:
                raw = fh.read()
            out_path = argv[2] if len(argv) > 2 else None
        else:
            found = find_case_file()
            if found is not None:
                case_id, in_path = found
                with open(in_path, "rb") as fh:
                    raw = fh.read()
                out_path = os.path.join("/output", case_id + ".out")
            else:
                raw = sys.stdin.buffer.read()
                out_path = None

        snapshot = json.loads(raw.decode("utf-8-sig"))
        answer = json.dumps({"ranked": rank(snapshot)},
                            separators=(",", ":")) + "\n"
        if out_path is not None:
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as fh:
                fh.write(answer)
        else:
            sys.stdout.write(answer)
    except Exception:
        # Never crash the run: an empty shortlist is a valid answer.
        import traceback

        traceback.print_exc(file=sys.stderr)
        empty = '{"ranked":[]}\n'
        try:
            if out_path is not None:
                os.makedirs(os.path.dirname(out_path), exist_ok=True)
                with open(out_path, "w", encoding="utf-8") as fh:
                    fh.write(empty)
            else:
                sys.stdout.write(empty)
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
