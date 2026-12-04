from fastapi import APIRouter, File, Form, UploadFile

from driverkarma.config import TRACK_URL_EXPIRES_IN
from driverkarma.services.drive_service import DriveService

router = APIRouter(tags=["Drives"])
drive_service = DriveService()


@router.post("/users/{user_id}/drives", status_code=201)
async def upload_drive(
    user_id: int,
    file: UploadFile = File(..., description="The drive's GPX file"),
    penalties: str | None = Form(None, description="JSON list of penalty events the app detected"),
    distance_m: float | None = Form(None, ge=0, description="How far the drive went in metres, measured by the app"),
):
    """Upload a finished drive; the backend scores it and saves the track, score and penalties"""
    saved = await drive_service.upload_drive(user_id, file, penalties, distance_m)
    return saved.to_response()


@router.get("/users/{user_id}/drives/{track_id}/url")
def get_track_url(
    user_id: int,
    track_id: int,
    expires_in: int = TRACK_URL_EXPIRES_IN,
):
    """A short-lived link the app can use to download a drive's GPX from the private bucket"""
    return drive_service.get_track_url(user_id, track_id, expires_in)
