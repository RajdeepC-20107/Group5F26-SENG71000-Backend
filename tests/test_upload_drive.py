import json
from pathlib import Path

from fastapi.testclient import TestClient

from db import supabase
from scoring import MAX_SCORE, PENALTY_WEIGHTS

# Same test data assumptions as test_scores.py:
# a user with user_id of 1 exists, and no user exists with user_id -1

SAMPLE_GPX = Path(__file__).resolve().parent.parent / "samples" / "sample_drive.gpx"  # 08:00Z to 08:30Z

PENALTIES = [
    {"occurred_at": "2026-11-18T08:10:00Z", "penalty_type": "hard_brake"},
    {"occurred_at": "2026-11-18T08:20:00Z", "penalty_type": "speeding"},
]


def gpx(points: list[str]) -> bytes:
    """A small GPX file with one track point per given time"""
    pts = "".join(f'<trkpt lat="43.45" lon="-80.49"><time>{t}</time></trkpt>' for t in points)
    return (
        '<?xml version="1.0"?><gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">'
        f"<trk><trkseg>{pts}</trkseg></trk></gpx>"
    ).encode()


def upload(client: TestClient, user_id=1, content: bytes | None = None, penalties=None, filename="drive.gpx"):
    files = {"file": (filename, content if content is not None else SAMPLE_GPX.read_bytes(), "application/gpx+xml")}
    data = {} if penalties is None else {"penalties": penalties if isinstance(penalties, str) else json.dumps(penalties)}
    return client.post(f"/users/{user_id}/drives", files=files, data=data)


def test_upload_drive(client: TestClient):
    original_profile_score = (
        supabase.table("Users").select("profile_score").eq("user_id", 1).execute().data[0]["profile_score"]
    )

    response = upload(client, penalties=PENALTIES)
    body = response.json()

    try:
        assert response.status_code == 201
        assert body["score"] == MAX_SCORE - PENALTY_WEIGHTS["hard_brake"] - PENALTY_WEIGHTS["speeding"]
        assert body["profile_score"] is not None
        assert "scoring_notes" not in body
        # Drive times come from the GPX file, not from the client
        assert body["start_time"].startswith("2026-11-18T08:00:00")
        assert body["end_time"].startswith("2026-11-18T08:30:00")
        assert Path(body["track_object"]).is_file()

        # The new drive shows up in the existing scores endpoint, without scoring notes
        scores = client.get("/users/1/scores").json()
        uploaded = [s for s in scores if s["score_id"] == body["score_id"]]
        assert len(uploaded) == 1
        assert uploaded[0]["scoring_notes"] is None
        assert uploaded[0]["Tracks"]["track_object"] == body["track_object"]
        assert len(uploaded[0]["Penalties"]) == 2
    finally:
        # Remove the test drive so the shared database stays as it was
        if response.status_code == 201:
            supabase.table("Penalties").delete().eq("driving_score_id", body["score_id"]).execute()
            supabase.table("DriverScores").delete().eq("score_id", body["score_id"]).execute()
            supabase.table("Tracks").delete().eq("track_id", body["track_id"]).execute()
            Path(body["track_object"]).unlink(missing_ok=True)
        supabase.table("Users").update({"profile_score": original_profile_score}).eq("user_id", 1).execute()


def test_upload_drive_nonexistent_user(client: TestClient):
    assert upload(client, user_id=-1).status_code == 404


def test_upload_drive_missing_file(client: TestClient):
    assert client.post("/users/1/drives", data={"penalties": "[]"}).status_code == 422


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


def test_upload_drive_penalty_outside_drive(client: TestClient):
    penalties = [{"occurred_at": "2026-11-18T09:00:00Z", "penalty_type": "hard_brake"}]
    assert upload(client, penalties=penalties).status_code == 422


def test_upload_drive_unknown_penalty_type(client: TestClient):
    penalties = [{"occurred_at": "2026-11-18T08:10:00Z", "penalty_type": "texting_while_parked"}]
    assert upload(client, penalties=penalties).status_code == 422


def test_upload_drive_penalty_time_without_timezone(client: TestClient):
    penalties = [{"occurred_at": "2026-11-18T08:10:00", "penalty_type": "hard_brake"}]
    assert upload(client, penalties=penalties).status_code == 422


def test_upload_drive_penalties_not_json(client: TestClient):
    assert upload(client, penalties="hard_brake").status_code == 422
