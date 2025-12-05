#!/usr/bin/env python3
import json
import os
import random
import time
import ssl
from typing import Dict, List

from dotenv import load_dotenv
import paho.mqtt.client as mqtt
from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS
import certifi

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

def getenv(name: str, default: str = "") -> str:
    val = os.getenv(name)
    return val if val is not None and val.strip() != "" else default

AWS_IOT_ENDPOINT = getenv("AWS_IOT_ENDPOINT")
AWS_IOT_PORT = int(getenv("AWS_IOT_PORT", "8883"))
AWS_IOT_CLIENT_ID = getenv("AWS_IOT_CLIENT_ID", f"edge-gateway-{int(time.time())}")

DEFAULT_CERTS_DIR = os.path.join(BASE_DIR, "certs")

AWS_IOT_CA_PATH = getenv(
    "AWS_IOT_CA_PATH",
    os.path.join(DEFAULT_CERTS_DIR, "AmazonRootCA1.pem"),
)
AWS_IOT_CERT_PATH = getenv(
    "AWS_IOT_CERT_PATH",
    os.path.join(DEFAULT_CERTS_DIR, "device-certificate.pem.crt"),
)
AWS_IOT_KEY_PATH = getenv(
    "AWS_IOT_KEY_PATH",
    os.path.join(DEFAULT_CERTS_DIR, "private.pem.key"),
)

for path, label in [
    (AWS_IOT_CA_PATH, "AWS_IOT_CA_PATH"),
    (AWS_IOT_CERT_PATH, "AWS_IOT_CERT_PATH"),
    (AWS_IOT_KEY_PATH, "AWS_IOT_KEY_PATH"),
]:
    if not os.path.isfile(path):
        raise FileNotFoundError(f"{label} file not found at: {path}")

TOPIC_TELEMETRY = getenv("TOPIC_TELEMETRY", "shu/edge/telemetry")
TOPIC_SHADOW_DELTA = getenv(
    "TOPIC_SHADOW_DELTA",
    "$aws/things/edge-gateway-01/shadow/update/delta",
)
TOPIC_SHADOW_UPDATE = getenv(
    "TOPIC_SHADOW_UPDATE",
    "$aws/things/edge-gateway-01/shadow/update",
)

INFLUX_LOCAL_URL = getenv("INFLUX_LOCAL_URL", "http://localhost:8086")
INFLUX_LOCAL_TOKEN = getenv("INFLUX_LOCAL_TOKEN", "local-edge-token")
INFLUX_LOCAL_ORG = getenv("INFLUX_LOCAL_ORG", "edge-org")
INFLUX_LOCAL_BUCKET = getenv("INFLUX_LOCAL_BUCKET", "edge-bucket")

INFLUX_CLOUD_URL = getenv("INFLUX_CLOUD_URL")
INFLUX_CLOUD_TOKEN = getenv("INFLUX_CLOUD_TOKEN")
INFLUX_CLOUD_ORG = getenv("INFLUX_CLOUD_ORG")
INFLUX_CLOUD_BUCKET = getenv("INFLUX_CLOUD_BUCKET", "cloud-bucket")

BACKFILL_BATCH_SIZE = int(getenv("BACKFILL_BATCH_SIZE", "200"))
CLOUD_QUEUE_FILE = os.path.join(BASE_DIR, "cloud_queue.jsonl")

config = {
    "thresholds": {
        "temperature_high": 35.0,
        "power_high": 1200.0,
    },
    "mode": "auto", 
}


def read_sensors() -> Dict:
    """Simulate temperature, humidity, and power readings."""
    return {
        "temperature": round(random.uniform(25, 45), 2),
        "humidity": round(random.uniform(20, 60), 2),
        "power": round(random.uniform(100, 1600), 2),
    }


def edge_logic(s: Dict, cfg: Dict) -> Dict:
    """Decide actuator states based on sensor values and config."""
    if cfg.get("mode") != "auto":
        return {"fan": False, "cut_power": False}

    return {
        "fan": s["temperature"] > cfg["thresholds"]["temperature_high"],
        "cut_power": s["power"] > cfg["thresholds"]["power_high"],
    }


local_client = InfluxDBClient(
    url=INFLUX_LOCAL_URL,
    token=INFLUX_LOCAL_TOKEN,
    org=INFLUX_LOCAL_ORG,
)
local_write = local_client.write_api(write_options=SYNCHRONOUS)


def write_local_influx(sensors: Dict, logic: Dict, ts: float) -> None:
    p = (
        Point("edge_metrics")
        .field("temperature", sensors["temperature"])
        .field("humidity", sensors["humidity"])
        .field("power", sensors["power"])
        .field("fan", int(logic["fan"]))
        .field("cut_power", int(logic["cut_power"]))
        .time(int(ts * 1e9))
    )
    local_write.write(
        bucket=INFLUX_LOCAL_BUCKET,
        org=INFLUX_LOCAL_ORG,
        record=p,
    )


cloud_client = None
cloud_write = None

