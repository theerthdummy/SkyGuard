# Global Airport Coverage Audit & Repair

## 1. Source Dataset Version & Timestamp
- **Source:** OurAirports global CSV datasets (`https://ourairports.com/data/`)
  - `airports.csv` (`12.2 MB`)
  - `runways.csv` (`3.9 MB`)
  - `airport-frequencies.csv` (`1.24 MB`)
  - `navaids.csv` (`1.45 MB`)
  - `regions.csv` (`0.46 MB`)
  - `countries.csv` (`0.02 MB`)
- **Database:** `data/skyguard_airports.db` (SQLite WAL mode with composite `(latitude, longitude)` and relational indexes)
- **Audit generated:** `2026-12-25` (machine-readable JSON: `docs/airport_audit_report.json`, country CSV: `docs/airport_audit_by_country.csv`)

## 2. Source vs Database Counts by Airport Type

| Airport Type | Source CSV | SQLite DB | Discrepancy |
| --- | ---: | ---: | ---: |
| `large_airport` | 1,170 | 1,170 | 0 |
| `medium_airport` | 4,116 | 4,116 | 0 |
| `small_airport` | 42,787 | 42,787 | 0 |
| `heliport` | 23,395 | 23,395 | 0 |
| `closed` | 13,790 | 13,790 | 0 |
| `seaplane_base` | 1,281 | 1,281 | 0 |
| `balloonport` | 62 | 62 | 0 |
| **Total** | **86,601** | **86,601** | **0** |

- **Runways:** `49,959` total (`18,694` with complete endpoint geometry; `31,265` honestly stored with `NULL` endpoints — never fabricated).
- **Rejected records:** `0` missing ID/name · `0` duplicates · `0` invalid coordinates · `0` orphan runways.

## 3. Coverage by Continent

| Continent | Source | SQLite DB | Discrepancy |
| --- | ---: | ---: | ---: |
| North America (`NA`) | 39,999 | 39,999 | 0 |
| Asia (`AS`) | 12,863 | 12,863 | 0 |
| Europe (`EU`) | 12,660 | 12,660 | 0 |
| South America (`SA`) | 12,508 | 12,508 | 0 |
| Africa (`AF`) | 4,269 | 4,269 | 0 |
| Oceania (`OC`) | 4,256 | 4,256 | 0 |
| Antarctica (`AN`) | 46 | 46 | 0 |

- **Countries audited:** `247` (`0` countries with discrepancies). Full table exported to `docs/airport_audit_by_country.csv`.

## 4. Root Cause Identified & Fixed

**Root cause:**
1. At continental zoom (`zoom = 3.5`), `GET /api/airports/map` defaulted to `LIMIT 4000`, which **silently truncated `1,286` out of `4,116` `medium_airport` records** globally (`1,170` large + `2,830` medium returned = `4,000`).
2. `get_map_viewport` also still computed and serialized obsolete `feature_type: "cluster"` records even after cluster layers were removed from MapLibre.

**Fix applied:**
1. Raised `GET /api/airports/map` default `limit` from `4000` to `6000` (max `10000`) in `backend/app/api/routes/airports.py` so **all `1,170` large + all `4,116` medium airports (`5,286` total)** return uncapped.
2. Removed obsolete server-side cluster SQL generation from `backend/app/database/airport_db_repository.py`, returning clean `mode="airports"` GeoJSON features only.

## 5. API & GeoJSON Counts (After Repair)

| Query | Total in Viewport | Large Returned | Medium Returned | Missing |
| --- | ---: | ---: | ---: | ---: |
| World (`zoom=1.9`) | 86,601 | **1,170 / 1,170** | 0 (progressive zoom) | 0 large |
| Continental (`zoom=3.5`) | 86,601 | **1,170 / 1,170** | **4,116 / 4,116** | **0** |

## 6. Independent Major Airport Sanity Checks (28 / 28 Present)

All 28 sanity-check airports exist in SQLite **and** are returned by `GET /api/airports/map` at default world zoom (`1.9`):
- **NA:** `KJFK`, `KLAX`, `KORD`, `CYYZ`
- **EU:** `EGLL`, `LFPG`, `EDDF`, `EHAM`
- **ME / AS:** `OMDB`, `OTHH`, `VIDP`, `VABB`, `VOBL`, `RJTT`, `RJAA`, `ZBAA`, `ZSPD`, `WSSS`
- **OC:** `YSSY`, `YMML`, `NZAA`
- **AF:** `FAOR`, `HECA`, `DNMM`
- **SA:** `SBGR`, `SAEZ`, `SCEL`, `SKBO`

## 7. Files Changed
- `backend/app/api/routes/airports.py` (default `limit=6000`, max `10000`)
- `backend/app/database/airport_db_repository.py` (removed obsolete cluster query; uncapped large + medium airport delivery)
- `backend/tests/test_airports_db.py` (added 28-airport sanity check and `1,170` large + `4,116` medium assertions)
- `GLOBAL_AIRPORT_COVERAGE_AUDIT.md` (this report)

## 8. Remaining Limitations
- Dense regional viewports containing > 6,000 small airports/heliports at `zoom >= 8` are still bounded by `limit` for browser performance; panning/zooming in further reveals every record.
- `31,265` runway records lack endpoint coordinates in the OurAirports source CSV (stored honestly as `NULL`).
- SkyGuard is an educational prototype — OurAirports data is community reference data, not certified for operational dispatch or navigation.
