"""Lightweight Flat-CSV Audit Logger.

Persists processed telemetry to logs/telemetry_log.csv and isolates WARNING /
CRITICAL FAULT events into an append-only logs/anomalies.csv table without
blocking the real-time rolling-window calculation.
"""

import csv
import os

TELEMETRY_COLUMNS = [
    "timestamp",
    "v_rms",
    "i_rms",
    "pf",
    "active_power_w",
    "ema_forecast_w",
    "z_score",
    "alert_status",
    "cumulative_cost_inr",
]

ANOMALY_COLUMNS = [
    "timestamp",
    "active_power_w",
    "mean_w",
    "std_w",
    "z_score",
    "alert_status",
    "baseline_protected",
]


class CSVAuditLogger:
    def __init__(self, log_dir: str = "logs"):
        self.log_dir = log_dir
        os.makedirs(self.log_dir, exist_ok=True)
        self.telemetry_path = os.path.join(self.log_dir, "telemetry_log.csv")
        self.anomalies_path = os.path.join(self.log_dir, "anomalies.csv")
        self._ensure_headers()

    def _ensure_headers(self) -> None:
        if not os.path.exists(self.telemetry_path) or os.path.getsize(self.telemetry_path) == 0:
            with open(self.telemetry_path, "w", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=TELEMETRY_COLUMNS).writeheader()
        if not os.path.exists(self.anomalies_path) or os.path.getsize(self.anomalies_path) == 0:
            with open(self.anomalies_path, "w", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=ANOMALY_COLUMNS).writeheader()

    def clear_logs(self) -> None:
        for path, cols in [
            (self.telemetry_path, TELEMETRY_COLUMNS),
            (self.anomalies_path, ANOMALY_COLUMNS),
        ]:
            with open(path, "w", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=cols).writeheader()

    def log_record(self, record: dict) -> None:
        with open(self.telemetry_path, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=TELEMETRY_COLUMNS)
            writer.writerow({col: record.get(col, "") for col in TELEMETRY_COLUMNS})

        if record.get("alert_status") in ("WARNING", "CRITICAL FAULT"):
            with open(self.anomalies_path, "a", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=ANOMALY_COLUMNS)
                writer.writerow({col: record.get(col, "") for col in ANOMALY_COLUMNS})
