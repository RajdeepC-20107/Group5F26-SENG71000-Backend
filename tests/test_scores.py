from fastapi.testclient import TestClient

# For now the assumption is that a user with user_id of 1 is present with at least one score
# A user with user_id of 2 is present with no scores
# No user exists with user_id -1
# TODO: make staging with predefined entries


def test_get_scores(client: TestClient):
    response = client.get("/users/1/scores")
    assert response.status_code == 200

    scores = response.json()
    assert len(scores) > 0
    assert scores[0]["Tracks"] is not None
    assert isinstance(scores[0]['Tracks']['track_object'], str)


def test_get_scores_nonexistent_user(client: TestClient):
    response = client.get("/users/-1/scores")
    assert response.status_code == 404


import uuid

from driverkarma.database import supabase


def test_get_scores_nothing_graded(client: TestClient):
    # A brand-new user can't have any drives, whatever else is in the shared database
    tag = uuid.uuid4().hex[:12]
    user = supabase.table("Users").insert({
        "username": f"test-{tag}",
        "driver_license_number": f"TEST-{tag}",
        "password_hash": "not-a-real-hash",
        "full_name": "Temporary Test User",
        "profile_score": 100,
    }).execute().data[0]

    try:
        response = client.get(f"/users/{user['user_id']}/scores")
        assert response.status_code == 200
        assert response.json() == []
    finally:
        supabase.table("Users").delete().eq("user_id", user["user_id"]).execute()
