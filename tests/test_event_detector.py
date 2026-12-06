"""Tests for the GPX grader (event_detector.py). No database or network needed."""
from pathlib import Path

import pytest

from driverkarma.services.event_detector import (
    MAX_PLAUSIBLE_SPEED_KMH,
    SPEEDING_BANDS_KMH,
    SPEEDING_REPEAT_SECONDS,
    detect_events,
    track_distance_m,
)
from driverkarma.services.gpx_parser import GpxParser
from track_builder import GENTLE_STOP, HARD_START, HARD_STOP, STEADY_50, at, track

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def found(points):
    """(penalty_type, occurred_at) for every event found"""
    return [(e.penalty_type, e.occurred_at) for e in detect_events(points)]


# --- Normal driving gets no penalties ---------------------------------------------------

@pytest.mark.parametrize("name", ["14-Oct-2026-2011.gpx", "14-Oct-2026-2124.gpx", "sample_drive.gpx"])
def test_real_sample_drives_have_no_events(name):
    # The 21-minute drive contains a GPS glitch that reads as 204 km/h between two points
    assert found(GpxParser().parse_points(SAMPLES / name)) == []


def test_steady_speed_has_no_events():
    assert found(track(STEADY_50)) == []


def test_single_gps_glitch_is_ignored():
    assert found(track(STEADY_50, glitch_at=60)) == []


def test_gentle_stop_is_not_a_hard_brake():
    assert found(track(GENTLE_STOP)) == []


def test_gentle_stop_and_go_traffic_has_no_events():
    cycle = [40] * 20 + [40 - i * 2.5 for i in range(16)] + [0] * 10 + [i * 2.5 for i in range(16)]
    assert found(track(cycle * 4)) == []


def test_empty_and_tiny_tracks_have_no_events():
    assert found([]) == []
    assert found(track([50])) == []
    assert found(track([50, 0])) == []


# --- Harsh driving is caught, once, at the right time --------------------------------------

def test_hard_stop_is_one_hard_brake():
    assert found(track(HARD_STOP)) == [("hard_brake", at(60))]


def test_hard_start_is_one_hard_acceleration():
    assert found(track(HARD_START)) == [("hard_acceleration", at(30))]


def speeding(points):
    """When each speeding event happened, in seconds from the start of the track"""
    return [(t - at(0)).total_seconds() for typ, t in found(points) if typ == "speeding"]


def speed_for(speed_kmh, seconds):
    """Cruise at 80, climb to speed_kmh over 10 s, hold it for `seconds`, come back down to 80"""
    ramp = [80 + (speed_kmh - 80) * i / 10 for i in range(10)]
    return [80] * 20 + ramp + [speed_kmh] * seconds + ramp[::-1] + [80] * 20


def test_brief_speeding_is_ignored():
    assert speeding(track([99] * 30 + [101, 103, 103, 103, 101] + [99] * 30)) == []


def test_just_over_the_limit_is_one_event():
    assert len(speeding(track([99] * 30 + [101] + [103] * 10 + [101] + [99] * 30))) == 1


def test_each_speed_band_held_adds_an_event():
    # Held for 10 s, so under 30 s over the limit: only the bands count.
    # 130 is over 100 and 120; 150 is also over 140; 210 is over every band up to 200.
    assert len(speeding(track(speed_for(130, 10)))) == 2
    assert len(speeding(track(speed_for(150, 10)))) == 3
    assert len(speeding(track(speed_for(210, 10)))) == len(SPEEDING_BANDS_KMH)


def test_each_band_event_is_timed_when_that_band_was_crossed():
    times = speeding(track(speed_for(150, 10)))
    assert times == sorted(times) and len(set(times)) == 3


def test_long_speeding_adds_an_event_every_30_seconds():
    # 95 s just over the limit: the first event, then 30 s, 60 s and 90 s later
    times = speeding(track([99] * 30 + [103] * 95 + [99] * 30))
    assert len(times) == 4
    assert [b - a for a, b in zip(times, times[1:])] == [SPEEDING_REPEAT_SECONDS] * 3


