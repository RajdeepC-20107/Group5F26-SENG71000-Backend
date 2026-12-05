from dataclasses import dataclass
from datetime import datetime

from driverkarma.models.penalty import PenaltyEvent


@dataclass
class SavedDrive:
    """A drive after it has been scored and saved, returned by POST /users/{user_id}/drives"""
    score_id: int
    track_id: int
    score: int
    start_time: datetime
    end_time: datetime
    track_object: str
    distance_m: float | None        # as measured by the app, if it sent one
    gpx_distance_m: float           # as measured from the GPX track; this is what the score uses
    penalties: list[PenaltyEvent]   # what the grader found in the GPX track
    size: int
    profile_score: int | None

    def to_response(self) -> dict:
        return {
            "score_id": self.score_id,
            "track_id": self.track_id,
            "score": self.score,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "track_object": self.track_object,
            "distance_m": self.distance_m,
            "gpx_distance_m": round(self.gpx_distance_m, 1),
            "penalties": [{"occurred_at": p.occurred_at, "penalty_type": p.penalty_type} for p in self.penalties],
            "size": self.size,
            "profile_score": self.profile_score,
        }
