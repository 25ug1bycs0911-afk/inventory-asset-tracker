"""REST API for the Inventory and Asset Tracker."""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import auth, crud, logbook, maintenance
from .database import init_db
from .errors import Conflict, NotFound, TooManyAttempts, Unauthorized
from .schemas import (AllocationCreate, Asset, ConditionUpdate, Login, RecordId, ReturnRecord,
                      TicketClose, TicketCreate, UserCreate)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Inventory and Asset Tracker API", version="2.0.0", lifespan=lifespan)
bearer = HTTPBearer(auto_error=False)

ERROR_CODES = {NotFound: 404, Conflict: 409, Unauthorized: 401, TooManyAttempts: 429}


def handle(_: Request, exc: Exception):
    return JSONResponse(status_code=ERROR_CODES[type(exc)], content={"detail": str(exc)})


for error in ERROR_CODES:
    app.add_exception_handler(error, handle)


def token_of(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str:
    if credentials is None:
        raise Unauthorized("Please sign in")
    return credentials.credentials


def current_user(token: str = Depends(token_of)) -> dict:
    return auth.user_for_token(token)


def admin(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an admin can do this")
    return user


signed_in = [Depends(current_user)]


@app.post("/login")
def login(body: Login):
    return auth.login(body.username, body.password)


@app.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(token: str = Depends(token_of)):
    auth.logout(token)


@app.get("/users", dependencies=[Depends(admin)])
def list_users():
    return auth.list_users()


@app.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, user: dict = Depends(admin)):
    return auth.create_user(body, user["username"])


@app.get("/activity", dependencies=[Depends(admin)])
def activity():
    return logbook.recent()


@app.get("/assets", dependencies=signed_in)
def list_assets(name: str = "", category: str = "", status: str = ""):
    return crud.list_assets(name, category, status)


@app.get("/assets/{asset_id}", dependencies=signed_in)
def get_asset(asset_id: RecordId):
    return crud.get_asset(asset_id)


@app.post("/assets", status_code=status.HTTP_201_CREATED)
def create_asset(asset: Asset, user: dict = Depends(admin)):
    return crud.create_asset(asset, user["username"])


@app.put("/assets/{asset_id}")
def update_asset(asset_id: RecordId, asset: Asset, user: dict = Depends(admin)):
    return crud.update_asset(asset_id, asset, user["username"])


@app.patch("/assets/{asset_id}/condition")
def update_condition(asset_id: RecordId, body: ConditionUpdate, user: dict = Depends(admin)):
    return crud.update_condition(asset_id, body.condition, user["username"])


@app.delete("/assets/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_asset(asset_id: RecordId, user: dict = Depends(admin)):
    crud.delete_asset(asset_id, user["username"])
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/allocations", dependencies=signed_in)
def list_allocations(open_only: bool = False):
    return crud.list_allocations(open_only)


@app.post("/allocations", status_code=status.HTTP_201_CREATED)
def allocate(body: AllocationCreate, user: dict = Depends(admin)):
    return crud.allocate(body, user["username"])


@app.patch("/allocations/{allocation_id}/return")
def record_return(allocation_id: RecordId, body: ReturnRecord, user: dict = Depends(admin)):
    return crud.record_return(allocation_id, body.return_date.isoformat(), user["username"])


@app.get("/tickets", dependencies=signed_in)
def list_tickets():
    return maintenance.list_tickets()


@app.post("/tickets", status_code=status.HTTP_201_CREATED)
def open_ticket(body: TicketCreate, user: dict = Depends(current_user)):
    return maintenance.open_ticket(body.asset_id, body.issue, user["username"])


@app.patch("/tickets/{ticket_id}/repair")
def start_repair(ticket_id: RecordId, user: dict = Depends(admin)):
    return maintenance.start_repair(ticket_id, user["username"])


@app.patch("/tickets/{ticket_id}/close")
def close_ticket(ticket_id: RecordId, body: TicketClose, user: dict = Depends(admin)):
    return maintenance.close_ticket(ticket_id, body.resolution, body.condition, user["username"])
