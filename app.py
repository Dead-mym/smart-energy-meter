"""Smart Energy Meter & Statistical Anomaly Monitor (Streamlit Web Application).

Full-stack interactive prototype implementing:
- 12-Bit ADC Virtual Twin (2 kHz / 400-sample True-RMS engine)
- 24-Sample Rolling Z-Score Anomaly Detection with Baseline Contamination Guard
- Adaptive Z-Score vs. Static 800W Cutoff Comparison
- EMA Next-Hour Demand Forecasting & Progressive Indian LT Tariff Slabs (+15% ToD)
- Live Test Case Verification Suite (TC-01 through TC-05) and CSV Audit Logging
"""

import io
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

from adc_simulator import simulate_cycle
from anomaly_engine import RollingAnomalyDetector
from billing_forecaster import BillingForecaster
from storage import CSVAuditLogger
from tests.test_validation import run_all_test_cases

st.set_page_config(
    page_title="Smart Energy Meter Monitor",
    page_icon="⚡",
    layout="wide",
)


def init_state(window_size: int = 24, ema_alpha: float = 0.3) -> None:
    st.session_state.detector = RollingAnomalyDetector(window_size=window_size)
    st.session_state.forecaster = BillingForecaster(alpha=ema_alpha)
    st.session_state.logger = CSVAuditLogger(log_dir="logs")
    st.session_state.history = []
    st.session_state.latest_waveforms = None
    st.session_state.sim_hour = 16
    st.session_state.drift_counter = 0


if "detector" not in st.session_state:
    st.session_state.room = "Hostel Room (~240W)"
    init_state()

# Header
st.title("Smart Energy Meter & Adaptive Anomaly Monitor")
st.caption(
    "230V / 50Hz Single-Phase Telemetry  |  12-Bit ADC Virtual Twin  |  "
    "24-Sample Rolling Z-Score Engine  |  Progressive Indian LT Tariff Billing"
)

# Sidebar Controls
with st.sidebar:
    st.header("1. Environment Profile")
    room_choice = st.selectbox(
        "Deployment Room",
        ["Hostel Room (~240W)", "Computer Lab (~4,200W)", "Custom Bench Load"],
    )

    custom_power = None
    custom_pf = 0.95
    if room_choice == "Custom Bench Load":
        custom_power = st.slider("Bench Load Power (W)", 50, 5000, 1000, step=50)
        custom_pf = st.slider("Power Factor (cos phi)", 0.60, 1.00, 0.95, step=0.01)

    if room_choice != st.session_state.room:
        st.session_state.room = room_choice
        init_state()

    st.divider()
    st.header("2. Fault & Grid Injections")
    inject_drift = st.checkbox("Gradual Motor Drift (2.0 < Z <= 3.0)")
    inject_heater = st.checkbox("1,500W Unauthorized Heater Spike (Z > 3.0)")
    voltage_sag = st.checkbox("Simulate Mains Voltage Sag (~205V)")

    st.divider()
    st.header("3. Time-of-Day & Engine Tuning")
    sim_hour = st.slider("Simulated Clock Hour (IST)", 0, 23, int(st.session_state.sim_hour))
    st.session_state.sim_hour = sim_hour
    auto_peak = BillingForecaster.is_peak_hour(sim_hour)
    peak_hour = st.checkbox(
        "Apply 18:00-22:00 IST Peak Surcharge (+15%)",
        value=auto_peak,
    )
    interval_hours = st.selectbox(
        "Simulated Time per Cycle (for Billing)",
        options=[0.25, 0.5, 1.0],
        format_func=lambda x: f"{int(x * 60)} min / cycle",
        index=0,
    )
    persist_csv = st.checkbox("Write Records to Local CSV Logs", value=True)

    st.divider()
    st.header("4. Simulation Runner")
    c_run1, c_run2 = st.columns(2)
    step_1 = c_run1.button("Step +1 Cycle", use_container_width=True)
    step_15 = c_run2.button("Run +15 Cycles", use_container_width=True)
    stress_24 = st.button("Run 24-Cycle Warmup + Check", use_container_width=True)

    if st.button("Reset Meter & Clear Logs", type="secondary", use_container_width=True):
        init_state()
        st.session_state.logger.clear_logs()
        st.rerun()


