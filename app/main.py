import json
from pathlib import Path
from typing import List

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from .aggregation import aggregate_networks
from .database import Base, SessionLocal, engine
from .models import WifiNetwork, WifiScanBatch
from .schemas import (
    WifiAggregateCollectionOut,
    WifiBatchOut,
    WifiPointOut,
    WifiScanIn,
    WifiScanSavedOut,
)

Base.metadata.create_all(bind=engine)

app = FastAPI(title="WiFi Map Collector")
static_dir = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.get("/")
def root():
    return {
        "status": "ok",
        "message": "WiFi collector is running",
        "map_url": "/map",
        "aggregates_url": "/api/wifi-aggregated-networks",
    }


@app.get("/map", response_class=FileResponse)
def map_page():
    return FileResponse(static_dir / "map.html")


@app.post("/api/wifi-scan", response_model=WifiScanSavedOut)
def receive_wifi_scan(payload: WifiScanIn, db: Session = Depends(get_db)):
    phone_location = payload.phone_location
    esp = payload.esp_payload

    batch = WifiScanBatch(
        phone_timestamp=payload.phone_timestamp,
        phone_readable_time=payload.phone_readable_time,

        latitude=phone_location.latitude if phone_location else None,
        longitude=phone_location.longitude if phone_location else None,
        accuracy_m=phone_location.accuracy_m if phone_location else None,
        altitude=phone_location.altitude if phone_location else None,
        speed=phone_location.speed if phone_location else None,
        bearing=phone_location.bearing if phone_location else None,
        provider=phone_location.provider if phone_location else None,
        location_time=phone_location.location_time if phone_location else None,
        location_error=phone_location.error if phone_location else None,

        esp_type=esp.type,
        esp_status=esp.status,
        esp_device_name=esp.device_name,
        esp_scan_time=esp.scan_time,

        raw_payload=payload.model_dump_json()
    )

    db.add(batch)
    db.flush()

    networks_saved = 0
    for net in esp.networks:
        row = WifiNetwork(
            batch_id=batch.id,
            ssid=net.ssid,
            bssid=net.bssid,
            rssi=net.rssi,
            channel=net.channel,
            encryption=net.encryption,
            raw_network_json=json.dumps(net.model_dump(), ensure_ascii=False)
        )
        db.add(row)
        networks_saved += 1

    db.commit()
    db.refresh(batch)

    return WifiScanSavedOut(
        status="ok",
        batch_id=batch.id,
        networks_saved=networks_saved
    )


@app.get("/api/wifi-scan", response_model=List[WifiBatchOut])
def list_batches(limit: int = 100, db: Session = Depends(get_db)):
    rows = (
        db.query(WifiScanBatch)
        .order_by(WifiScanBatch.id.desc())
        .limit(limit)
        .all()
    )

    return [
        WifiBatchOut(
            id=row.id,
            phone_timestamp=row.phone_timestamp,
            phone_readable_time=row.phone_readable_time,
            latitude=row.latitude,
            longitude=row.longitude,
            esp_type=row.esp_type,
            esp_device_name=row.esp_device_name,
            esp_scan_time=row.esp_scan_time,
            networks_count=len(row.networks),
        )
        for row in rows
    ]


@app.get("/api/wifi-points", response_model=List[WifiPointOut])
def wifi_points(limit: int = 1000, db: Session = Depends(get_db)):
    rows = (
        db.query(WifiNetwork, WifiScanBatch)
        .join(WifiScanBatch, WifiNetwork.batch_id == WifiScanBatch.id)
        .order_by(WifiNetwork.id.desc())
        .limit(limit)
        .all()
    )

    result = []
    for network, batch in rows:
        result.append(
            WifiPointOut(
                batch_id=batch.id,
                latitude=batch.latitude,
                longitude=batch.longitude,
                accuracy_m=batch.accuracy_m,
                ssid=network.ssid,
                bssid=network.bssid,
                rssi=network.rssi,
                channel=network.channel,
                encryption=network.encryption,
            )
        )
    return result


@app.get(
    "/api/wifi-aggregated-networks",
    response_model=WifiAggregateCollectionOut,
)
def wifi_aggregated_networks(
    min_observations: int = 2,
    limit: int = 250,
    include_points: bool = True,
    max_accuracy_m: float = 200.0,
    db: Session = Depends(get_db),
):
    rows = (
        db.query(WifiNetwork, WifiScanBatch)
        .join(WifiScanBatch, WifiNetwork.batch_id == WifiScanBatch.id)
        .filter(WifiScanBatch.latitude.isnot(None))
        .filter(WifiScanBatch.longitude.isnot(None))
        .filter(WifiNetwork.bssid.isnot(None))
        .order_by(WifiNetwork.id.desc())
        .all()
    )

    return aggregate_networks(
        rows,
        min_observations=max(1, min_observations),
        limit=max(1, limit),
        include_points=include_points,
        max_accuracy_m=max_accuracy_m if max_accuracy_m > 0 else None,
    )


@app.get("/api/health")
def health():
    return {"status": "ok"}
