from pydantic import BaseModel


class LoginRequest(BaseModel):
    """Body of POST /login: a username or driver's licence number, and a password"""
    identifier: str
    password: str
