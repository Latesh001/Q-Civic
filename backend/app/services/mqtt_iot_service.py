"""IoT ESP32 / Ultrasonic Sensor / Load Cell / MQTT telemetry integration for Q-Waste."""
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from ..config import settings
from ..database import Session
from ..models import SensorTelemetry, WasteBin


def process_iot_telemetry(
    db: Session,
    bin_code: str,
    device_id: str,
    distance_cm: float,
    weight_kg: float,
    battery_pct: float = 95.0,
    bin_height_cm: float = 120.0,
) -> Optional[Dict[str, Any]]:
    """
    Converts ESP32 ultrasonic sensor distance + load cell weight reading into
    real-time waste bin fill level, status, and collection priority.
    """
    waste_bin = db.query(WasteBin).filter(WasteBin.bin_code == bin_code).first()
    if not waste_bin:
        return None

    fill_from_ultrasonic = max(0.0, min(100.0, ((bin_height_cm - distance_cm) / bin_height_cm) * 100.0))
    fill_from_weight = max(0.0, min(100.0, (weight_kg / max(1.0, waste_bin.capacity_kg)) * 100.0))
    fill_pct = round(0.65 * fill_from_ultrasonic + 0.35 * fill_from_weight, 2)

    waste_bin.fill_level_pct = fill_pct
    waste_bin.current_weight_kg = round(weight_kg, 2)
    waste_bin.iot_device_id = device_id
    waste_bin.status = "overflowing" if fill_pct >= 85.0 else "normal"

    # Priority boosted for sensitive nearby locations (schools, hospitals, markets, dense residential)
    site_bonus = 20.0 if waste_bin.near_sensitive_site in ("hospital", "school", "market") else (
        10.0 if waste_bin.near_sensitive_site == "dense_residential" else 0.0
    )
    waste_bin.collection_priority = round(min(100.0, fill_pct * 0.8 + site_bonus), 2)

    telemetry = SensorTelemetry(
        waste_bin_id=waste_bin.id,
        device_id=device_id,
        distance_cm=distance_cm,
        weight_kg=weight_kg,
        fill_level_pct=fill_pct,
        battery_pct=battery_pct,
        mqtt_topic=f"{settings.MQTT_TOPIC_PREFIX}/{bin_code}",
        recorded_at=datetime.now(timezone.utc),
    )
    db.add(telemetry)
    db.commit()
    db.refresh(waste_bin)

    return {
        "bin_code": waste_bin.bin_code,
        "device_id": device_id,
        "fill_level_pct": waste_bin.fill_level_pct,
        "current_weight_kg": waste_bin.current_weight_kg,
        "status": waste_bin.status,
        "collection_priority": waste_bin.collection_priority,
        "mqtt_topic": telemetry.mqtt_topic,
    }


def publish_mqtt_if_enabled(topic: str, payload: str) -> bool:
    if not settings.ENABLE_MQTT_CLIENT:
        return False
    try:
        import paho.mqtt.publish as publish  # type: ignore

        publish.single(topic, payload=payload, hostname=settings.MQTT_BROKER_HOST, port=settings.MQTT_BROKER_PORT)
        return True
    except Exception:
        return False
