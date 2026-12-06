import tempfile
import uuid
from pathlib import Path

from driverkarma.config import (
    CHUNK_BYTES,
    MAX_GPX_BYTES,
    TRACK_URL_EXPIRES_IN,
    TRACK_URL_MAX_SECONDS,
    TRACK_URL_MIN_SECONDS,
)
from driverkarma.daos.driver_score_dao import DriverScoreDAO
from driverkarma.daos.penalty_dao import PenaltyDAO
from driverkarma.daos.track_dao import TrackDAO
from driverkarma.daos.track_storage import TrackStorage
from driverkarma.daos.user_dao import UserDAO
from driverkarma.models.drive import SavedDrive
from driverkarma.services.errors import ServiceError
from driverkarma.services.event_detector import detect_events, track_distance_m
from driverkarma.services.gpx_parser import GpxParser
from driverkarma.services.scoring import calculate_score


class DriveService:
    """Get and save driving score: receives a finished drive from the app as a GPX file,
    grades it from the GPS track alone and saves the track, score and penalties"""

    def __init__(
        self,
        users: UserDAO | None = None,
        tracks: TrackDAO | None = None,
        scores: DriverScoreDAO | None = None,
        penalties: PenaltyDAO | None = None,
        storage: TrackStorage | None = None,
        parser: GpxParser | None = None,
    ):
        self.users = users or UserDAO()
        self.tracks = tracks or TrackDAO()
        self.scores = scores or DriverScoreDAO()
        self.penalties = penalties or PenaltyDAO()
        self.storage = storage or TrackStorage()
        self.parser = parser or GpxParser()

    async def upload_drive(self, user_id: int, file, distance_m: float | None = None) -> SavedDrive:
        if not self.users.exists(user_id):
            raise ServiceError(404, "User not found")

        # Never use the client's filename: it could contain ../ or clash with another drive.
        # Vercel only allows writes to the temp dir, so the file is staged there while it's
        # parsed and then stored permanently in Supabase Storage.
        object_key = f"tracks/{user_id}/{uuid.uuid4().hex}.gpx"
        track_id = score_id = None
        uploaded = False
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                destination = Path(temp_dir) / "drive.gpx"
                size = await self._save_upload(file, destination)
                if size == 0:
                    raise ServiceError(422, "GPX file is empty")

                try:
                    points = self.parser.parse_points(destination)
                except ValueError as e:
                    raise ServiceError(422, str(e))
                if not points:
                    raise ServiceError(422, "GPX file has no track points with a <time>")
                start_time, end_time = points[0].time, points[-1].time
                if end_time <= start_time:
                    raise ServiceError(422, "GPX track must cover more than one moment in time")

                # Grade the drive from its GPS track alone: find the penalty events, then
                # score them against how far the track says the drive went
                penalty_events = detect_events(points)
                gpx_distance_m = track_distance_m(points)
                score, _notes = calculate_score((p.penalty_type for p in penalty_events), gpx_distance_m)

                try:
                    self.storage.upload(object_key, destination.read_bytes())
                    uploaded = True
                except Exception:
                    raise ServiceError(500, "Could not save the drive")

                try:
                    track_id = self.tracks.insert(start_time, end_time, object_key, distance_m)
                    score_id = self.scores.insert(user_id, track_id, score)
                    self.penalties.insert_many(score_id, penalty_events)
                except Exception:
                    self._delete_drive(track_id, score_id)
                    self._remove_track_object(object_key)
                    uploaded = False
                    raise ServiceError(500, "Could not save the drive")
        except BaseException:
            # Any failure above means the drive wasn't saved, so don't keep its file either
            if uploaded:
                self._remove_track_object(object_key)
            raise
        finally:
            await file.close()

        # The drive is already saved, so a failure here must not make the app retry and upload it twice
        try:
            profile_score = self._update_profile_score(user_id)
        except Exception:
            profile_score = None

        return SavedDrive(
            score_id=score_id,
            track_id=track_id,
            score=score,
            start_time=start_time,
            end_time=end_time,
            track_object=object_key,
            distance_m=distance_m,
            gpx_distance_m=gpx_distance_m,
            penalties=penalty_events,
            size=size,
            profile_score=profile_score,
        )

    def get_track_url(self, user_id: int, track_id: int, expires_in: int = TRACK_URL_EXPIRES_IN) -> dict:
        """A short-lived link the app can use to download a drive's GPX from the private bucket"""
        expires_in = max(TRACK_URL_MIN_SECONDS, min(expires_in, TRACK_URL_MAX_SECONDS))

        found, track_object = self.scores.find_track_object(user_id, track_id)
        if not found:
            raise ServiceError(404, "Drive not found")
        if not track_object:
            raise ServiceError(404, "Drive has no stored GPX file")

        try:
            url = self.storage.signed_url(track_object, expires_in)
        except Exception:
            raise ServiceError(500, "Could not create a download link")
        if not url:
            raise ServiceError(500, "Could not create a download link")

        return {"url": url, "expires_in": expires_in}

    @staticmethod
    async def _save_upload(file, destination: Path) -> int:
        """Stream the upload to disk in chunks; stops with a 413 if it's too big"""
        size = 0
        with destination.open("wb") as buffer:
            while chunk := await file.read(CHUNK_BYTES):
                size += len(chunk)
                if size > MAX_GPX_BYTES:
                    raise ServiceError(413, f"GPX file is larger than {MAX_GPX_BYTES // (1024 * 1024)} MB")
                buffer.write(chunk)
        return size

    def _delete_drive(self, track_id, score_id) -> None:
        """Best-effort removal of a partly saved drive so a failed upload leaves nothing behind.
        Each delete is tried separately so one failing doesn't stop the others."""
        steps = []
        if score_id is not None:
            steps.append(lambda: self.penalties.delete_for_score(score_id))
            steps.append(lambda: self.scores.delete(score_id))
        if track_id is not None:
            steps.append(lambda: self.tracks.delete(track_id))
        for step in steps:
            try:
                step()
            except Exception:
                pass

    def _remove_track_object(self, key: str) -> None:
        """Best-effort removal of an uploaded GPX file, so a failed save leaves no orphan behind.
        Deleting a file that was never uploaded is harmless."""
        try:
            self.storage.delete(key)
        except Exception:
            pass

    def _update_profile_score(self, user_id: int) -> int | None:
        """Sets the user's profile_score to the average of all their drive scores"""
        scores = self.scores.scores_for_user(user_id)
        if not scores:
            return None
        profile_score = round(sum(scores) / len(scores))
        self.users.update_profile_score(user_id, profile_score)
        return profile_score
