from driverkarma.daos.user_dao import UserDAO
from driverkarma.services.errors import ServiceError
from driverkarma.services.password_hasher import PasswordHasher


class AuthService:
    """Handles user login via username or driver license number AB #53"""

    def __init__(self, users: UserDAO | None = None, hasher: PasswordHasher | None = None):
        self.users = users or UserDAO()
        self.hasher = hasher or PasswordHasher()

    def login(self, identifier: str, password: str) -> dict:
        matches = self.users.find_by_identifier(identifier)

        if len(matches) == 1:
            user = matches[0]
            if not self.hasher.check(password, user.password_hash):
                raise ServiceError(401, "Incorrect username or password")
            return {
                "user_id": user.user_id,
                "full_name": user.full_name,
                "profile_score": user.profile_score,
            }
        elif len(matches) == 0:
            raise ServiceError(401, "Incorrect username or password")
        else:
            raise ServiceError(500, "Internal Server Error")
