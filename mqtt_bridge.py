"""Optional Live MQTT Telemetry Bridge for ESP32-WROOM-32 Hardware.

Connects to an Eclipse Mosquitto broker, ingests JSON telemetry packets from
topic `campus/meter/telemetry`, evaluates rolling Z-score anomalies and
progressive Indian tariff charges, and writes audit CSV logs in real time.

Run:
    python mqtt_bridge.py --broker localhost --port 1883
"""

import argparse
from datetime import datetime
import json
import paho.mqtt.client as mqtt
from anomaly_engine import RollingAnomalyDetector
from billing_forecaster import BillingForecaster
from storage import CSVAuditLogger


def main():
    parser = argparse.ArgumentParser(description="ESP32 Smart Energy Meter MQTT Bridge")
    parser.add_argument("--broker", default="localhost", help="MQTT broker hostname or IP")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker port")
    parser.add_argument("--topic", default="campus/meter/telemetry", help="MQTT telemetry topic")
    args = parser.parse_args()

    detector = RollingAnomalyDetector(window_size=24)
    forecaster = BillingForecaster(alpha=0.3)
    logger = CSVAuditLogger(log_dir="logs")

    def on_connect(client, userdata, flags, reason_code, properties=None):
        print(f"[MQTT] Connected to {args.broker}:{args.port} (code={reason_code})")
        client.subscribe(args.topic)
        print(f"[MQTT] Subscribed to topic: {args.topic}")

    def on_message(client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
        except json.JSONDecodeError:
            print("[MQTT] Dropped malformed JSON payload")
            return

        power_w = float(payload.get("active_power_w", 0.0))
        now = datetime.now()
        peak_hour = BillingForecaster.is_peak_hour(now.hour)

        anomaly = detector.evaluate(power_w)
        billing = forecaster.update(power_w, interval_hours=0.2 / 3600.0, peak_hour=peak_hour)

        record = {
            "timestamp": now.strftime("%Y-%m-%d %H:%M:%S"),
            "v_rms": payload.get("v_rms", 0.0),
            "i_rms": payload.get("i_rms", 0.0),
            "pf": payload.get("pf", 0.0),
            "active_power_w": power_w,
            **anomaly,
            **billing,
        }
        logger.log_record(record)
        print(
            f"[{record['timestamp']}] P={power_w:.1f}W | Z={record['z_score']:.2f} "
            f"| Status={record['alert_status']} | Cost=INR {record['cumulative_cost_inr']:.2f}"
        )

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(args.broker, args.port, keepalive=60)
    client.loop_forever()


if __name__ == "__main__":
    main()
