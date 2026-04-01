from typing import List, Optional
from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class PhoneLocationSchema(BaseModel):
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    accuracy_m: Optional[float] = None
    altitude: Optional[float] = None
    speed: Optional[float] = None
    bearing: Optional[float] = None
    provider: Optional[str] = None
    location_time: Optional[int] = None
    error: Optional[str] = None


class WifiNetworkSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")

    ssid: Optional[str] = None
    bssid: Optional[str] = None
    rssi: Optional[int] = Field(
        default=None,
        validation_alias=AliasChoices("rssi", "rssi_dbm"),
    )
    channel: Optional[int] = None
    encryption: Optional[str] = None


class EspPayloadSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")

    type: Optional[str] = None
    status: Optional[str] = None
    device_name: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("device_name", "device"),
    )
    scan_time: Optional[int] = Field(
        default=None,
        validation_alias=AliasChoices("scan_time", "millis"),
    )
    networks: List[WifiNetworkSchema] = Field(default_factory=list)


class WifiScanIn(BaseModel):
    phone_timestamp: int
    phone_readable_time: Optional[str] = None
    phone_location: Optional[PhoneLocationSchema] = None
    esp_payload: EspPayloadSchema

    class Config:
        extra = "allow"


class WifiScanSavedOut(BaseModel):
    status: str
    batch_id: int
    networks_saved: int


class WifiBatchOut(BaseModel):
    id: int
    phone_timestamp: int
    phone_readable_time: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    esp_type: Optional[str] = None
    esp_device_name: Optional[str] = None
    esp_scan_time: Optional[int] = None
    networks_count: int


class WifiPointOut(BaseModel):
    batch_id: int
    latitude: Optional[float]
    longitude: Optional[float]
    accuracy_m: Optional[float]
    ssid: Optional[str]
    bssid: Optional[str]
    rssi: Optional[int]
    channel: Optional[int]
    encryption: Optional[str]


class WifiObservationOut(BaseModel):
    batch_id: int
    phone_timestamp: int
    phone_readable_time: Optional[str] = None
    latitude: float
    longitude: float
    accuracy_m: Optional[float] = None
    ssid: Optional[str] = None
    bssid: str
    rssi: Optional[int] = None
    channel: Optional[int] = None
    encryption: Optional[str] = None


class WifiAggregateOut(BaseModel):
    bssid: str
    ssid: Optional[str] = None
    channel: Optional[int] = None
    encryption: Optional[str] = None
    observation_count: int
    unique_batch_count: int
    strongest_rssi: Optional[int] = None
    weakest_rssi: Optional[int] = None
    avg_rssi: Optional[float] = None
    estimated_latitude: float
    estimated_longitude: float
    strongest_observation_latitude: Optional[float] = None
    strongest_observation_longitude: Optional[float] = None
    spread_radius_m: Optional[float] = None
    last_seen_phone_timestamp: Optional[int] = None
    last_seen_phone_time: Optional[str] = None
    points: List[WifiObservationOut] = Field(default_factory=list)


class WifiAggregateCollectionOut(BaseModel):
    total_networks: int
    total_observations: int
    center_latitude: Optional[float] = None
    center_longitude: Optional[float] = None
    networks: List[WifiAggregateOut] = Field(default_factory=list)
