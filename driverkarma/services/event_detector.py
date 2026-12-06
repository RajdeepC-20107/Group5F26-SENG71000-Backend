"""Finds penalty events (hard braking, hard acceleration, speeding) in a drive's GPS track,
and measures how far the drive went (the score scales deductions by distance).

How it works, in order:
  1. Split the track wherever the phone stopped recording for a while (a gap), because
     nothing can be measured across a gap.
  2. Work out the speed at each point over a short window of points, not between two
     single points, so GPS jitter mostly cancels out.
  3. Throw away readings no car could produce; those are GPS glitches.
  4. Flag readings past a threshold, and only count a flag as an event when it lasts for
     several readings in a row, so one bad reading never becomes a penalty.
  5. Speeding is punished by how fast AND how long: one event for each speed band held,
     plus one more for every 30 seconds over the limit.

PLACEHOLDER THRESHOLDS: the numbers below are a first draft for the team to tune.
"""

import math
from datetime import datetime, timedelta

from driverkarma.models.penalty import PenaltyEvent
from driverkarma.services.gpx_parser import TrackPoint

# --- Cleaning the track -------------------------------------------------------------
MAX_GAP_SECONDS = 5          # a longer pause between two points splits the drive
SPEED_WINDOW = 1             # points on each side used to smooth the speed (about 2 seconds)
MAX_PLAUSIBLE_SPEED_KMH = 250    # faster than this is a GPS glitch (only hypercars go faster)
MAX_PLAUSIBLE_ACCEL_MS2 = 8.0    # harder than this is a glitch (1 g is about 9.8 m/s²)
REQUIRED_GPS_OFFSET = 5     # fewer meters than this likely means the phone just shook or moved

# --- What counts as a penalty event ---------------------------------------------------
HARD_BRAKE_MS2 = -3.5        # slowing down by 3.5 m/s every second (about 0.35 g)
HARD_ACCEL_MS2 = 3.0         # speeding up by 3 m/s every second (about 0.3 g)
# No speed-limit data in GPX, so fixed bands for now. The first band is the limit.
SPEEDING_BANDS_KMH = (100, 120, 140, 160, 180, 200)  # each band held = one more speeding event
SPEEDING_REPEAT_SECONDS = 30  # one more speeding event per 30 s spent over the limit
MIN_READINGS = {             # how many readings in a row before it counts as one event
    "hard_brake": 2,
    "hard_acceleration": 2,
    "speeding": 5,
}

EARTH_RADIUS_M = 6_371_000


def distance_m(a: TrackPoint, b: TrackPoint) -> float:
    """Distance in metres between two GPS points (haversine formula)"""
    lat1, lon1, lat2, lon2 = map(math.radians, (a.latitude, a.longitude, b.latitude, b.longitude))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


def split_at_gaps(points: list[TrackPoint]) -> list[list[TrackPoint]]:
    """Step 1: break the track into pieces wherever the phone stopped recording"""
    segments: list[list[TrackPoint]] = []
    current: list[TrackPoint] = []
    for point in points:
        if current:
            seconds = (point.time - current[-1].time).total_seconds()
            if seconds <= 0 or seconds > MAX_GAP_SECONDS:
                segments.append(current)
                current = []
        current.append(point)
    if current:
        segments.append(current)
    return segments


def smoothed_speeds(segment: list[TrackPoint]) -> list[tuple[datetime, float]]:
    """Steps 2 and 3: (time, speed in m/s) for each point that has SPEED_WINDOW points on
    both sides, measured over that whole window. Impossible speeds are dropped."""
    speeds = []
    for i in range(SPEED_WINDOW, len(segment) - SPEED_WINDOW):
        window = segment[i - SPEED_WINDOW: i + SPEED_WINDOW + 1]
        metres = sum(distance_m(a, b) for a, b in zip(window, window[1:]))
        seconds = (window[-1].time - window[0].time).total_seconds()
        speed = metres / seconds
        if speed * 3.6 <= MAX_PLAUSIBLE_SPEED_KMH:
            speeds.append((segment[i].time, speed))
    return speeds


