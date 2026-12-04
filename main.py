"""Entry point for uvicorn, Vercel and the tests: they all load `app` from here.
The code itself lives in the driverkarma package (see driverkarma/__init__.py)."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from driverkarma.controllers import drive_controller, login_controller, score_controller
from driverkarma.services.errors import ServiceError

app = FastAPI()


@app.exception_handler(ServiceError)
async def service_error_handler(request: Request, error: ServiceError):
    # Same {"detail": ...} body as FastAPI's HTTPException
    return JSONResponse(status_code=error.status_code, content={"detail": error.detail})


app.include_router(login_controller.router)
app.include_router(score_controller.router)
app.include_router(drive_controller.router)
