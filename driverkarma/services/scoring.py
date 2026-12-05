"""Driving score calculation, done on the backend so the Android and iOS apps
always get the same result for the same drive.

The backend finds penalty events in the drive's GPX track (event_detector.py);
this module turns those events into a 0-100 score and short scoring notes.

Deductions are scaled by distance, so a long drive isn't punished just for being long:
each penalty's weight is what it costs per REFERENCE_DISTANCE_M (10 km) of driving.
  deduction = (sum of the weights) x (10 km / distance driven)
  score     = 100 - deduction, rounded down, never below 0
Drives shorter than MIN_SCORING_DISTANCE_M (5 km) count as 5 km, so one event on a very
short trip can't wipe out the score. Rounding down means any penalty costs at least 1 point.

PLACEHOLDER WEIGHTS: the penalty types, point deductions and distances below are a first
draft for the team to agree on. Change them here and nowhere else.
"""

import math
from collections import Counter
from typing import Iterable, Literal

MAX_SCORE = 100
MIN_SCORE = 0

REFERENCE_DISTANCE_M = 10_000   # PENALTY_WEIGHTS are the cost per 10 km of driving
MIN_SCORING_DISTANCE_M = 5_000  # shorter drives are scored as if they were 5 km

# Penalty types the database accepts. Keep in sync with PENALTY_WEIGHTS and PENALTY_LABELS
# (tests/test_scoring.py checks this).
PenaltyType = Literal["hard_brake", "hard_acceleration", "sharp_turn", "speeding", "phone_use"]

# Points taken off the score for each event of a given type, per 10 km of driving.
# The detector only finds hard_brake, hard_acceleration and speeding for now;
# sharp_turn and phone_use stay so they match the database's penalty_type list.
PENALTY_WEIGHTS: dict[str, int] = {
    "hard_brake": 5,
    "hard_acceleration": 5,
    "sharp_turn": 4,
    "speeding": 8,
    "phone_use": 10,
}

# Wording used in the scoring notes, as (singular, plural)
PENALTY_LABELS = {
    "hard_brake": ("harsh braking event", "harsh braking events"),
    "hard_acceleration": ("hard acceleration", "hard accelerations"),
    "sharp_turn": ("sharp turn", "sharp turns"),
    "speeding": ("speeding event", "speeding events"),
    "phone_use": ("phone use event", "phone use events"),
}


def distance_factor(distance_m: float) -> float:
    """How much each weight is multiplied by for a drive of this length (1.0 at 10 km)"""
    return REFERENCE_DISTANCE_M / max(distance_m, MIN_SCORING_DISTANCE_M)


def calculate_score(penalty_types: Iterable[str], distance_m: float) -> tuple[int, str]:
    """Return (score, scoring_notes) for a drive of distance_m metres with the given penalty events."""
    counts = Counter(penalty_types)

    unknown = set(counts) - set(PENALTY_WEIGHTS)
    if unknown:
        raise ValueError(f"Unknown penalty type(s): {', '.join(sorted(unknown))}")

    deduction = sum(PENALTY_WEIGHTS[ptype] * n for ptype, n in counts.items()) * distance_factor(distance_m)
    # round(..., 6) first so floating-point dust like 94.99999999 doesn't round down to 94
    score = max(MIN_SCORE, math.floor(round(MAX_SCORE - deduction, 6)))

    if not counts:
        return score, "No penalties"

    parts = []
    # Biggest deductions first so the notes lead with what cost the most
    for ptype, n in sorted(counts.items(), key=lambda kv: -PENALTY_WEIGHTS[kv[0]] * kv[1]):
        singular, plural = PENALTY_LABELS[ptype]
        parts.append(f"{n} {singular if n == 1 else plural}")
    return score, ", ".join(parts)
