"""Settings read from the environment (.env locally, project settings on Vercel or the VPS)"""
import os

from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_SECRET_KEY = os.environ["SUPABASE_SECRET_KEY"]

# Supabase Storage bucket that holds the uploaded GPX files.
# Create it in the dashboard as a private bucket; the backend uses the secret key.
STORAGE_BUCKET = os.environ.get("SUPABASE_BUCKET", "gpx-files")

# Vercel caps request bodies at 4.5 MB, so the default leaves room for the multipart
# overhead and the other form fields. Raise MAX_GPX_BYTES on a server without that cap.
MAX_GPX_BYTES = int(os.environ.get("MAX_GPX_BYTES", 4 * 1024 * 1024))
CHUNK_BYTES = 1024 * 1024

TRACK_URL_EXPIRES_IN = 3600  # signed download links are valid for one hour
TRACK_URL_MIN_SECONDS = 60
TRACK_URL_MAX_SECONDS = 86400
