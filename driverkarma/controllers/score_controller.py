from fastapi import APIRouter

from driverkarma.services.score_history_service import ScoreHistoryService

router = APIRouter(tags=["Scores"])
score_history_service = ScoreHistoryService()


@router.get("/users/{user_id}/scores")
def get_scores(user_id: int):
    """A user's scores, each with its track and penalties"""
    return score_history_service.get_scores(user_id)
