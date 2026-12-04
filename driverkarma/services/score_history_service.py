from driverkarma.daos.driver_score_dao import DriverScoreDAO
from driverkarma.daos.user_dao import UserDAO
from driverkarma.services.errors import ServiceError


class ScoreHistoryService:
    """Responsible for getting scores, tracks, and penalties for a user AB #52"""

    def __init__(self, users: UserDAO | None = None, scores: DriverScoreDAO | None = None):
        self.users = users or UserDAO()
        self.scores = scores or DriverScoreDAO()

    def get_scores(self, user_id: int) -> list[dict]:
        if not self.users.exists(user_id):
            raise ServiceError(404, "User not found")
        return self.scores.list_for_user(user_id)
