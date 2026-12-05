"""Builds made-up drives for the tests: give it the speed for each second, get back track points
(or a GPX file) for a car driving north at those speeds."""
from datetime import datetime, timedelta, timezone

from driverkarma.services.gpx_parser import TrackPoint

START = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
START_LAT, START_LON = 43.45, -80.49
METRES_PER_DEGREE_LAT = 111_320


def track(speeds_kmh: list[float], glitch_at: int | None = None, start: datetime = START) -> list[TrackPoint]:
    """One point per second. glitch_at makes that one reading jump about 220 m off course."""
    points, lat = [], START_LAT
    for second, speed in enumerate(speeds_kmh):
        lat += (speed / 3.6) / METRES_PER_DEGREE_LAT
        reported_lat = lat + (0.002 if second == glitch_at else 0)
        points.append(TrackPoint(reported_lat, START_LON, start + timedelta(seconds=second)))
    return points


def to_gpx(points: list[TrackPoint]) -> bytes:
    pts = "".join(
        f'<trkpt lat="{p.latitude:.7f}" lon="{p.longitude:.7f}">'
        f'<time>{p.time.strftime("%Y-%m-%dT%H:%M:%SZ")}</time></trkpt>'
        for p in points
    )
    return (
        '<?xml version="1.0"?><gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">'
        f"<trk><trkseg>{pts}</trkseg></trk></gpx>"
    ).encode()


def at(second: int, start: datetime = START) -> datetime:
    """The time of the point at this second of a track()"""
    return start + timedelta(seconds=second)


# Ready-made drives, one point per second
STEADY_50 = [50] * 120
HARD_STOP = [50] * 60 + [35, 20, 5] + [0] * 30         # 50 km/h to 0 in 3 s, starting at second 60
GENTLE_STOP = [50] * 60 + [50 - i * 3.4 for i in range(15)] + [0] * 30
HARD_START = [0] * 30 + [15, 30, 45, 60] + [60] * 60  # 0 to 60 km/h in 4 s, starting at second 30
