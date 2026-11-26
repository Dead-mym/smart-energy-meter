"""Automated Validation Suite (TC-01 through TC-05).

Verifies True-RMS accuracy, cross-room self-calibration, gradual vs sudden
anomaly isolation, baseline contamination protection, and Indian slab billing.
"""

import os
import sys
import numpy as np

# Ensure parent project directory is importable when run directly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from adc_simulator import simulate_cycle
from anomaly_engine import RollingAnomalyDetector
from billing_forecaster import BillingForecaster


def run_all_test_cases() -> list[dict]:
    results = []

    # TC-01: True-RMS Metering Accuracy (Resistive 100W, 1000W & Reactive Fan)
    bench_loads = [
        ("100W Bulb", 100.0, 1.00),
        ("1000W Kettle", 1000.0, 1.00),
        ("75W Fan (Inductive)", 75.0, 0.85),
    ]
    pct_errors = []
    for idx, (_, watts, pf) in enumerate(bench_loads):
        reading = simulate_cycle(custom_power_w=watts, custom_pf=pf, noise_level=0.5, seed=100 + idx)
        err = abs(reading["active_power_w"] - watts) / watts * 100.0
        pct_errors.append(err)
    mean_err = float(np.mean(pct_errors))
    results.append(
        {
            "Test ID": "TC-01",
            "Test Case": "True-RMS Metering Accuracy",
            "Expected": "Mean error <= 2.0%",
            "Measured": f"{mean_err:.2f}% mean error",
            "Result": "PASS" if mean_err <= 2.0 else "FAIL",
        }
    )

    # TC-02: Cross-Room Baseline Adaptation (Hostel ~240W vs Lab ~4200W)
    hostel_det = RollingAnomalyDetector(window_size=24)
    lab_det = RollingAnomalyDetector(window_size=24)
    adaptive_fp = 0
    static_lab_fp = 0
    for step in range(48):
        r_h = simulate_cycle("Hostel Room (~240W)", noise_level=0.7, seed=200 + step)
        res_h = hostel_det.evaluate(r_h["active_power_w"])
        r_l = simulate_cycle("Computer Lab (~4,200W)", noise_level=0.7, seed=300 + step)
        res_l = lab_det.evaluate(r_l["active_power_w"])
        if step >= 10:
            if res_h["alert_status"] == "CRITICAL FAULT" or res_l["alert_status"] == "CRITICAL FAULT":
                adaptive_fp += 1
            if res_l["static_800w_alert"]:
                static_lab_fp += 1
    results.append(
        {
            "Test ID": "TC-02",
            "Test Case": "Cross-Room Baseline Adaptation",
            "Expected": "0 critical false positives in Hostel & Lab",
            "Measured": f"Adaptive FP: {adaptive_fp} | Static 800W Lab FP: {static_lab_fp}/38",
            "Result": "PASS" if adaptive_fp == 0 else "FAIL",
        }
    )

    # TC-03: Gradual Degradation (Warning) vs Sudden 1500W Heater Spike (Critical)
    det3 = RollingAnomalyDetector(window_size=24)
    for step in range(24):
        r = simulate_cycle("Hostel Room (~240W)", noise_level=0.8, seed=400 + step)
        det3.evaluate(r["active_power_w"])
    drift_res = det3.evaluate(det3.evaluate(240.0)["mean_w"] + 2.5 * max(float(np.std(det3.window)), 1.0))
    spike_reading = simulate_cycle("Hostel Room (~240W)", inject_heater=True, seed=499)
    spike_res = det3.evaluate(spike_reading["active_power_w"])
    tc3_pass = drift_res["alert_status"] == "WARNING" and spike_res["alert_status"] == "CRITICAL FAULT"
    results.append(
        {
            "Test ID": "TC-03",
            "Test Case": "Gradual Drift vs Sudden Heater Fault",
            "Expected": "WARNING on drift, CRITICAL FAULT on 1500W spike",
            "Measured": f"Drift={drift_res['alert_status']} (Z={drift_res['z_score']}), Spike={spike_res['alert_status']} (Z={spike_res['z_score']})",
            "Result": "PASS" if tc3_pass else "FAIL",
        }
    )

    # TC-04: Baseline Contamination Protection (15 consecutive 1500W heater cycles)
    det4 = RollingAnomalyDetector(window_size=24)
    for step in range(24):
        r = simulate_cycle("Hostel Room (~240W)", noise_level=0.8, seed=500 + step)
        det4.evaluate(r["active_power_w"])
    baseline_before = float(np.mean(det4.window))
    all_protected = True
    for step in range(15):
        r = simulate_cycle("Hostel Room (~240W)", inject_heater=True, seed=600 + step)
        out = det4.evaluate(r["active_power_w"])
        if not out["baseline_protected"] or out["alert_status"] != "CRITICAL FAULT":
            all_protected = False
    baseline_after = float(np.mean(det4.window))
    drift_delta = abs(baseline_after - baseline_before)
    results.append(
        {
            "Test ID": "TC-04",
            "Test Case": "Baseline Contamination Protection",
            "Expected": "Mean locked over 15 fault cycles (0.0W drift)",
            "Measured": f"Before={baseline_before:.1f}W, After={baseline_after:.1f}W (Delta={drift_delta:.2f}W)",
            "Result": "PASS" if (all_protected and drift_delta < 1e-6) else "FAIL",
        }
    )

    # TC-05: Peak-Hour Progressive Slab Billing Accuracy
    bf = BillingForecaster(alpha=0.3)
    # 60 kWh off-peak (50 @ 5.67 + 10 @ 6.45 = 283.50 + 64.50 = 348.00)
    bf.update(power_w=60000.0, interval_hours=1.0, peak_hour=False)
    # 10 kWh during 18:00-22:00 IST peak (10 @ 6.45 * 1.15 = 74.175)
    out_bill = bf.update(power_w=10000.0, interval_hours=1.0, peak_hour=True)
    expected_cost = round(50 * 5.67 + 10 * 6.45 + 10 * 6.45 * 1.15, 2)
    actual_cost = out_bill["cumulative_cost_inr"]
    results.append(
        {
            "Test ID": "TC-05",
            "Test Case": "Peak-Hour Slab Billing Accuracy",
            "Expected": f"Exact match: INR {expected_cost:.2f}",
            "Measured": f"INR {actual_cost:.2f}",
            "Result": "PASS" if abs(actual_cost - expected_cost) < 0.01 else "FAIL",
        }
    )

    return results


if __name__ == "__main__":
    suite_results = run_all_test_cases()
    print("\n=== Smart Energy Meter Validation Suite ===")
    for row in suite_results:
        print(f"[{row['Result']}] {row['Test ID']} - {row['Test Case']}: {row['Measured']}")
    failed = [r for r in suite_results if r["Result"] != "PASS"]
    sys.exit(1 if failed else 0)
