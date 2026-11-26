# Smart Energy Meter & Adaptive Anomaly Monitor

A low-cost, single-phase (230V, 50 Hz) smart energy metering and statistical anomaly detection platform combining ESP32-WROOM-32 edge firmware with a Python analytics backend and interactive Streamlit dashboard.

## System Architecture

```
[ZMPT101B + SCT-013-030] ---> [ESP32-WROOM-32 Edge Node (2 kHz / 200 ms)]
                                         |  (Wi-Fi / MQTT JSON or 12-Bit ADC Virtual Twin)
                                         v
                    [Python Rolling Z-Score Engine (W = 24)]
                      - Normal (Z <= 2.0) -> Update Baseline
                      - Warning (2.0 < Z <= 3.0) -> Flag Drift
                      - Critical (Z > 3.0) -> Block from Window (Contamination Guard)
                                         |
                                         v
       [EMA Forecaster (alpha = 0.3) + Progressive Indian LT Tariff Engine]
                                         |
                                         v
             [Streamlit Live Dashboard + CSV Audit Logs (telemetry / anomalies)]
```

## Key Features

- **12-Bit ADC Virtual Twin (`adc_simulator.py`):** Emulates 400-sample, 2 kHz AC sampling over 10 full 50 Hz cycles around a 1.65V mid-rail DC bias (`2048` ADC counts) with live True-RMS voltage, current, active power, reactive power, and power factor reconstruction.
- **Cross-Room Self-Calibration (`anomaly_engine.py`):** Uses a 24-sample sliding window (`collections.deque`) with a stabilizer constant (`eps = 1e-6`) to adapt automatically from a ~240W hostel room to a ~4,200W computer lab without manual threshold retuning.
- **Baseline Contamination Protection:** Excludes critical fault spikes (`Z > 3.0`) from the active rolling window so sustained unauthorized loads (e.g., 1,500W heaters) never drift normal operating thresholds upward.
- **EMA Forecasting & Progressive Indian Tariff Billing (`billing_forecaster.py`):** Applies Exponential Moving Average smoothing (`alpha = 0.3`) and calculates FY 2026-27 LT progressive slab rates (`INR 5.67`, `6.45`, `7.05 / kWh`) plus a 15% peak Time-of-Day surcharge (`18:00 - 22:00 IST`).
- **Live Validation Suite (`tests/test_validation.py`):** Verifies TC-01 through TC-05 directly via CLI or inside the Streamlit UI.
- **ESP32 Edge Firmware & MQTT Bridge (`firmware/esp32_meter_node.ino`, `mqtt_bridge.py`):** Ready for hardware deployment with a local Eclipse Mosquitto broker.

## Project Structure

```
smart-energy-meter/
├── app.py                        # Multi-tab Streamlit dashboard
├── adc_simulator.py              # 12-bit ADC virtual twin & True-RMS DSP
├── anomaly_engine.py             # 24-sample rolling Z-score + contamination guard
├── billing_forecaster.py         # EMA forecaster & progressive Indian tariff slabs
├── storage.py                    # Flat CSV audit logger (telemetry + anomalies)
├── mqtt_bridge.py                # Optional live MQTT listener for ESP32 node
├── firmware/
│   └── esp32_meter_node.ino      # ESP32-WROOM-32 C++ sensing firmware
├── tests/
│   └── test_validation.py        # Automated test suite (TC-01 to TC-05)
├── .streamlit/
│   └── config.toml               # Dark mode dashboard configuration
├── requirements.txt
└── README.md
```

## Quick Start (Local)

```bash
git clone https://github.com/<your-username>/smart-energy-meter.git
cd smart-energy-meter
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

## Run the Automated Validation Suite

```bash
python tests/test_validation.py
```

## Deploy Live for Free (Streamlit Community Cloud)

1. Push this repository to a public GitHub repository.
2. Open [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
3. Click **New app**, pick your repository, set **Main file path** to `app.py`, and click **Deploy**.

## ESP32 Hardware Pinout

| Module | ESP32 Pin | Function |
| :--- | :--- | :--- |
| ZMPT101B Voltage Sensor | GPIO 34 | ADC1_CH6 (Wi-Fi Safe) |
| SCT-013-030 Current Clamp | GPIO 35 | ADC1_CH7 (1.65V Mid-Rail Bias) |
| 16x2 I2C LCD (`0x27`) | GPIO 21 / 22 | I2C SDA / SCL |
