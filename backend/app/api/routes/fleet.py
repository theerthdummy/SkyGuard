"""Phase 10B FastAPI routes for Fleet Manager & Aircraft Configuration."""

from fastapi import APIRouter, HTTPException, Query, status

from app.api.routes.simulations import manager as sim_manager
from app.fleet.catalogue import get_catalogue_model, search_catalogue
from app.fleet.identification import identify_aircraft_model
from app.fleet.specification_service import ModelLookupResponse, SpecificationLookupService
from pydantic import BaseModel, Field
from app.fleet.models import (
    CatalogueModel,
    CreateFleetAircraftRequest,
    FleetAircraft,
    FleetSummaryResponse,
    FleetValidationResponse,
    UpdateFleetAircraftRequest,
)
from app.fleet.repository import (
    DuplicateRegistrationError,
    FleetAircraftNotFoundError,
    FleetRepository,
    validate_fleet_config,
)

router = APIRouter(tags=["fleet"])
fleet_repo = FleetRepository()
spec_service = SpecificationLookupService()


class ModelQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=120)


def _is_assigned_to_active_simulation(aircraft_id: str) -> bool:
    aid = aircraft_id.strip().upper()
    for sim in sim_manager.list_all().items:
        if sim.status.value in ("RUNNING", "PAUSED"):
            for ac in sim.aircraft:
                if ac.aircraft_id.upper() == aid:
                    return True
    return False


@router.get("/summary", response_model=FleetSummaryResponse)
def get_fleet_summary() -> FleetSummaryResponse:
    return fleet_repo.summary()


@router.get("/catalogue", response_model=list[CatalogueModel])
def list_catalogue(
    q: str | None = Query(default=None),
    manufacturer: str | None = Query(default=None),
    category: str | None = Query(default=None),
) -> list[CatalogueModel]:
    return search_catalogue(q=q, manufacturer=manufacturer, category=category)


@router.get("/catalogue/{catalogue_id}", response_model=CatalogueModel)
def get_catalogue_detail(catalogue_id: str) -> CatalogueModel:
    model = get_catalogue_model(catalogue_id)
    if model is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Catalogue model '{catalogue_id}' not found.",
        )
    return model


@router.post("/identify-model")
def identify_model_endpoint(req: ModelQueryRequest) -> dict:
    res = identify_aircraft_model(req.query)
    return {
        "query": res.query,
        "status": res.status,
        "manufacturer": res.manufacturer,
        "family": res.family,
        "model": res.model,
        "variant": res.variant,
        "category": res.category,
        "engine_count": res.engine_count,
        "engine_type": res.engine_type,
        "catalogue_id": res.catalogue_id,
        "confidence": res.confidence,
        "candidates": res.candidates,
        "notes": res.notes,
    }


@router.post("/specifications/lookup", response_model=ModelLookupResponse)
async def lookup_aircraft_specifications(req: ModelQueryRequest) -> ModelLookupResponse:
    return await spec_service.lookup(req.query)


@router.post("/validate", response_model=FleetValidationResponse)
def validate_aircraft_configuration(
    req: CreateFleetAircraftRequest,
) -> FleetValidationResponse:
    return validate_fleet_config(req)


@router.get("/aircraft", response_model=list[FleetAircraft])
def list_fleet_aircraft(
    q: str | None = Query(default=None),
    manufacturer: str | None = Query(default=None),
    model: str | None = Query(default=None),
    category: str | None = Query(default=None),
    engine_type: str | None = Query(default=None),
) -> list[FleetAircraft]:
    return fleet_repo.list_all(
        q=q,
        manufacturer=manufacturer,
        model=model,
        category=category,
        engine_type=engine_type,
    )


@router.get("/aircraft/{aircraft_id}", response_model=FleetAircraft)
def get_fleet_aircraft(aircraft_id: str) -> FleetAircraft:
    ac = fleet_repo.get(aircraft_id)
    if ac is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Fleet aircraft '{aircraft_id}' not found.",
        )
    return ac


@router.post(
    "/aircraft",
    response_model=FleetAircraft,
    status_code=status.HTTP_201_CREATED,
)
def create_fleet_aircraft(req: CreateFleetAircraftRequest) -> FleetAircraft:
    try:
        return fleet_repo.create(req)
    except DuplicateRegistrationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        )


@router.patch("/aircraft/{aircraft_id}", response_model=FleetAircraft)
def update_fleet_aircraft(
    aircraft_id: str, req: UpdateFleetAircraftRequest
) -> FleetAircraft:
    try:
        return fleet_repo.update(aircraft_id, req)
    except FleetAircraftNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except DuplicateRegistrationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        )


@router.post(
    "/aircraft/{aircraft_id}/duplicate",
    response_model=FleetAircraft,
    status_code=status.HTTP_201_CREATED,
)
def duplicate_fleet_aircraft(
    aircraft_id: str,
    new_registration: str | None = Query(default=None),
) -> FleetAircraft:
    try:
        return fleet_repo.duplicate(aircraft_id, new_registration=new_registration)
    except FleetAircraftNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except DuplicateRegistrationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.delete("/aircraft/{aircraft_id}")
def delete_fleet_aircraft(aircraft_id: str) -> dict:
    if _is_assigned_to_active_simulation(aircraft_id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot delete aircraft '{aircraft_id}': currently assigned to an active simulation.",
        )
    deleted = fleet_repo.delete(aircraft_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Fleet aircraft '{aircraft_id}' not found.",
        )
    return {"deleted": True, "aircraft_id": aircraft_id.upper()}