def execute_cycles(count: int) -> None:
    for _ in range(count):
        if inject_drift:
            st.session_state.drift_counter += 1
        else:
            st.session_state.drift_counter = 0

        reading = simulate_cycle(
            room_type=st.session_state.room,
            inject_heater=inject_heater,
            inject_drift=inject_drift,
            voltage_sag=voltage_sag,
            drift_step=st.session_state.drift_counter,
            custom_power_w=custom_power,
            custom_pf=custom_pf,
        )
        waveforms = reading.pop("waveforms")
        st.session_state.latest_waveforms = waveforms

        anomaly = st.session_state.detector.evaluate(reading["active_power_w"])
        billing = st.session_state.forecaster.update(
            reading["active_power_w"],
            interval_hours=interval_hours,
            peak_hour=peak_hour,
        )
        row = {
            "cycle": len(st.session_state.history) + 1,
            **reading,
            **anomaly,
            **billing,
        }
        st.session_state.history.append(row)
        if persist_csv:
            st.session_state.logger.log_record(row)


# Auto-seed 8 clean baseline cycles on first load so charts and Z-scores are immediately live
if len(st.session_state.history) == 0:
    execute_cycles(8)
elif stress_24:
    execute_cycles(24)
elif step_15:
    execute_cycles(15)
elif step_1:
    execute_cycles(1)

df = pd.DataFrame(st.session_state.history)
latest = st.session_state.history[-1]

# Top Alert Banner
if latest["alert_status"] == "CRITICAL FAULT":
    st.error(
        f"**CRITICAL FAULT (Z = {latest['z_score']})** — Active load **{latest['active_power_w']} W** "
        f"exceeded $3.0\sigma$ above rolling baseline (**{latest['mean_w']} W**). "
        f"**Baseline Contamination Guard Active:** spike excluded from 24-sample window."
    )
elif latest["alert_status"] == "WARNING":
    st.warning(
        f"**WARNING (Z = {latest['z_score']})** — Gradual load drift detected: "
        f"**{latest['active_power_w']} W** vs. baseline **{latest['mean_w']} W**."
    )
elif latest["alert_status"] == "WARMING UP":
    st.info(
        f"**WARMING UP** — Populating initial rolling window "
        f"({latest['window_fill']}/6 minimum cycles completed)."
    )
else:
    st.success(
        f"**NORMAL OPERATION** — Rolling baseline stable at **{latest['mean_w']} W** "
        f"($\sigma$ = {latest['std_w']} W) | EMA Next-Hour Forecast: **{latest['ema_forecast_w']} W**."
    )

# Primary KPI Row
m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Voltage (V_rms)", f"{latest['v_rms']:.2f} V", "Sag Alert" if latest["v_rms"] < 215 else "230V Nominal")
m2.metric("Current (I_rms)", f"{latest['i_rms']:.3f} A", f"PF {latest['pf']:.3f}")
m3.metric("Active Power", f"{latest['active_power_w']:.1f} W", f"Baseline {latest['mean_w']:.1f} W")
m4.metric("Rolling Z-Score", f"{latest['z_score']:.2f}", latest["alert_status"])
m5.metric(
    "Running Bill",
    f"INR {latest['cumulative_cost_inr']:.2f}",
    f"{latest['total_kwh']:.3f} kWh {'(+15% Peak)' if latest['peak_surcharge_applied'] else ''}",
)

# Tabs matching all project milestones
tab_live, tab_scope, tab_billing, tab_tests, tab_logs = st.tabs(
    [
        "Live Telemetry & Anomaly Engine",
        "12-Bit ADC Oscilloscope",
        "EMA Forecast & Tariff Billing",
        "Validation Suite (TC-01 to TC-05)",
        "Audit Logs & CSV Export",
    ]
)

