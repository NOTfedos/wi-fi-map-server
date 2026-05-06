from sqlalchemy import (
    Column,
    Integer,
    Float,
    String,
    BigInteger,
    ForeignKey,
    Text
)
from sqlalchemy.orm import relationship

from .database import Base


class WifiScanBatch(Base):
    __tablename__ = "wifi_scan_batches"

    id = Column(Integer, primary_key=True, index=True)

    phone_timestamp = Column(BigInteger, nullable=False, index=True)
    phone_readable_time = Column(String(64), nullable=True)

    latitude = Column(Float, nullable=True, index=True)
    longitude = Column(Float, nullable=True, index=True)
    accuracy_m = Column(Float, nullable=True)
    altitude = Column(Float, nullable=True)
    speed = Column(Float, nullable=True)
    bearing = Column(Float, nullable=True)
    provider = Column(String(64), nullable=True)
    location_time = Column(BigInteger, nullable=True)

    location_error = Column(String(128), nullable=True)

    esp_type = Column(String(64), nullable=True, index=True)
    esp_status = Column(String(64), nullable=True)
    esp_device_name = Column(String(128), nullable=True)
    esp_scan_time = Column(BigInteger, nullable=True)

    raw_payload = Column(Text, nullable=False)

    networks = relationship(
        "WifiNetwork",
        back_populates="batch",
        cascade="all, delete-orphan"
    )


class WifiNetwork(Base):
    __tablename__ = "wifi_networks"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("wifi_scan_batches.id"), nullable=False, index=True)

    ssid = Column(String(256), nullable=True, index=True)
    bssid = Column(String(32), nullable=True, index=True)
    rssi = Column(Integer, nullable=True, index=True)
    channel = Column(Integer, nullable=True)
    encryption = Column(String(64), nullable=True)

    raw_network_json = Column(Text, nullable=False)

    batch = relationship("WifiScanBatch", back_populates="networks")