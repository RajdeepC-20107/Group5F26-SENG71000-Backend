from fastapi.exceptions import RequestValidationError
from pydantic import AwareDatetime, BaseModel, TypeAdapter, ValidationError

from driverkarma.services.scoring import PenaltyType


class PenaltyUpload(BaseModel):
    """One penalty event the app detected during a drive"""
    occurred_at: AwareDatetime
    penalty_type: PenaltyType


# Validates the penalties form field, a JSON list of PenaltyUpload
penalty_list = TypeAdapter(list[PenaltyUpload])


def parse_penalties(raw: str | None) -> list[PenaltyUpload]:
    """The penalties form field is a JSON list, e.g. [{"occurred_at": "...Z", "penalty_type": "hard_brake"}]"""
    if raw is None or not raw.strip():
        return []
    try:
        return penalty_list.validate_json(raw)
    except ValidationError as e:
        # Same 422 shape FastAPI gives for any other invalid field, pointed at the penalties field
        raise RequestValidationError(
            [{**err, "loc": ("body", "penalties", *err["loc"])} for err in e.errors(include_url=False)]
        )