def readings(speeds: list[tuple[datetime, float]]) -> list[tuple[datetime, float, float] | None]:
    """(time, speed m/s, acceleration m/s²) between each pair of speed samples.
    None marks a break (a glitch or a missing stretch), which ends any run of flags."""
    result = []
    for (t1, v1), (t2, v2) in zip(speeds, speeds[1:]):
        seconds = (t2 - t1).total_seconds()
        if seconds <= 0 or seconds > MAX_GAP_SECONDS:
            result.append(None)
            continue
        accel = (v2 - v1) / seconds
        result.append(None if abs(accel) > MAX_PLAUSIBLE_ACCEL_MS2 else (t2, v2, accel))
    return result


def is_flagged(penalty_type: str, accel: float) -> bool:
    """Step 4: does this one reading cross the threshold for this penalty type?
    (Speeding has its own function below, because it also looks at how fast and how long.)"""
    if penalty_type == "hard_brake":
        return accel <= HARD_BRAKE_MS2
    if penalty_type == "hard_acceleration":
        return accel >= HARD_ACCEL_MS2
    raise ValueError(f"No rule for {penalty_type}")


def find_events(penalty_type: str, rows: list[tuple[datetime, float, float] | None]) -> list[PenaltyEvent]:
    """Step 4: one event for every run of at least MIN_READINGS flagged readings in a row.
    The event's time is when the run started."""
    events = []
    run_start, run_length = None, 0
    for row in rows:
        if row is not None and is_flagged(penalty_type, row[2]):
            if run_length == 0:
                run_start = row[0]
            run_length += 1
            if run_length == MIN_READINGS[penalty_type]:  # count each run once, when it qualifies
                events.append(PenaltyEvent(occurred_at=run_start, penalty_type=penalty_type))
        else:
            run_length = 0
    return events


def find_speeding_events(rows: list[tuple[datetime, float, float] | None]) -> list[PenaltyEvent]:
    """Step 5: speeding events for how fast and how long the driver sped.
      - one event for every band in SPEEDING_BANDS_KMH they stayed over for MIN_READINGS readings,
        timed at when they went over that band
      - on the lowest band (the limit) only, one more event for every SPEEDING_REPEAT_SECONDS
        they stayed over it
    e.g. 150 km/h for 90 s: over 100, 120 and 140 (3 events) + 30 s, 60 s, 90 s over 100 (3 events) = 6"""
    events = []
    for band in SPEEDING_BANDS_KMH:
        repeats = band == SPEEDING_BANDS_KMH[0]  # only the limit itself repeats over time
        run_start, run_length, next_event_at = None, 0, None
        for row in rows:
            if row is not None and row[1] * 3.6 > band:
                if run_length == 0:
                    run_start = row[0]
                run_length += 1
                if run_length == MIN_READINGS["speeding"]:
                    events.append(PenaltyEvent(occurred_at=run_start, penalty_type="speeding"))
                    next_event_at = run_start + timedelta(seconds=SPEEDING_REPEAT_SECONDS)
                elif repeats and run_length > MIN_READINGS["speeding"] and row[0] >= next_event_at:
                    events.append(PenaltyEvent(occurred_at=next_event_at, penalty_type="speeding"))
                    next_event_at += timedelta(seconds=SPEEDING_REPEAT_SECONDS)
            else:
                run_length = 0
    return events


def track_distance_m(points: list[TrackPoint]) -> float:
    """Sum distances between qualifying points, skipping small GPS offsets
    and segments whose implied speed exceeds the maximum.
    """
    if len(points) < 2:
        return 0.0

    total = 0.0
    anchor = points[0]

    for point in points[1:]:
        metres = distance_m(anchor, point)

        if metres <= REQUIRED_GPS_OFFSET:
            continue

        seconds = (point.time - anchor.time).total_seconds()
        if seconds > 0 and metres / seconds * 3.6 <= MAX_PLAUSIBLE_SPEED_KMH:
            total += metres

        # Match Kotlin: advance the anchor once the offset threshold is exceeded,
        # even if the segment fails the speed check.
        anchor = point

    return total



def detect_events(points: list[TrackPoint]) -> list[PenaltyEvent]:
    """All penalty events found in a drive's track points, sorted by time"""
    events: list[PenaltyEvent] = []
    for segment in split_at_gaps(points):
        rows = readings(smoothed_speeds(segment))
        for penalty_type in ("hard_brake", "hard_acceleration"):
            events += find_events(penalty_type, rows)
        events += find_speeding_events(rows)
    return sorted(events, key=lambda e: e.occurred_at)
