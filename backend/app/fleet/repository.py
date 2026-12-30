"""Persistent SQLite WAL store for Phase 10B Fleet Manager aircraft configs."""

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT
from app.fleet.catalogue import get_catalogue_model
from app.fleet.models import (
    CreateFleetAircraftRequest,
    FleetAircraft,
    FleetSummaryResponse,
    FleetValidationResponse,
    ProvenanceStatus,
    SpecField,
    UpdateFleetAircraftRequest,
)

DEFAULT_FLEET_DB_PATH = PROJECT_ROOT / "data" / "skyguard_fleet.db"

FLEET_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS fleet_aircraft (
    aircraft_id TEXT PRIMARY KEY,
    registration TEXT UNIQUE,
    callsign TEXT,
    fleet_group TEXT NOT NULL,
    manufacturer TEXT NOT NULL,
    model TEXT NOT NULL,
    category TEXT NOT NULL,
    engine_count INTEGER,
    engine_type TEXT,
    is_custom INTEGER NOT NULL DEFAULT 0,
    catalogue_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_fleet_mfr ON fleet_aircraft(manufacturer);
CREATE INDEX IF NOT EXISTS idx_fleet_cat ON fleet_aircraft(category);
CREATE INDEX IF NOT EXISTS idx_fleet_eng ON fleet_aircraft(engine_type);
"""


class DuplicateRegistrationError(ValueError):
    """Raised when an aircraft registration already exists in the fleet."""


class FleetAircraftNotFoundError(LookupError):
    """Raised when a fleet aircraft ID does not exist."""


def validate_fleet_config(req: CreateFleetAircraftRequest | FleetAircraft) -> FleetValidationResponse:
    errors: list[str] = []
    warnings: list[str] = []
    unknowns: list[str] = []

    ch = req.characteristics
    if (
        ch.max_landing_weight_kg is not None
        and ch.max_takeoff_weight_kg is not None
        and ch.max_landing_weight_kg > ch.max_takeoff_weight_kg
    ):
        errors.append("max_landing_weight_kg cannot exceed max_takeoff_weight_kg.")
    if (
        ch.empty_weight_kg is not None
        and ch.max_takeoff_weight_kg is not None
        and ch.empty_weight_kg >= ch.max_takeoff_weight_kg
    ):
        errors.append("empty_weight_kg must be less than max_takeoff_weight_kg.")
    if (
        ch.cruise_speed_kts is not None
        and ch.max_operating_speed_kts is not None
        and ch.cruise_speed_kts > ch.max_operating_speed_kts
    ):
        errors.append("cruise_speed_kts cannot exceed max_operating_speed_kts.")

    for fname in (
        "max_fuel_capacity_kg",
        "max_takeoff_weight_kg",
        "cruise_speed_kts",
        "service_ceiling_ft",
    ):
        if getattr(ch, fname) is None:
            unknowns.append(fname)
    if req.performance.fuel_flow_cruise_kg_per_hour is None:
        unknowns.append("fuel_flow_cruise_kg_per_hour")
    if unknowns:
        warnings.append(
            f"Unknown specs preserved as UNKNOWN ({len(unknowns)} field(s)): {', '.join(unknowns)}."
        )

    return FleetValidationResponse(
        valid=len(errors) == 0,
        warnings=warnings,
        errors=errors,
        unknown_fields=unknowns,
    )


class FleetRepository:
    """Thread-safe SQLite WAL repository for saved fleet aircraft configurations."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_FLEET_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._connect()
        try:
            conn.executescript(FLEET_SCHEMA_SQL)
            conn.commit()
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _build_provenance(self, req: CreateFleetAircraftRequest) -> dict[str, SpecField]:
        prov: dict[str, SpecField] = {}
        now = datetime.now(tz=timezone.utc)
        if req.catalogue_id:
            cat = get_catalogue_model(req.catalogue_id)
            if cat:
                prov = {k: v.model_copy(deep=True) for k, v in cat.specs.items()}

        # Record user-configured values without erasing original verified source notes
        for fname, val in req.characteristics.model_dump().items():
            if val is not None:
                prev = prov.get(fname)
                prov[fname] = SpecField(
                    value=val,
                    unit=prev.unit if prev else None,
                    source_name="user_configured",
                    source_url=prev.source_url if prev else None,
                    status=ProvenanceStatus.USER_CONFIGURED,
                    verified_at=now,
                )
        for fname, val in req.performance.model_dump().items():
            if val is not None:
                prov[fname] = SpecField(
                    value=val,
                    source_name="user_configured",
                    status=ProvenanceStatus.USER_CONFIGURED,
                    verified_at=now,
                )
        return prov

    def create(self, req: CreateFleetAircraftRequest) -> FleetAircraft:
        validation = validate_fleet_config(req)
        if not validation.valid:
            raise ValueError("; ".join(validation.errors))

        aid = (req.aircraft_id or f"flt-{uuid.uuid4().hex[:8]}").strip().upper()
        reg = req.registration.strip().upper() if req.registration and req.registration.strip() else None
        now = datetime.now(tz=timezone.utc)
        prov = self._build_provenance(req)

        ac = FleetAircraft(
            aircraft_id=aid,
            registration=reg,
            callsign=req.callsign.strip().upper() if req.callsign else None,
            fleet_group=req.fleet_group.strip() or "General",
            manufacturer=req.manufacturer.strip(),
            model=req.model.strip(),
            category=req.category.strip() or "Custom",
            engine_count=req.engine_count,
            engine_type=req.engine_type.strip() if req.engine_type else None,
            is_custom=req.is_custom or not bool(req.catalogue_id),
            catalogue_id=req.catalogue_id,
            characteristics=req.characteristics,
            performance=req.performance,
            provenance=prov,
            notes=req.notes,
            created_at=now,
            updated_at=now,
        )

        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO fleet_aircraft (
                    aircraft_id, registration, callsign, fleet_group,
                    manufacturer, model, category, engine_count, engine_type,
                    is_custom, catalogue_id, created_at, updated_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ac.aircraft_id,
                    ac.registration,
                    ac.callsign,
                    ac.fleet_group,
                    ac.manufacturer,
                    ac.model,
                    ac.category,
                    ac.engine_count,
                    ac.engine_type,
                    1 if ac.is_custom else 0,
                    ac.catalogue_id,
                    ac.created_at.isoformat(),
                    ac.updated_at.isoformat(),
                    ac.model_dump_json(),
                ),
            )
            conn.commit()
            return ac
        except sqlite3.IntegrityError as exc:
            msg = str(exc).lower()
            if "registration" in msg:
                raise DuplicateRegistrationError(
                    f"Registration '{reg}' already exists in the fleet."
                ) from exc
            raise ValueError(f"Aircraft '{aid}' already exists in the fleet.") from exc
        finally:
            conn.close()

    def get(self, aircraft_id: str) -> FleetAircraft | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT payload_json FROM fleet_aircraft WHERE aircraft_id = ?",
                (aircraft_id.strip().upper(),),
            ).fetchone()
            return FleetAircraft.model_validate_json(row["payload_json"]) if row else None
        finally:
            conn.close()

    def list_all(
        self,
        *,
        q: str | None = None,
        manufacturer: str | None = None,
        model: str | None = None,
        category: str | None = None,
        engine_type: str | None = None,
    ) -> list[FleetAircraft]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT payload_json FROM fleet_aircraft ORDER BY updated_at DESC"
            ).fetchall()
            items = [FleetAircraft.model_validate_json(r["payload_json"]) for r in rows]
        finally:
            conn.close()

        if manufacturer:
            mf = manufacturer.strip().lower()
            items = [a for a in items if mf in a.manufacturer.lower()]
        if model:
            md = model.strip().lower()
            items = [a for a in items if md in a.model.lower()]
        if category:
            cat = category.strip().lower()
            items = [a for a in items if cat in a.category.lower()]
        if engine_type:
            eng = engine_type.strip().lower()
            items = [a for a in items if a.engine_type and eng in a.engine_type.lower()]
        if q:
            term = q.strip().lower()
            items = [
                a
                for a in items
                if term in a.aircraft_id.lower()
                or (a.registration and term in a.registration.lower())
                or (a.callsign and term in a.callsign.lower())
                or term in a.manufacturer.lower()
                or term in a.model.lower()
            ]
        return items

    def update(self, aircraft_id: str, req: UpdateFleetAircraftRequest) -> FleetAircraft:
        existing = self.get(aircraft_id)
        if existing is None:
            raise FleetAircraftNotFoundError(f"Aircraft '{aircraft_id}' not found.")

        patch = req.model_dump(exclude_unset=True)
        now = datetime.now(tz=timezone.utc)
        if "registration" in patch:
            patch["registration"] = (
                patch["registration"].strip().upper()
                if patch["registration"] and patch["registration"].strip()
                else None
            )
        if "callsign" in patch and patch["callsign"]:
            patch["callsign"] = patch["callsign"].strip().upper()

        updated = existing.model_copy(update={**patch, "updated_at": now})
        validation = validate_fleet_config(updated)
        if not validation.valid:
            raise ValueError("; ".join(validation.errors))

        conn = self._connect()
        try:
            conn.execute(
                """
                UPDATE fleet_aircraft SET
                    registration = ?, callsign = ?, fleet_group = ?,
                    manufacturer = ?, model = ?, category = ?,
                    engine_count = ?, engine_type = ?, updated_at = ?, payload_json = ?
                WHERE aircraft_id = ?
                """,
                (
                    updated.registration,
                    updated.callsign,
                    updated.fleet_group,
                    updated.manufacturer,
                    updated.model,
                    updated.category,
                    updated.engine_count,
                    updated.engine_type,
                    updated.updated_at.isoformat(),
                    updated.model_dump_json(),
                    existing.aircraft_id,
                ),
            )
            conn.commit()
            return updated
        except sqlite3.IntegrityError as exc:
            raise DuplicateRegistrationError(
                f"Registration '{updated.registration}' already exists in the fleet."
            ) from exc
        finally:
            conn.close()

    def duplicate(self, aircraft_id: str, new_registration: str | None = None) -> FleetAircraft:
        src = self.get(aircraft_id)
        if src is None:
            raise FleetAircraftNotFoundError(f"Aircraft '{aircraft_id}' not found.")
        return self.create(
            CreateFleetAircraftRequest(
                registration=new_registration,
                callsign=src.callsign,
                fleet_group=src.fleet_group,
                manufacturer=src.manufacturer,
                model=src.model,
                category=src.category,
                engine_count=src.engine_count,
                engine_type=src.engine_type,
                is_custom=src.is_custom,
                catalogue_id=src.catalogue_id,
                characteristics=src.characteristics,
                performance=src.performance,
                notes=src.notes,
            )
        )

    def delete(self, aircraft_id: str) -> bool:
        conn = self._connect()
        try:
            cur = conn.execute(
                "DELETE FROM fleet_aircraft WHERE aircraft_id = ?",
                (aircraft_id.strip().upper(),),
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    def summary(self) -> FleetSummaryResponse:
        items = self.list_all()
        by_mfr: dict[str, int] = {}
        by_cat: dict[str, int] = {}
        by_eng: dict[str, int] = {}
        for a in items:
            by_mfr[a.manufacturer] = by_mfr.get(a.manufacturer, 0) + 1
            by_cat[a.category] = by_cat.get(a.category, 0) + 1
            eng = a.engine_type or "UNKNOWN"
            by_eng[eng] = by_eng.get(eng, 0) + 1
        return FleetSummaryResponse(
            total_aircraft=len(items),
            catalogue_backed=sum(1 for a in items if not a.is_custom),
            custom_aircraft=sum(1 for a in items if a.is_custom),
            by_manufacturer=by_mfr,
            by_category=by_cat,
            by_engine_type=by_eng,
        )