with tab_live:
    col_left, col_right = st.columns([2, 1])

    with col_left:
        st.subheader("Active Power vs. Rolling Baseline & EMA Forecast")
        chart_power = df.set_index("cycle")[["active_power_w", "mean_w", "ema_forecast_w"]].rename(
            columns={
                "active_power_w": "Measured Power (W)",
                "mean_w": "Rolling Baseline (W)",
                "ema_forecast_w": "EMA Forecast (W)",
            }
        )
        st.line_chart(chart_power, height=320)

    with col_right:
        st.subheader("Adaptive vs. Static 800W Cutoff")
        total_eval = max(len(df), 1)
        adaptive_crit = int((df["alert_status"] == "CRITICAL FAULT").sum())
        adaptive_warn = int((df["alert_status"] == "WARNING").sum())
        static_hits = int(df["static_800w_alert"].sum())
        protected_hits = int(df["baseline_protected"].sum())

        comp_df = pd.DataFrame(
            {
                "Metric": [
                    "Cycles Evaluated",
                    "Adaptive Critical Faults (Z > 3.0)",
                    "Adaptive Warnings (2.0 < Z <= 3.0)",
                    "Baseline Guard Activations",
                    "Static 800W Cutoff Triggers",
                ],
                "Count": [total_eval, adaptive_crit, adaptive_warn, protected_hits, static_hits],
            }
        )
        st.dataframe(comp_df, hide_index=True, use_container_width=True)
        st.caption(
            "In a 4,200W computer lab, a fixed 800W cutoff triggers continuously on normal loads, "
            "while the 24-sample rolling Z-score self-calibrates without manual retuning."
        )

    st.subheader("Rolling Z-Score Trajectory")
    z_df = df.set_index("cycle")[["z_score"]].copy()
    z_df["Warning Threshold (2.0)"] = 2.0
    z_df["Critical Threshold (3.0)"] = 3.0
    st.line_chart(z_df, height=240)

with tab_scope:
    st.subheader("2 kHz AC Waveform Capture (10 Cycles / 200 ms Window)")
    wf = st.session_state.latest_waveforms
    if wf is not None:
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 5.5), sharex=True)
        fig.patch.set_facecolor("#0e1117")

        for ax in (ax1, ax2):
            ax.set_facecolor("#161b22")
            ax.tick_params(colors="#c9d1d9")
            ax.grid(True, linestyle="--", alpha=0.25, color="#8b949e")
            for spine in ax.spines.values():
                spine.set_color("#30363d")

        # Show first 60 ms (3 complete 50 Hz cycles) for crisp visual inspection
        mask = wf["t_ms"] <= 60.0
        ax1.plot(wf["t_ms"][mask], wf["v_ac"][mask], color="#22d3ee", linewidth=1.6, label="ZMPT101B Voltage (V)")
        ax1.set_ylabel("Voltage (V)", color="#22d3ee")
        ax1.set_title("Reconstructed True-RMS AC Signals (First 3 Cycles of 200 ms Capture)", color="#e6edf3")
        ax1.legend(loc="upper right", facecolor="#0e1117", edgecolor="#30363d", labelcolor="#e6edf3")

        ax1_twin = ax1.twinx()
        ax1_twin.plot(wf["t_ms"][mask], wf["i_ac"][mask], color="#f59e0b", linewidth=1.6, label="SCT-013-030 Current (A)")
        ax1_twin.set_ylabel("Current (A)", color="#f59e0b")
        ax1_twin.tick_params(colors="#f59e0b")

        ax2.step(wf["t_ms"][mask], wf["v_adc"][mask], color="#38bdf8", linewidth=1.2, label="GPIO 34 ADC (0-4095)")
        ax2.step(wf["t_ms"][mask], wf["i_adc"][mask], color="#fb923c", linewidth=1.2, label="GPIO 35 ADC (0-4095)")
        ax2.axhline(2048, color="#8b949e", linestyle=":", linewidth=1.0, label="1.65V Mid-Rail Bias (2048)")
        ax2.set_xlabel("Time (ms)", color="#c9d1d9")
        ax2.set_ylabel("12-Bit ADC Count", color="#c9d1d9")
        ax2.set_ylim(0, 4096)
        ax2.legend(loc="upper right", facecolor="#0e1117", edgecolor="#30363d", labelcolor="#e6edf3")

        plt.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

        p1, p2, p3 = st.columns(3)
        p1.metric("Active Power (P)", f"{latest['active_power_w']:.2f} W")
        p2.metric("Apparent Power (S)", f"{latest['apparent_power_va']:.2f} VA")
        p3.metric("Reactive Power (Q)", f"{latest['reactive_power_var']:.2f} VAR")