def test_only_the_limit_repeats_over_time():
    # 150 km/h for 90 s: over 100, 120, 140 (3) + every 30 s over 100 (3), not every 30 s per band
    assert len(speeding(track(speed_for(150, 90)))) == 6


def test_double_the_limit_costs_more_than_just_over_it():
    assert len(speeding(track(speed_for(200, 20)))) > len(speeding(track(speed_for(101, 20)))) == 1


def test_230_kmh_counts_as_real_speeding():
    # Below the 250 km/h glitch cutoff, so it's measured, not thrown away
    assert MAX_PLAUSIBLE_SPEED_KMH == 250
    assert len(speeding(track(speed_for(230, 10)))) == len(SPEEDING_BANDS_KMH)


def test_two_separate_hard_stops_are_two_events():
    events = found(track(HARD_STOP + [0, 10, 20, 30, 40, 50] + [50] * 30 + [35, 20, 5] + [0] * 10))
    assert [t for t, _ in events] == ["hard_brake", "hard_brake"]


def test_events_are_sorted_by_time():
    events = found(track(HARD_START + [60] * 10 + [45, 30, 15, 0] + [0] * 10))
    assert [t for t, _ in events] == ["hard_acceleration", "hard_brake"]
    assert events[0][1] < events[1][1]


def test_no_event_across_a_recording_gap():
    # 50 km/h, then the phone stops recording for 30 s, then the car is parked.
    # Going from 50 to 0 "across" the gap must not count as a hard brake.
    before = track([50] * 30)
    after = track([0] * 30, start=at(60))
    assert found(before + after) == []


# --- Distance ---------------------------------------------------------------------------

def test_distance_of_steady_drive():
    # 50 km/h for 119 s (120 points) is about 1653 m
    assert track_distance_m(track(STEADY_50)) == pytest.approx(50 / 3.6 * 119, rel=0.01)


def test_distance_ignores_gps_glitch():
    clean = track_distance_m(track(STEADY_50))
    with_glitch = track_distance_m(track(STEADY_50, glitch_at=60))
    assert with_glitch == pytest.approx(clean, rel=0.02)


def test_distance_counts_across_a_gap():
    before, after = track([50] * 30), track([50] * 30, start=at(60))
    assert track_distance_m(before + after) > track_distance_m(before) + track_distance_m(after)


def test_distance_of_empty_track_is_zero():
    assert track_distance_m([]) == 0
    assert track_distance_m(track([50])) == 0


# --- Reading points from the GPX file ------------------------------------------------------

def test_parse_points_reads_coordinates_and_sorts_by_time(tmp_path):
    gpx = tmp_path / "drive.gpx"
    gpx.write_text(
        '<gpx version="1.1"><trk><trkseg>'
        '<trkpt lat="43.5" lon="-80.5"><time>2026-12-01T12:00:05Z</time></trkpt>'
        '<trkpt lat="43.4" lon="-80.4"><time>2026-12-01T12:00:00Z</time></trkpt>'
        '<trkpt lat="43.6" lon="-80.6"></trkpt>'
        "</trkseg></trk></gpx>"
    )
    points = GpxParser().parse_points(gpx)
    assert [(p.latitude, p.longitude, p.time.second) for p in points] == [(43.4, -80.4, 0), (43.5, -80.5, 5)]
    assert GpxParser().parse_times(gpx) == (points[0].time, points[1].time)


@pytest.mark.parametrize("attributes", ['lon="-80.5"', 'lat="abc" lon="-80.5"', 'lat="95" lon="-80.5"', 'lat="43" lon="181"'])
def test_parse_points_rejects_bad_coordinates(tmp_path, attributes):
    gpx = tmp_path / "drive.gpx"
    gpx.write_text(f'<gpx><trk><trkseg><trkpt {attributes}><time>2026-12-01T12:00:00Z</time></trkpt></trkseg></trk></gpx>')
    with pytest.raises(ValueError):
        GpxParser().parse_points(gpx)
