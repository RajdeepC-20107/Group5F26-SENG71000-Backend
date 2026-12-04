from driverkarma.database import supabase


class DriverScoreDAO:
    """Reads and writes the DriverScores table"""

    def __init__(self, client=supabase):
        self.client = client

    def list_for_user(self, user_id: int) -> list[dict]:
        """Every score of a user, each with its track and penalties nested inside"""
        result = (
            self.client.table("DriverScores")
            .select("score_id, score, scoring_notes, "
                    "Tracks(start_time, end_time, track_object, distance_m), "
                    "Penalties(occurred_at, penalty_type)")
            .eq("user_id", user_id)
            .execute()
        )
        return result.data or []

    def scores_for_user(self, user_id: int) -> list[int]:
        rows = self.client.table("DriverScores").select("score").eq("user_id", user_id).execute().data
        return [row["score"] for row in rows or []]

    def insert(self, user_id: int, track_id: int, score: int) -> int:
        """Saves a score and returns its score_id.
        scoring_notes stay empty: they're only written if the driver appeals this score
        and the appeal is denied (a GPS glitch found on appeal means no notes at all)"""
        row = self.client.table("DriverScores").insert({
            "user_id": user_id,
            "track_id": track_id,
            "score": score,
            "scoring_notes": None,
        }).execute().data[0]
        return row["score_id"]

    def find_track_object(self, user_id: int, track_id: int) -> tuple[bool, str | None]:
        """(whether the user has a drive with this track, the GPX's storage key if it has one)"""
        rows = (
            self.client.table("DriverScores")
            .select("track_id, Tracks(track_object)")
            .eq("user_id", user_id)
            .eq("track_id", track_id)
            .limit(1)
            .execute()
            .data
        )
        if not rows:
            return False, None
        return True, (rows[0].get("Tracks") or {}).get("track_object")

    def delete(self, score_id: int) -> None:
        self.client.table("DriverScores").delete().eq("score_id", score_id).execute()
