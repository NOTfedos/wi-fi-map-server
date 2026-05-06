import json
from collections import Counter
from math import asin, cos, radians, sin, sqrt
from typing import Iterable, List, Tuple

from .models import WifiNetwork, WifiScanBatch
from .schemas import WifiAggregateCollectionOut, WifiAggregateOut, WifiObservationOut


EARTH_RADIUS_M = 6_371_000


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    lat1_rad = radians(lat1)
    lon1_rad = radians(lon1)
    lat2_rad = radians(lat2)
    lon2_rad = radians(lon2)

    delta_lat = lat2_rad - lat1_rad
    delta_lon = lon2_rad - lon1_rad

    arc = (
        sin(delta_lat / 2) ** 2
        + cos(lat1_rad) * cos(lat2_rad) * sin(delta_lon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * asin(sqrt(arc))


def signal_weight(rssi: int | None) -> float:
    if rssi is None:
        return 1.0
    return max(1.0, float(120 + rssi))


def location_weight(accuracy_m: float | None, max_accuracy_m: float | None) -> float:
    if accuracy_m is None:
        return 0.35
    bounded_accuracy = max(accuracy_m, 1.0)
    if max_accuracy_m is not None and bounded_accuracy > max_accuracy_m:
        return 0.0
    return 1.0 / bounded_accuracy


def _pick_most_common(counter: Counter[str]) -> str | None:
    if not counter:
        return None
    return counter.most_common(1)[0][0]


def _normalize_bssid(bssid: str | None) -> str | None:
    if not bssid:
        return None
    normalized = bssid.strip().upper()
    return normalized or None


def effective_rssi(network: WifiNetwork) -> int | None:
    if network.rssi is not None:
        return network.rssi

    if not network.raw_network_json:
        return None

    try:
        raw_network = json.loads(network.raw_network_json)
    except (TypeError, ValueError):
        return None

    raw_rssi = raw_network.get("rssi")
    if raw_rssi is None:
        raw_rssi = raw_network.get("rssi_dbm")

    try:
        return int(raw_rssi) if raw_rssi is not None else None
    except (TypeError, ValueError):
        return None


def aggregate_networks(
    rows: Iterable[Tuple[WifiNetwork, WifiScanBatch]],
    *,
    min_observations: int = 1,
    limit: int = 250,
    include_points: bool = True,
    max_accuracy_m: float | None = 200.0,
) -> WifiAggregateCollectionOut:
    grouped: dict[str, dict] = {}

    for network, batch in rows:
        if batch.latitude is None or batch.longitude is None:
            continue

        key = _normalize_bssid(network.bssid)
        if key is None:
            continue

        gps_weight = location_weight(batch.accuracy_m, max_accuracy_m)
        if gps_weight == 0:
            continue

        group = grouped.setdefault(
            key,
            {
                "ssid_counts": Counter(),
                "channel_counts": Counter(),
                "encryption_counts": Counter(),
                "points": [],
                "weighted_lat_sum": 0.0,
                "weighted_lon_sum": 0.0,
                "weight_sum": 0.0,
                "rssi_values": [],
                "batch_ids": set(),
                "last_seen_phone_timestamp": None,
                "last_seen_phone_time": None,
                "strongest_rssi": None,
                "strongest_latitude": None,
                "strongest_longitude": None,
            },
        )

        rssi = effective_rssi(network)

        if network.ssid:
            group["ssid_counts"][network.ssid] += 1
        if network.channel is not None:
            group["channel_counts"][str(network.channel)] += 1
        if network.encryption:
            group["encryption_counts"][network.encryption] += 1

        if rssi is not None:
            group["rssi_values"].append(rssi)

        if (
            group["strongest_rssi"] is None
            or (rssi is not None and rssi > group["strongest_rssi"])
        ):
            group["strongest_rssi"] = rssi
            group["strongest_latitude"] = batch.latitude
            group["strongest_longitude"] = batch.longitude

        if (
            group["last_seen_phone_timestamp"] is None
            or batch.phone_timestamp > group["last_seen_phone_timestamp"]
        ):
            group["last_seen_phone_timestamp"] = batch.phone_timestamp
            group["last_seen_phone_time"] = batch.phone_readable_time

        group["batch_ids"].add(batch.id)

        weight = signal_weight(rssi) * gps_weight
        group["weighted_lat_sum"] += batch.latitude * weight
        group["weighted_lon_sum"] += batch.longitude * weight
        group["weight_sum"] += weight

        if include_points:
            group["points"].append(
                WifiObservationOut(
                    batch_id=batch.id,
                    phone_timestamp=batch.phone_timestamp,
                    phone_readable_time=batch.phone_readable_time,
                    latitude=batch.latitude,
                    longitude=batch.longitude,
                    accuracy_m=batch.accuracy_m,
                    ssid=network.ssid,
                    bssid=key,
                    rssi=rssi,
                    channel=network.channel,
                    encryption=network.encryption,
                )
            )
        else:
            group["points"].append((batch.latitude, batch.longitude))

    aggregates: List[WifiAggregateOut] = []
    for bssid, group in grouped.items():
        observation_count = len(group["points"])
        if observation_count < min_observations or group["weight_sum"] == 0:
            continue

        estimated_latitude = group["weighted_lat_sum"] / group["weight_sum"]
        estimated_longitude = group["weighted_lon_sum"] / group["weight_sum"]

        if include_points:
            distances = [
                haversine_meters(
                    estimated_latitude,
                    estimated_longitude,
                    point.latitude,
                    point.longitude,
                )
                for point in group["points"]
            ]
            points = sorted(
                group["points"],
                key=lambda point: (
                    point.rssi if point.rssi is not None else -999,
                    point.phone_timestamp,
                ),
                reverse=True,
            )
        else:
            distances = [
                haversine_meters(
                    estimated_latitude,
                    estimated_longitude,
                    latitude,
                    longitude,
                )
                for latitude, longitude in group["points"]
            ]
            points = []

        rssi_values = group["rssi_values"]
        avg_rssi = (
            round(sum(rssi_values) / len(rssi_values), 2) if rssi_values else None
        )

        aggregates.append(
            WifiAggregateOut(
                bssid=bssid,
                ssid=_pick_most_common(group["ssid_counts"]),
                channel=(
                    int(_pick_most_common(group["channel_counts"]))
                    if group["channel_counts"]
                    else None
                ),
                encryption=_pick_most_common(group["encryption_counts"]),
                observation_count=observation_count,
                unique_batch_count=len(group["batch_ids"]),
                strongest_rssi=max(rssi_values) if rssi_values else None,
                weakest_rssi=min(rssi_values) if rssi_values else None,
                avg_rssi=avg_rssi,
                estimated_latitude=estimated_latitude,
                estimated_longitude=estimated_longitude,
                strongest_observation_latitude=group["strongest_latitude"],
                strongest_observation_longitude=group["strongest_longitude"],
                spread_radius_m=round(max(distances), 2) if distances else None,
                last_seen_phone_timestamp=group["last_seen_phone_timestamp"],
                last_seen_phone_time=group["last_seen_phone_time"],
                points=points,
            )
        )

    aggregates.sort(
        key=lambda network: (
            network.observation_count,
            network.strongest_rssi if network.strongest_rssi is not None else -999,
            network.last_seen_phone_timestamp
            if network.last_seen_phone_timestamp is not None
            else 0,
        ),
        reverse=True,
    )

    limited_aggregates = aggregates[:limit]
    if limited_aggregates:
        center_latitude = round(
            sum(network.estimated_latitude for network in limited_aggregates)
            / len(limited_aggregates),
            7,
        )
        center_longitude = round(
            sum(network.estimated_longitude for network in limited_aggregates)
            / len(limited_aggregates),
            7,
        )
    else:
        center_latitude = None
        center_longitude = None

    limited_observations = sum(
        network.observation_count for network in limited_aggregates
    )

    return WifiAggregateCollectionOut(
        total_networks=len(limited_aggregates),
        total_observations=limited_observations,
        center_latitude=center_latitude,
        center_longitude=center_longitude,
        networks=limited_aggregates,
    )
