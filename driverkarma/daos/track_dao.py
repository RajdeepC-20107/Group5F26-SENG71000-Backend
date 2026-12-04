from datetime import datetime

from driverkarma.database import supabase


class TrackDAO:
    """Reads and writes the Tracks table (when a drive happened and where its GPX is stored)"""

    def __init__(self, client=supabase):
        self.client = client

    def insert(self, start_time: datetime, end_time: datetime, track_object: str) -> int:
        """Saves a track and returns its track_id"""
        track = self.client.table("Tracks").insert({
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "track_object": track_object,
        }).execute().data[0]
        return track["track_id"]

    def delete(self, track_id: int) -> None:
        self.client.table("Tracks").delete().eq("track_id", track_id).execute()
