from dataclasses import dataclass
from datetime import datetime


@dataclass
class SavedDrive:
    """A drive after it has been scored and saved, returned by POST /users/{user_id}/drives"""
    score_id: int
    track_id: int
    score: int
    start_time: datetime
    end_time: datetime
    track_object: str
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
            "size": self.size,
            "profile_score": self.profile_score,
        }
