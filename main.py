import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

import bcrypt
from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from pydantic import AwareDatetime, BaseModel, TypeAdapter, ValidationError
from xml.etree.ElementTree import ParseError
from db import delete_track, signed_track_url, supabase, upload_track
from scoring import PenaltyType, calculate_score

app = FastAPI()
def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()

def check_password(pw: str, hashed: str) -> bool:
    return bcrypt.checkpw(pw.encode(), hashed.encode())

"""Responsible for getting scores, tracks, and penalties for a user AB #52"""

@app.get("/users/{user_id}/scores")
def get_scores(user_id: int):
    user = (
        supabase.table("Users")
        .select("user_id")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )

    if not user.data:
        raise HTTPException(status_code=404, detail="User not found")

    result = (
        supabase.table("DriverScores")
        .select("score_id, score, scoring_notes, "
                "Tracks(start_time, end_time, track_object), "
                "Penalties(occurred_at, penalty_type)")
        .eq("user_id", user_id)
        .execute()
    )

    return result.data or []

"""Handles user login via username or driver license number AB #53"""

class LoginRequest(BaseModel):
    identifier: str
    password: str

@app.post("/login")
def login(req: LoginRequest):
    rows = (
        supabase.table("Users")
        .select("*")
        .or_(f"username.eq.{req.identifier},driver_license_number.eq.{req.identifier}")
        .limit(1)
        .execute()
        .data
    )

    if rows and len(rows) == 1:
        user = rows[0]

        if not check_password(req.password, rows[0]["password_hash"]):
            raise HTTPException(status_code=401, detail="Incorrect username or password")

        return {
            "user_id": user["user_id"],
            "full_name": user["full_name"],
            "profile_score": user["profile_score"],
        }
    elif len(rows) == 0:
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    else:
        raise HTTPException(status_code=500)

"""Receives a finished drive from the app as a GPX file, scores it and saves it"""

# Uploaded GPX files are saved in Supabase Storage as tracks/<user_id>/<random name>.gpx.
# Vercel caps request bodies at 4.5 MB, so the default leaves room for the multipart
# overhead and the penalties field. Raise MAX_GPX_BYTES on a server without that cap.
MAX_GPX_BYTES = int(os.environ.get("MAX_GPX_BYTES", 4 * 1024 * 1024))
CHUNK_BYTES = 1024 * 1024
TRACK_URL_EXPIRES_IN = 3600  # signed download links are valid for one hour


class PenaltyUpload(BaseModel):
    occurred_at: AwareDatetime
    penalty_type: PenaltyType


penalty_list = TypeAdapter(list[PenaltyUpload])


def _localname(tag: str) -> str:
    """'{http://www.topografix.com/GPX/1/1}trkpt' -> 'trkpt' (works for GPX 1.0 and 1.1)"""
    return tag.rsplit("}", 1)[-1]


def _parse_gpx_time(text: str) -> datetime:
    # GPX times are UTC, usually written with a trailing Z, which Python 3.10 can't parse
    value = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value


def parse_gpx_times(path: Path) -> tuple[datetime, datetime] | None:
    """Return (start, end) of the track points in a GPX file, or None if no point has a time.
    Raises ValueError if the file isn't valid GPX."""
    times: list[datetime] = []
    saw_gpx_root = False
    try:
        for event, element in SafeET.iterparse(path, events=("start", "end")):
            name = _localname(element.tag)
            if event == "start":
                if not saw_gpx_root and name != "gpx":
                    raise ValueError("File is not GPX (root element must be <gpx>)")
                saw_gpx_root = True
                continue
            if name != "trkpt":
                continue
            for child in element:
                if _localname(child.tag) == "time" and child.text and child.text.strip():
                    times.append(_parse_gpx_time(child.text))
            element.clear()
    except (ParseError, DefusedXmlException) as e:
        raise ValueError(f"File is not valid GPX: {e}") from e

    if not times:
        return None
    return min(times), max(times)


async def save_upload(file: UploadFile, destination: Path) -> int:
    """Stream the upload to disk in chunks; stops and raises 413 if it's too big."""
    size = 0
    with destination.open("wb") as buffer:
        while chunk := await file.read(CHUNK_BYTES):
            size += len(chunk)
            if size > MAX_GPX_BYTES:
                raise HTTPException(status_code=413, detail=f"GPX file is larger than {MAX_GPX_BYTES // (1024 * 1024)} MB")
            buffer.write(chunk)
    return size


def parse_penalties(raw: str | None) -> list[PenaltyUpload]:
    """The penalties form field is a JSON list, e.g. [{"occurred_at": "...Z", "penalty_type": "hard_brake"}]"""
    if raw is None or not raw.strip():
        return []
    try:
        return penalty_list.validate_json(raw)
    except ValidationError as e:
        # Same 422 shape FastAPI gives for any other invalid field, pointed at the penalties field
        raise RequestValidationError(
            [{**err, "loc": ("body", "penalties", *err["loc"])} for err in e.errors(include_url=False)]
        )


def delete_drive(track_id, score_id):
    """Best-effort removal of a partly saved drive so a failed upload leaves nothing behind.
    Each delete is tried separately so one failing doesn't stop the others."""
    steps = []
    if score_id is not None:
        steps.append(("Penalties", "driving_score_id", score_id))
        steps.append(("DriverScores", "score_id", score_id))
    if track_id is not None:
        steps.append(("Tracks", "track_id", track_id))
    for table, column, value in steps:
        try:
            supabase.table(table).delete().eq(column, value).execute()
        except Exception:
            pass


