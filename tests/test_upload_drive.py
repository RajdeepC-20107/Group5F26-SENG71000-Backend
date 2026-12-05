import json
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

from driverkarma.config import STORAGE_BUCKET
from driverkarma.database import supabase
from driverkarma.services.scoring import MAX_SCORE, MIN_SCORING_DISTANCE_M, PENALTY_WEIGHTS, REFERENCE_DISTANCE_M
from track_builder import HARD_STOP, at, to_gpx, track

# Same test data assumptions as test_scores.py:
# a user with user_id of 1 exists, and no user exists with user_id -1

SAMPLE_GPX = Path(__file__).resolve().parent.parent / "samples" / "sample_drive.gpx"  # 08:00Z to 08:30Z


def gpx(points: list[str]) -> bytes:
    """A small GPX file with one track point per given time"""
    pts = "".join(f'<trkpt lat="43.45" lon="-80.49"><time>{t}</time></trkpt>' for t in points)
    return (
        '<?xml version="1.0"?><gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">'
        f"<trk><trkseg>{pts}</trkseg></trk></gpx>"
    ).encode()


def upload(client: TestClient, user_id=1, content: bytes | None = None, filename="drive.gpx", distance_m=None, data=None):
    files = {"file": (filename, content if content is not None else SAMPLE_GPX.read_bytes(), "application/gpx+xml")}
    data = dict(data or {})
    if distance_m is not None:
        data["distance_m"] = str(distance_m)
    return client.post(f"/users/{user_id}/drives", files=files, data=data)


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def stored_objects(prefix: str) -> list[dict]:
    return supabase.storage.from_(STORAGE_BUCKET).list(prefix)


def remove_drive(body: dict) -> None:
    """Remove a drive made by a test so the shared database and bucket stay as they were"""
    supabase.table("Penalties").delete().eq("driving_score_id", body["score_id"]).execute()
    supabase.table("DriverScores").delete().eq("score_id", body["score_id"]).execute()
    supabase.table("Tracks").delete().eq("track_id", body["track_id"]).execute()
    supabase.storage.from_(STORAGE_BUCKET).remove([body["track_object"]])


def profile_score(user_id: int = 1) -> int:
    return supabase.table("Users").select("profile_score").eq("user_id", user_id).execute().data[0]["profile_score"]


def restore_profile_score(user_id: int, value: int) -> None:
    supabase.table("Users").update({"profile_score": value}).eq("user_id", user_id).execute()


def test_upload_drive(client: TestClient):
    original_profile_score = profile_score()

    response = upload(client)
    body = response.json()

    try:
        assert response.status_code == 201
        # sample_drive.gpx is a calm drive: nothing to penalise
        assert body["score"] == MAX_SCORE
        assert body["penalties"] == []
        assert body["gpx_distance_m"] > 0
        assert body["profile_score"] is not None
        assert "scoring_notes" not in body
        # Drive times come from the GPX file, not from the client
        assert body["start_time"].startswith("2026-11-18T08:00:00")
        assert body["end_time"].startswith("2026-11-18T08:30:00")

        # The GPX is stored in the bucket, not on this machine's disk
        assert body["track_object"].startswith("tracks/1/")
        object_name = body["track_object"].rsplit("/", 1)[-1]
        assert object_name in [obj["name"] for obj in stored_objects("tracks/1")]

        # The new drive shows up in the existing scores endpoint, without scoring notes
        scores = client.get("/users/1/scores").json()
        uploaded = [s for s in scores if s["score_id"] == body["score_id"]]
        assert len(uploaded) == 1
        assert uploaded[0]["scoring_notes"] is None
        assert uploaded[0]["Tracks"]["track_object"] == body["track_object"]
        assert uploaded[0]["Penalties"] == []
    finally:
        if response.status_code == 201:
            remove_drive(body)
        restore_profile_score(1, original_profile_score)


def test_upload_drive_grades_from_the_gpx(client: TestClient):
    """A drive with one hard stop: the backend finds it in the GPX, scores it and saves it"""
    original_profile_score = profile_score()

    response = upload(client, content=to_gpx(track(HARD_STOP)))
    body = response.json()

    try:
        assert response.status_code == 201
        assert [p["penalty_type"] for p in body["penalties"]] == ["hard_brake"]
        assert parse_time(body["penalties"][0]["occurred_at"]) == at(60)

        # About 1 km, so it's scored as the 5 km minimum: the brake costs twice its 10 km weight
        assert body["gpx_distance_m"] < MIN_SCORING_DISTANCE_M
        expected = MAX_SCORE - PENALTY_WEIGHTS["hard_brake"] * REFERENCE_DISTANCE_M // MIN_SCORING_DISTANCE_M
        assert body["score"] == expected

        # The detected penalty is saved with its time
        scores = client.get("/users/1/scores").json()
        uploaded = [s for s in scores if s["score_id"] == body["score_id"]]
        assert uploaded[0]["score"] == expected
        assert [p["penalty_type"] for p in uploaded[0]["Penalties"]] == ["hard_brake"]
        assert parse_time(uploaded[0]["Penalties"][0]["occurred_at"]) == at(60)
    finally:
        if response.status_code == 201:
            remove_drive(body)
        restore_profile_score(1, original_profile_score)


