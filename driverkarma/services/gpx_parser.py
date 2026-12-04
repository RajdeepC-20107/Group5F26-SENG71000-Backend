from datetime import datetime, timezone
from pathlib import Path
from xml.etree.ElementTree import ParseError

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException


class GpxParser:
    """Reads the start and end time of a drive from its GPX file"""

    @staticmethod
    def _localname(tag: str) -> str:
        """'{http://www.topografix.com/GPX/1/1}trkpt' -> 'trkpt' (works for GPX 1.0 and 1.1)"""
        return tag.rsplit("}", 1)[-1]

    @staticmethod
    def _parse_time(text: str) -> datetime:
        # GPX times are UTC, usually written with a trailing Z, which Python 3.10 can't parse
        value = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value

    def parse_times(self, path: Path) -> tuple[datetime, datetime] | None:
        """Return (start, end) of the track points in a GPX file, or None if no point has a time.
        Raises ValueError if the file isn't valid GPX."""
        times: list[datetime] = []
        saw_gpx_root = False
        try:
            for event, element in SafeET.iterparse(path, events=("start", "end")):
                name = self._localname(element.tag)
                if event == "start":
                    if not saw_gpx_root and name != "gpx":
                        raise ValueError("File is not GPX (root element must be <gpx>)")
                    saw_gpx_root = True
                    continue
                if name != "trkpt":
                    continue
                for child in element:
                    if self._localname(child.tag) == "time" and child.text and child.text.strip():
                        times.append(self._parse_time(child.text))
                element.clear()
        except (ParseError, DefusedXmlException) as e:
            raise ValueError(f"File is not valid GPX: {e}") from e

        if not times:
            return None
        return min(times), max(times)
