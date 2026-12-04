from driverkarma.database import supabase
from driverkarma.models.penalty import PenaltyUpload


class PenaltyDAO:
    """Writes the Penalties table"""

    def __init__(self, client=supabase):
        self.client = client

    def insert_many(self, score_id: int, penalties: list[PenaltyUpload]) -> None:
        if not penalties:
            return
        self.client.table("Penalties").insert([
            {"driving_score_id": score_id,
             "occurred_at": p.occurred_at.isoformat(),
             "penalty_type": p.penalty_type}
            for p in penalties
        ]).execute()

    def delete_for_score(self, score_id: int) -> None:
        self.client.table("Penalties").delete().eq("driving_score_id", score_id).execute()