def remove_track_object(key: str):
    """Best-effort removal of an uploaded GPX file, so a failed save leaves no orphan behind.
    Deleting a file that was never uploaded is harmless."""
    try:
        delete_track(key)
    except Exception:
        pass


def update_profile_score(user_id: int):
    """Sets the user's profile_score to the average of all their drive scores"""
    scores = supabase.table("DriverScores").select("score").eq("user_id", user_id).execute().data
    if not scores:
        return None
    profile_score = round(sum(row["score"] for row in scores) / len(scores))
    supabase.table("Users").update({"profile_score": profile_score}).eq("user_id", user_id).execute()
    return profile_score


@app.post("/users/{user_id}/drives", status_code=201)
async def upload_drive(
    user_id: int,
    file: UploadFile = File(..., description="The drive's GPX file"),
    penalties: str | None = Form(None, description="JSON list of penalty events the app detected"),
):
    user = (
        supabase.table("Users")
        .select("user_id")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )

    if not user.data:
        raise HTTPException(status_code=404, detail="User not found")

    penalty_events = parse_penalties(penalties)

    # Never use the client's filename: it could contain ../ or clash with another drive.
    # Vercel only allows writes to the temp dir, so the file is staged there while it's
    # parsed and then stored permanently in Supabase Storage.
    object_key = f"tracks/{user_id}/{uuid.uuid4().hex}.gpx"
    track_id = score_id = None
    uploaded = False
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "drive.gpx"
            size = await save_upload(file, destination)
            if size == 0:
                raise HTTPException(status_code=422, detail="GPX file is empty")

            try:
                time_range = parse_gpx_times(destination)
            except ValueError as e:
                raise HTTPException(status_code=422, detail=str(e))
            if time_range is None:
                raise HTTPException(status_code=422, detail="GPX file has no track points with a <time>")
            start_time, end_time = time_range
            if end_time <= start_time:
                raise HTTPException(status_code=422, detail="GPX track must cover more than one moment in time")

            for p in penalty_events:
                if not start_time <= p.occurred_at <= end_time:
                    raise HTTPException(
                        status_code=422,
                        detail="Every penalty's occurred_at must be between the GPX track's first and last time",
                    )

            score, _notes = calculate_score(p.penalty_type for p in penalty_events)

            try:
                upload_track(object_key, destination.read_bytes())
                uploaded = True
            except Exception:
                raise HTTPException(status_code=500, detail="Could not save the drive")

            try:
                track = supabase.table("Tracks").insert({
                    "start_time": start_time.isoformat(),
                    "end_time": end_time.isoformat(),
                    "track_object": object_key,
                }).execute().data[0]
                track_id = track["track_id"]

                # scoring_notes stay empty: they're only written if the driver appeals this score
                # and the appeal is denied (a GPS glitch found on appeal means no notes at all)
                score_row = supabase.table("DriverScores").insert({
                    "user_id": user_id,
                    "track_id": track_id,
                    "score": score,
                    "scoring_notes": None,
                }).execute().data[0]
                score_id = score_row["score_id"]

                if penalty_events:
                    supabase.table("Penalties").insert([
                        {"driving_score_id": score_id,
                         "occurred_at": p.occurred_at.isoformat(),
                         "penalty_type": p.penalty_type}
                        for p in penalty_events
                    ]).execute()
            except Exception:
                delete_drive(track_id, score_id)
                remove_track_object(object_key)
                uploaded = False
                raise HTTPException(status_code=500, detail="Could not save the drive")
    except BaseException:
        # Any failure above means the drive wasn't saved, so don't keep its file either
        if uploaded:
            remove_track_object(object_key)
        raise
    finally:
        await file.close()

    # The drive is already saved, so a failure here must not make the app retry and upload it twice
    try:
        profile_score = update_profile_score(user_id)
    except Exception:
        profile_score = None

    return {
        "score_id": score_id,
        "track_id": track_id,
        "score": score,
        "start_time": start_time,
        "end_time": end_time,
        "track_object": object_key,
        "size": size,
        "profile_score": profile_score,
    }


@app.get("/users/{user_id}/drives/{track_id}/url")
def get_track_url(
    user_id: int,
    track_id: int,
    expires_in: int = TRACK_URL_EXPIRES_IN,
):
    """A short-lived link the app can use to download a drive's GPX from the private bucket"""
    expires_in = max(60, min(expires_in, 86400))

    rows = (
        supabase.table("DriverScores")
        .select("track_id, Tracks(track_object)")
        .eq("user_id", user_id)
        .eq("track_id", track_id)
        .limit(1)
        .execute()
        .data
    )

    if not rows:
        raise HTTPException(status_code=404, detail="Drive not found")

    track_object = (rows[0].get("Tracks") or {}).get("track_object")
    if not track_object:
        raise HTTPException(status_code=404, detail="Drive has no stored GPX file")

    try:
        url = signed_track_url(track_object, expires_in)
    except Exception:
        raise HTTPException(status_code=500, detail="Could not create a download link")
    if not url:
        raise HTTPException(status_code=500, detail="Could not create a download link")

    return {"url": url, "expires_in": expires_in}
