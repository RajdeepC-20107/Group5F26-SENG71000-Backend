from pydantic import AwareDatetime, BaseModel

from driverkarma.services.scoring import PenaltyType


class PenaltyEvent(BaseModel):
    """One penalty event the backend found in a drive's GPS track"""
    occurred_at: AwareDatetime
    penalty_type: PenaltyType
