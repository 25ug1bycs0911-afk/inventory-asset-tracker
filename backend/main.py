"""REST API for the Inventory and Asset Tracker."""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse

from . import crud
from .database import init_db
from .schemas import AllocationCreate, Asset, ConditionUpdate, RecordId, ReturnRecord


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Inventory and Asset Tracker API", version="1.0.0", lifespan=lifespan)


@app.exception_handler(crud.NotFound)
def not_found(_: Request, exc: crud.NotFound):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(crud.Conflict)
def conflict(_: Request, exc: crud.Conflict):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.get("/assets")
def list_assets(name: str = "", category: str = "", status: str = ""):
    return crud.list_assets(name, category, status)


@app.get("/assets/{asset_id}")
def get_asset(asset_id: RecordId):
    return crud.get_asset(asset_id)


@app.post("/assets", status_code=status.HTTP_201_CREATED)
def create_asset(asset: Asset):
    return crud.create_asset(asset)


@app.put("/assets/{asset_id}")
def update_asset(asset_id: RecordId, asset: Asset):
    return crud.update_asset(asset_id, asset)


@app.patch("/assets/{asset_id}/condition")
def update_condition(asset_id: RecordId, body: ConditionUpdate):
    return crud.update_condition(asset_id, body.condition)


@app.delete("/assets/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_asset(asset_id: RecordId):
    crud.delete_asset(asset_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/allocations")
def list_allocations(open_only: bool = False):
    return crud.list_allocations(open_only)


@app.post("/allocations", status_code=status.HTTP_201_CREATED)
def allocate(body: AllocationCreate):
    return crud.allocate(body)


@app.patch("/allocations/{allocation_id}/return")
def record_return(allocation_id: RecordId, body: ReturnRecord):
    return crud.record_return(allocation_id, body.return_date.isoformat())