def test_upload_drive_ignores_penalties_sent_by_the_app(client: TestClient):
    """Grading comes from the GPX alone; an old app still sending a penalties field changes nothing"""
    original_profile_score = profile_score()

    sent = [{"occurred_at": "2026-11-18T08:10:00Z", "penalty_type": "phone_use"}]
    response = upload(client, data={"penalties": json.dumps(sent)})
    body = response.json()

    try:
        assert response.status_code == 201
        assert body["score"] == MAX_SCORE
        assert body["penalties"] == []
    finally:
        if response.status_code == 201:
            remove_drive(body)
        restore_profile_score(1, original_profile_score)


def test_upload_drive_with_distance(client: TestClient):
    original_profile_score = profile_score()

    response = upload(client, distance_m=12450.5)
    body = response.json()

    try:
        assert response.status_code == 201
        assert body["distance_m"] == 12450.5

        # The distance is saved with the track and comes back in the scores endpoint
        scores = client.get("/users/1/scores").json()
        uploaded = [s for s in scores if s["score_id"] == body["score_id"]]
        assert uploaded[0]["Tracks"]["distance_m"] == 12450.5
    finally:
        if response.status_code == 201:
            remove_drive(body)
        restore_profile_score(1, original_profile_score)


def test_upload_drive_without_distance(client: TestClient):
    original_profile_score = profile_score()

    response = upload(client)
    body = response.json()

    try:
        assert response.status_code == 201
        assert body["distance_m"] is None

        scores = client.get("/users/1/scores").json()
        uploaded = [s for s in scores if s["score_id"] == body["score_id"]]
        assert uploaded[0]["Tracks"]["distance_m"] is None
    finally:
        if response.status_code == 201:
            remove_drive(body)
        restore_profile_score(1, original_profile_score)


def test_upload_drive_negative_distance(client: TestClient):
    response = upload(client, distance_m=-5)
    assert response.status_code == 422


def test_get_track_url(client: TestClient):
    original_profile_score = profile_score()

    response = upload(client)
    body = response.json()

    try:
        assert response.status_code == 201

        url_response = client.get(f"/users/1/drives/{body['track_id']}/url")
        assert url_response.status_code == 200

        payload = url_response.json()
        assert payload["expires_in"] == 3600
        assert payload["url"].startswith("http")
        assert body["track_object"] in payload["url"]
    finally:
        if response.status_code == 201:
            remove_drive(body)
        restore_profile_score(1, original_profile_score)


def test_get_track_url_other_user(client: TestClient):
    original_profile_score = profile_score()

    response = upload(client)
    body = response.json()

    try:
        assert response.status_code == 201
        assert client.get(f"/users/-1/drives/{body['track_id']}/url").status_code == 404
    finally:
        if response.status_code == 201:
            remove_drive(body)
        restore_profile_score(1, original_profile_score)


def test_get_track_url_unknown_track(client: TestClient):
    assert client.get("/users/1/drives/-1/url").status_code == 404


def test_upload_drive_nonexistent_user(client: TestClient):
    assert upload(client, user_id=-1).status_code == 404


def test_upload_drive_missing_file(client: TestClient):
    assert client.post("/users/1/drives", data={"distance_m": "100"}).status_code == 422


def test_upload_drive_not_gpx(client: TestClient):
    assert upload(client, content=b"this is not xml", filename="drive.gpx").status_code == 422
    assert upload(client, content=b"<kml><Placemark/></kml>").status_code == 422


def test_upload_drive_empty_file(client: TestClient):
    assert upload(client, content=b"").status_code == 422


def test_upload_drive_no_times(client: TestClient):
    content = b'<gpx version="1.1"><trk><trkseg><trkpt lat="1" lon="1"/></trkseg></trk></gpx>'
    assert upload(client, content=content).status_code == 422


def test_upload_drive_single_moment(client: TestClient):
    assert upload(client, content=gpx(["2026-11-18T08:00:00Z"])).status_code == 422


def test_upload_drive_bad_coordinates(client: TestClient):
    content = b'<gpx version="1.1"><trk><trkseg><trkpt lat="95" lon="1"><time>2026-11-18T08:00:00Z</time></trkpt></trkseg></trk></gpx>'
    assert upload(client, content=content).status_code == 422
