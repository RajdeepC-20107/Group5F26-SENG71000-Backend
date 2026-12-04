import os

from dotenv import load_dotenv
from supabase import create_client

load_dotenv()
supabase = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"])

# Supabase Storage bucket that holds the uploaded GPX files.
# Create it in the dashboard as a private bucket; the backend uses the secret key.
STORAGE_BUCKET = os.environ.get("SUPABASE_BUCKET", "gpx-files")


def upload_track(key: str, data: bytes) -> None:
    """Save a GPX file in the storage bucket under the given key, e.g. tracks/1/<uuid>.gpx"""
    supabase.storage.from_(STORAGE_BUCKET).upload(
        key, data, {"content-type": "application/gpx+xml", "upsert": "false"}
    )


def delete_track(key: str) -> None:
    """Remove a GPX file from the storage bucket"""
    supabase.storage.from_(STORAGE_BUCKET).remove([key])


def signed_track_url(key: str, expires_in: int) -> str | None:
    """A temporary download link for a file in the private bucket"""
    return supabase.storage.from_(STORAGE_BUCKET).create_signed_url(key, expires_in)["signedURL"]
