from driverkarma.config import STORAGE_BUCKET
from driverkarma.database import supabase


class TrackStorage:
    """Stores GPX files in the private Supabase Storage bucket"""

    def __init__(self, client=supabase, bucket: str = STORAGE_BUCKET):
        self.client = client
        self.bucket = bucket

    def upload(self, key: str, data: bytes) -> None:
        """Save a GPX file under the given key, e.g. tracks/1/<uuid>.gpx"""
        self.client.storage.from_(self.bucket).upload(
            key, data, {"content-type": "application/gpx+xml", "upsert": "false"}
        )

    def delete(self, key: str) -> None:
        self.client.storage.from_(self.bucket).remove([key])

    def signed_url(self, key: str, expires_in: int) -> str | None:
        """A temporary download link for a file in the private bucket"""
        return self.client.storage.from_(self.bucket).create_signed_url(key, expires_in)["signedURL"]