if INFLUX_CLOUD_URL and INFLUX_CLOUD_TOKEN and INFLUX_CLOUD_ORG:
    cloud_client = InfluxDBClient(
        url=INFLUX_CLOUD_URL,
        token=INFLUX_CLOUD_TOKEN,
        org=INFLUX_CLOUD_ORG,
        ssl_ca_cert=certifi.where(), 
    )
    cloud_write = cloud_client.write_api(write_options=SYNCHRONOUS)


def enqueue_for_cloud(payload: Dict) -> None:
    with open(CLOUD_QUEUE_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(payload) + "\n")


def read_cloud_queue_batch(limit: int) -> List[Dict]:
    if not os.path.exists(CLOUD_QUEUE_FILE):
        return []
    batch: List[Dict] = []
    with open(CLOUD_QUEUE_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            batch.append(json.loads(line))
            if len(batch) >= limit:
                break
    return batch


def truncate_queue(consumed: int) -> None:
    if not os.path.exists(CLOUD_QUEUE_FILE) or consumed <= 0:
        return
    with open(CLOUD_QUEUE_FILE, "r", encoding="utf-8") as f:
        lines = f.readlines()
    remaining = lines[consumed:]
    with open(CLOUD_QUEUE_FILE, "w", encoding="utf-8") as f:
        f.writelines(remaining)


def backfill_to_cloud() -> None:
    """Send queued records to InfluxDB Cloud."""
    if cloud_write is None:
        return

    batch = read_cloud_queue_batch(BACKFILL_BATCH_SIZE)
    if not batch:
        return

    points = []
    for item in batch:
        s = item["sensors"]
        l = item["logic"]
        ts = item["ts"]
        p = (
            Point("edge_metrics")
            .field("temperature", s["temperature"])
            .field("humidity", s["humidity"])
            .field("power", s["power"])
            .field("fan", int(l["fan"]))
            .field("cut_power", int(l["cut_power"]))
            .time(int(ts * 1e9))
        )
        points.append(p)

    try:
        cloud_write.write(
            bucket=INFLUX_CLOUD_BUCKET,
            org=INFLUX_CLOUD_ORG,
            record=points,
        )
        print(f"[BACKFILL] Synced {len(points)} points to InfluxDB Cloud")
        truncate_queue(len(points))
    except Exception as e:
        print("[BACKFILL] Error:", repr(e))


mqtt_client = mqtt.Client(client_id=AWS_IOT_CLIENT_ID, clean_session=True)

mqtt_client.tls_set(
    ca_certs=AWS_IOT_CA_PATH,
    certfile=AWS_IOT_CERT_PATH,
    keyfile=AWS_IOT_KEY_PATH,
    tls_version=ssl.PROTOCOL_TLSv1_2,
)


def on_connect(client, userdata, flags, rc):
    print(f"[MQTT] Connected with result code {rc}")
    client.subscribe(TOPIC_SHADOW_DELTA, qos=1)
    print(f"[MQTT] Subscribed to: {TOPIC_SHADOW_DELTA}")


def on_message(client, userdata, msg):
    global config
    try:
        payload = msg.payload.decode()
        print("[MQTT] Shadow delta:", payload)
        body = json.loads(payload)
        desired = body.get("state", {})

        if "thresholds" in desired:
            config["thresholds"].update(desired["thresholds"])
        if "mode" in desired:
            config["mode"] = desired["mode"]

        reported = {"state": {"reported": config}}
        client.publish(TOPIC_SHADOW_UPDATE, json.dumps(reported), qos=1)
        print("[MQTT] Reported new config to shadow")
    except Exception as e:
        print("[MQTT] Error processing delta:", e)


def on_disconnect(client, userdata, rc):
    print(f"[MQTT] Disconnected (rc={rc})")


mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message
mqtt_client.on_disconnect = on_disconnect


def connect_mqtt() -> bool:
    try:
        print(f"[MQTT] Connecting to {AWS_IOT_ENDPOINT}:{AWS_IOT_PORT} as {AWS_IOT_CLIENT_ID}")
        mqtt_client.connect(AWS_IOT_ENDPOINT, port=AWS_IOT_PORT, keepalive=60)
        mqtt_client.loop_start()
        return True
    except Exception as e:
        print("[MQTT] Connect failed:", e)
        return False

if __name__ == "__main__":
    print("Starting advanced edge gateway...")
    mqtt_connected = connect_mqtt()

    while True:
        ts = time.time()
        sensors = read_sensors()
        logic = edge_logic(sensors, config)

        try:
            write_local_influx(sensors, logic, ts)
        except Exception as e:
            print("[LOCAL INFLUX] Error:", e)

        payload = {
            "sensors": sensors,
            "logic": logic,
            "config": config,
            "ts": ts,
        }
        print("[EDGE]", payload)

        if mqtt_connected:
            try:
                mqtt_client.publish(TOPIC_TELEMETRY, json.dumps(payload), qos=1)
                print("[MQTT] Published telemetry")
                enqueue_for_cloud(payload)
            except Exception as e:
                print("[MQTT] Publish failed → queue:", e)
                enqueue_for_cloud(payload)
        else:
            enqueue_for_cloud(payload)
        try:
            backfill_to_cloud()
        except Exception as e:
            print("[BACKFILL] Error (outer):", repr(e))

        time.sleep(5)
