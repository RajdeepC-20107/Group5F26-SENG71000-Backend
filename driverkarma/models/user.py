from dataclasses import dataclass


@dataclass
class User:
    """A row of the Users table"""
    user_id: int
    full_name: str
    profile_score: int | None
    password_hash: str

    @classmethod
    def from_row(cls, row: dict) -> "User":
        return cls(
            user_id=row["user_id"],
            full_name=row["full_name"],
            profile_score=row["profile_score"],
            password_hash=row["password_hash"],
        )