with tab_billing:
    st.subheader("Progressive Indian LT Tariff Breakdown (FY 2026-27 Reference)")
    b_col1, b_col2 = st.columns([3, 2])

    with b_col1:
        slab_df = pd.DataFrame(st.session_state.forecaster.get_slab_breakdown())
        st.dataframe(slab_df, hide_index=True, use_container_width=True)

    with b_col2:
        st.metric("Current Active Tariff Tier", latest["active_slab"])
        st.metric("Peak ToD Energy (18:00-22:00 IST)", f"{latest['peak_kwh']:.4f} kWh")
        st.metric("Peak Surcharge Accrued (+15%)", f"INR {latest['cumulative_surcharge_inr']:.2f}")
        potential_savings = round(latest["cumulative_surcharge_inr"] * 0.98, 2)
        st.caption(
            f"Shifting discretionary loads out of the 18:00-22:00 IST window saves up to "
            f"**INR {potential_savings:.2f}** in avoidable peak surcharges in this session."
        )

    if sim_hour == 17:
        st.warning(
            f"**Pre-Peak Demand Advisory (17:00 IST):** EMA next-hour load forecast is "
            f"**{latest['ema_forecast_w']:.1f} W**. Consider deferring high-wattage loads before 18:00 IST."
        )

with tab_tests:
    st.subheader("Automated Test Suite Verification (TC-01 to TC-05)")
    st.write(
        "Run the five system test cases live against the 12-bit ADC virtual twin, "
        "rolling Z-score engine, baseline contamination guard, and progressive tariff calculator."
    )
    if st.button("Run Validation Suite Now", type="primary"):
        suite_results = run_all_test_cases()
        st.session_state.last_suite_results = suite_results

    if "last_suite_results" in st.session_state:
        res_df = pd.DataFrame(st.session_state.last_suite_results)
        st.dataframe(res_df, hide_index=True, use_container_width=True)
        passed = sum(1 for r in st.session_state.last_suite_results if r["Result"] == "PASS")
        st.success(f"Validation Complete: {passed}/{len(st.session_state.last_suite_results)} test cases passed.")

with tab_logs:
    st.subheader("Telemetry & Anomaly Audit Tables")
    display_cols = [
        "cycle",
        "timestamp",
        "v_rms",
        "i_rms",
        "pf",
        "active_power_w",
        "mean_w",
        "ema_forecast_w",
        "z_score",
        "alert_status",
        "baseline_protected",
        "cumulative_cost_inr",
    ]
    st.dataframe(df[display_cols].iloc[::-1], hide_index=True, use_container_width=True)

    anomalies_df = df[df["alert_status"].isin(["WARNING", "CRITICAL FAULT"])]
    st.subheader(f"Isolated Anomaly Events ({len(anomalies_df)})")
    if len(anomalies_df) > 0:
        st.dataframe(anomalies_df[display_cols].iloc[::-1], hide_index=True, use_container_width=True)
    else:
        st.info("No WARNING or CRITICAL FAULT events logged in this session yet.")

    dl1, dl2 = st.columns(2)
    dl1.download_button(
        "Download telemetry_log.csv",
        data=df[display_cols].to_csv(index=False).encode("utf-8"),
        file_name="telemetry_log.csv",
        mime="text/csv",
        use_container_width=True,
    )
    dl2.download_button(
        "Download anomalies.csv",
        data=anomalies_df[display_cols].to_csv(index=False).encode("utf-8"),
        file_name="anomalies.csv",
        mime="text/csv",
        use_container_width=True,
    )
