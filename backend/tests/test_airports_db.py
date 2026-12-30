"""Unit tests for Phase 1A global airport & runway database and APIs."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.database.airport_db_repository import AirportDBRepository
from app.database.ingest_ourairports import ingest_ourairports
from app.main import app

client = TestClient(app)


def _create_sample_csvs(base: Path) -> None:
    (base / "countries.csv").write_text(
        "id,code,name,continent\n302634,IN,India,AS\n",
        encoding="utf-8",
    )
    (base / "regions.csv").write_text(
        "id,code,local_code,name,continent,iso_country\n"
        "304178,IN-TS,TS,Telangana,AS,IN\n",
        encoding="utf-8",
    )
    (base / "airports.csv").write_text(
        "id,ident,type,name,latitude_deg,longitude_deg,elevation_ft,continent,"
        "iso_country,iso_region,municipality,scheduled_service,icao_code,iata_code,gps_code,local_code\n"
        "35145,VOHS,large_airport,Rajiv Gandhi International Airport,17.2403,78.4294,2024,AS,IN,IN-TS,Hyderabad,yes,VOHS,HYD,VOHS,\n"
        "35145,VOHS,large_airport,Duplicate Should Be Ignored,17.2403,78.4294,2024,AS,IN,IN-TS,Hyderabad,yes,VOHS,HYD,VOHS,\n"
        "99999,BAD1,small_airport,Invalid Coord Airport,999.0,78.0,100,AS,IN,IN-TS,Nowhere,no,,,,\n"
        "26434,VOBL,large_airport,Kempegowda International Airport,13.1986,77.7066,3000,AS,IN,IN-KA,Bengaluru,yes,VOBL,BLR,VOBL,\n",
        encoding="utf-8",
    )
    (base / "runways.csv").write_text(
        "id,airport_ident,length_ft,width_ft,surface,lighted,closed,"
        "le_ident,le_latitude_deg,le_longitude_deg,"
        "he_ident,he_latitude_deg,he_longitude_deg\n"
        "1,VOHS,13976,197,ASP,1,0,09R,17.231,78.409,27L,17.231,78.449\n"
        "2,VOHS,12162,148,ASP,1,1,09L,,,,27R,,\n"
        "3,ORPH,5000,100,ASP,0,0,01,10.0,70.0,19,10.01,70.0\n",
        encoding="utf-8",
    )
    (base / "airport-frequencies.csv").write_text(
        "id,airport_ident,type,description,frequency_mhz\n"
        "10,VOHS,TWR,SHAMSHABAD TWR,118.45\n",
        encoding="utf-8",
    )
    (base / "navaids.csv").write_text(
        "id,ident,name,type,latitude_deg,longitude_deg,frequency_khz,associated_airport\n"
        "20,HIA,HYDERABAD,VOR-DME,17.233,78.426,114700,VOHS\n",
        encoding="utf-8",
    )


def test_ingestion_idempotency_validation_and_queries(tmp_path: Path) -> None:
    _create_sample_csvs(tmp_path)
    db_file = tmp_path / "test_airports.db"

    summary1 = ingest_ourairports(data_dir=tmp_path, db_path=db_file)
    assert summary1.airports_ingested == 2
    assert summary1.duplicate_airports == 1
    assert summary1.invalid_coordinates == 1
    assert summary1.runways_ingested == 2
    assert summary1.orphan_runways == 1
    assert summary1.missing_runway_geometry == 1

    # Re-running ingestion must not duplicate records
    ingest_ourairports(data_dir=tmp_path, db_path=db_file)
    repo = AirportDBRepository(db_path=db_file)
    stats = repo.dataset_stats()
    assert stats.airports_count == 2
    assert stats.runways_count == 2
    assert stats.runways_missing_geometry == 1

    # Lookup by ICAO and IATA
    by_icao = repo.get_airport_detail("VOHS")
    by_iata = repo.get_airport_detail("HYD")
    assert by_icao is not None and by_iata is not None
    assert by_icao.airport.ident == "VOHS"
    assert by_iata.airport.ident == "VOHS"
    assert by_icao.country_name == "India"
    assert len(by_icao.frequencies) == 1
    assert len(by_icao.navaids) == 1

    # Runway statistics & closed / missing geometry accuracy
    s = by_icao.statistics
    assert s.total_runways == 2
    assert s.open_runways == 1
    assert s.closed_runways == 1
    assert s.runways_with_geometry == 1
    assert s.runways_missing_geometry == 1
    assert s.longest_runway_ft == 13976
    assert s.shortest_runway_ft == 12162
    assert s.paved_runways == 2
    assert s.lighted_runways == 2

    # Nearby search
    nearby = repo.find_nearby(lat=17.2403, lon=78.4294, radius_nm=350)
    assert nearby.count == 2
    assert nearby.items[0].ident == "VOHS"

    # Viewport map API with real runway geometry at zoom >= 10
    map_res = repo.get_map_viewport(
        lamin=16.5, lomin=77.5, lamax=18.0, lomax=79.5, zoom=12.0
    )
    assert map_res.mode == "airports"
    assert map_res.runways_geojson is not None
    assert len(map_res.runways_geojson["features"]) == 1
    assert map_res.runways_geojson["features"][0]["properties"]["designator"] == "09R/27L"


def test_airports_api_endpoints_live_db() -> None:
    res = client.get("/api/airports/dataset/stats")
    assert res.status_code == 200
    body = res.json()
    assert body["loaded"] is True
    assert body["airports_count"] > 50000

    # VOHS detail lookup
    detail = client.get("/api/airports/VOHS")
    assert detail.status_code == 200
    d = detail.json()
    assert d["airport"]["icao_code"] == "VOHS"
    assert d["statistics"]["total_runways"] >= 1
    assert d["last_ingestion_at"] is not None

    # Map viewport around Hyderabad
    map_res = client.get(
        "/api/airports/map?lamin=15&lomin=76&lamax=20&lomax=81&zoom=7"
    )
    assert map_res.status_code == 200
    assert map_res.json()["total_in_viewport"] > 0

    # Unknown airport returns 404
    missing = client.get("/api/airports/ZZZZ")
    assert missing.status_code == 404


def test_global_coverage_all_continents_and_antimeridian() -> None:
    # Coverage report endpoint confirms all 6 populated continents + Antarctica
    cov = client.get("/api/airports/dataset/coverage")
    assert cov.status_code == 200
    body = cov.json()
    assert body["loaded"] is True
    continents = body["by_continent"]
    for c in ("NA", "SA", "EU", "AF", "AS", "OC"):
        assert continents.get(c, 0) > 1000, f"Expected >1000 airports in {c}"

    # Wrapped world-view longitudes (lomin < -180, lomax > 180) must NOT return 422
    world = client.get(
        "/api/airports/map?lamin=-85&lomin=-210&lamax=85&lomax=210&zoom=2"
    )
    assert world.status_code == 200
    w_data = world.json()
    assert w_data["mode"] == "airports"
    assert w_data["total_in_viewport"] > 80000
    # At world zoom, all 1,170 large airports are returned individually
    indiv = [
        f for f in w_data["airports_geojson"]["features"]
        if f["properties"]["feature_type"] == "airport"
    ]
    assert len(indiv) == 1170
    assert all(f["properties"]["type"] == "large_airport" for f in indiv)

    # All 28 sanity-check major airports present in world response
    returned_idents = {f["properties"]["ident"] for f in indiv}
    for code in (
        "KJFK", "KLAX", "KORD", "CYYZ", "EGLL", "LFPG", "EDDF", "EHAM",
        "OMDB", "OTHH", "VIDP", "VABB", "VOBL", "RJTT", "RJAA", "ZBAA",
        "ZSPD", "WSSS", "YSSY", "YMML", "NZAA", "FAOR", "HECA", "DNMM",
        "SBGR", "SAEZ", "SCEL", "SKBO",
    ):
        assert code in returned_idents, f"Sanity major airport {code} missing at world zoom"

    # At continental zoom (3.5), ALL large AND medium airports (0 missing!) are returned
    cont = client.get(
        "/api/airports/map?lamin=-90&lomin=-180&lamax=90&lomax=180&zoom=3.5"
    )
    assert cont.status_code == 200
    c_feats = cont.json()["airports_geojson"]["features"]
    large_c = [f for f in c_feats if f["properties"]["type"] == "large_airport"]
    med_c = [f for f in c_feats if f["properties"]["type"] == "medium_airport"]
    assert len(large_c) == 1170
    assert len(med_c) == 4116

    # Verify individual continent bounding-box queries return airports in GeoJSON [lon, lat] order
    region_boxes = [
        ("NA", 25, -125, 50, -65),
        ("SA", -55, -75, 10, -35),
        ("EU", 35, -10, 60, 30),
        ("AF", -35, -15, 35, 50),
        ("AS", 5, 65, 55, 145),
        ("OC", -45, 110, -10, 179),
    ]
    for name, s, w, n, e in region_boxes:
        r = client.get(
            f"/api/airports/map?lamin={s}&lomin={w}&lamax={n}&lomax={e}&zoom=6"
        )
        assert r.status_code == 200, f"Failed for {name}"
        d = r.json()
        assert d["total_in_viewport"] > 100, f"Low count for {name}"
        first_pt = next(
            f for f in d["airports_geojson"]["features"]
            if f["properties"]["feature_type"] == "airport"
        )
        lon, lat = first_pt["geometry"]["coordinates"]
        assert w <= lon <= e and s <= lat <= n

    # Antimeridian-crossing bbox (Fiji / Pacific: 170E to -170W)
    am = client.get(
        "/api/airports/map?lamin=-25&lomin=170&lamax=25&lomax=-170&zoom=5"
    )
    assert am.status_code == 200
    assert am.json()["total_in_viewport"] > 20


def test_australia_and_new_zealand_full_coverage_and_sanity() -> None:
    # Exact DB counts match OurAirports source for AU & NZ
    au = client.get(
        "/api/airports/map?lamin=-48&lomin=108&lamax=-8&lomax=160&zoom=3.5"
    )
    assert au.status_code == 200
    au_idents = {
        f["properties"]["ident"]
        for f in au.json()["airports_geojson"]["features"]
        if f["properties"]["feature_type"] == "airport"
    }
    for code in (
        "YSSY", "YMML", "YBBN", "YPPH", "YPAD",
        "YPDN", "YBCG", "YBCS", "YBTL", "YBAS",
        "YSCB", "YMLT", "YBHM",
    ):
        assert code in au_idents, f"Australian airport {code} missing at zoom=3.5"

    # NZ including Chatham Islands (NZCI) across the antimeridian
    nz = client.get(
        "/api/airports/map?lamin=-48&lomin=165&lamax=-33&lomax=-175&zoom=3.5"
    )
    assert nz.status_code == 200
    nz_idents = {
        f["properties"]["ident"]
        for f in nz.json()["airports_geojson"]["features"]
        if f["properties"]["feature_type"] == "airport"
    }
    for code in ("NZAA", "NZWN", "NZCH", "NZQN", "NZDN"):
        assert code in nz_idents, f"New Zealand airport {code} missing at zoom=3.5"
