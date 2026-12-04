from driverkarma.database import supabase
from driverkarma.models.user import User


class UserDAO:
    """Reads and updates the Users table"""

    def __init__(self, client=supabase):
        self.client = client

    def exists(self, user_id: int) -> bool:
        rows = (
            self.client.table("Users")
            .select("user_id")
            .eq("user_id", user_id)
            .limit(1)
            .execute()
            .data
        )
        return bool(rows)

    def find_by_identifier(self, identifier: str) -> list[User]:
        """Users whose username or driver's licence number matches (normally zero or one)"""
        rows = (
            self.client.table("Users")
            .select("*")
            .or_(f"username.eq.{identifier},driver_license_number.eq.{identifier}")
            .limit(1)
            .execute()
            .data
        )
        return [User.from_row(row) for row in rows or []]

    def update_profile_score(self, user_id: int, profile_score: int) -> None:
        self.client.table("Users").update({"profile_score": profile_score}).eq("user_id", user_id).execute()
