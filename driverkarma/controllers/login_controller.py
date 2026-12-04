from fastapi import APIRouter

from driverkarma.models.login import LoginRequest
from driverkarma.services.auth_service import AuthService

router = APIRouter(tags=["Login"])
auth_service = AuthService()


@router.post("/login")
def login(req: LoginRequest):
    """Sign in with a username or driver's licence number and a password"""
    return auth_service.login(req.identifier, req.password)
