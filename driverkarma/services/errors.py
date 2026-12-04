class ServiceError(Exception):
    """A request that can't be completed. main.py turns it into an HTTP error response,
    so the services and DAOs don't need to know about HTTP."""

    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
