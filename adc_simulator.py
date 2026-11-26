"""12-Bit ADC Virtual Twin and Edge DSP Simulator.

Emulates an ESP32-WROOM-32 sampling a ZMPT101B voltage sensor (GPIO 34) and
an SCT-013-030 30A/1V split-core current transformer (GPIO 35) at 2 kHz over
10 complete 50 Hz AC grid cycles (400 samples per 200 ms window).
"""

from datetime import datetime
import numpy as np

SAMPLES_PER_WINDOW = 400      # 2 kHz over 200 ms = 10 full 50 Hz cycles
WINDOW_DURATION_SEC = 0.2
GRID_FREQ_HZ = 50.0
ADC_MID_RAIL = 2048.0         # 1.65V DC bias on a 12-bit (0-4095) unipolar ADC
ADC_MAX_COUNT = 4095.0
V_FULL_SCALE_PEAK = 350.0     # Scaled peak voltage range for ZMPT101B
I_FULL_SCALE_PEAK = 30.0      # Scaled peak current range for SCT-013-030


def simulate_cycle(
    room_type: str = "Hostel Room (~240W)",
    inject_heater: bool = False,
    inject_drift: bool = False,
    voltage_sag: bool = False,
    drift_step: int = 0,
    custom_power_w: float | None = None,
    custom_pf: float = 0.95,
    noise_level: float = 1.0,
    seed: int | None = None,
) -> dict:
    """Simulate one 200 ms acquisition window and return True-RMS metrics + waveforms."""
    rng = np.random.default_rng(seed)
    t = np.linspace(0.0, WINDOW_DURATION_SEC, SAMPLES_PER_WINDOW, endpoint=False)

    if custom_power_w is not None:
        target_power = max(float(custom_power_w), 5.0)
        target_pf = float(np.clip(custom_pf, 0.5, 1.0))
    elif "Hostel" in room_type:
        target_power = 240.0 + rng.normal(0.0, 8.0 * noise_level)
        target_pf = 0.94
    else:
        target_power = 4200.0 + rng.normal(0.0, 85.0 * noise_level)
        target_pf = 0.91

    if inject_drift:
        # Gradual load rise calibrated to sit in the 2.0 < Z <= 3.0 warning band
        # for Hostel (~20-25W rise) or Lab (~200-230W rise)
        if custom_power_w is None and "Hostel" in room_type:
            target_power += min(18.0 + drift_step * 0.4, 24.0)
        elif custom_power_w is None:
            target_power += min(195.0 + drift_step * 4.0, 245.0)
        else:
            target_power += target_power * 0.12

    if inject_heater:
        target_power += 1500.0
        # Purely resistive heater brings overall power factor closer to unity
        target_pf = min(0.99, target_pf + 0.04)

    target_power = max(target_power, 1.0)
    nominal_v = 205.0 if voltage_sag else 230.0
    v_rms_true = nominal_v + rng.normal(0.0, 1.1 * noise_level)
    i_rms_true = target_power / (v_rms_true * target_pf)

    phase_rad = np.arccos(np.clip(target_pf, -1.0, 1.0))
    omega = 2.0 * np.pi * GRID_FREQ_HZ

    # Continuous AC waveforms shifted to 1.65V mid-rail (2048 ADC counts)
    v_wave_counts = ADC_MID_RAIL + (
        (v_rms_true * np.sqrt(2.0) / V_FULL_SCALE_PEAK) * ADC_MID_RAIL * np.sin(omega * t)
    )
    i_wave_counts = ADC_MID_RAIL + (
        (i_rms_true * np.sqrt(2.0) / I_FULL_SCALE_PEAK) * ADC_MID_RAIL * np.sin(omega * t - phase_rad)
    )

    # 12-bit ADC quantization + thermal/switching noise
    v_adc = np.clip(
        np.round(v_wave_counts + rng.normal(0.0, 1.8 * noise_level, SAMPLES_PER_WINDOW)),
        0.0,
        ADC_MAX_COUNT,
    )
    i_adc = np.clip(
        np.round(i_wave_counts + rng.normal(0.0, 1.8 * noise_level, SAMPLES_PER_WINDOW)),
        0.0,
        ADC_MAX_COUNT,
    )

    # Edge DSP: remove DC offset and compute True-RMS voltage, current, power, and PF
    v_ac = (v_adc - ADC_MID_RAIL) * (V_FULL_SCALE_PEAK / ADC_MID_RAIL)
    i_ac = (i_adc - ADC_MID_RAIL) * (I_FULL_SCALE_PEAK / ADC_MID_RAIL)

    v_rms = float(np.sqrt(np.mean(v_ac ** 2)))
    i_rms = float(np.sqrt(np.mean(i_ac ** 2)))
    active_power = float(np.mean(v_ac * i_ac))
    apparent_power = max(v_rms * i_rms, 1e-6)
    reactive_power = float(np.sqrt(max(apparent_power ** 2 - active_power ** 2, 0.0)))
    computed_pf = float(np.clip(active_power / apparent_power, 0.0, 1.0))

    return {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "v_rms": round(v_rms, 2),
        "i_rms": round(i_rms, 3),
        "pf": round(computed_pf, 3),
        "active_power_w": round(active_power, 2),
        "apparent_power_va": round(apparent_power, 2),
        "reactive_power_var": round(reactive_power, 2),
        "true_target_power_w": round(target_power, 2),
        "waveforms": {
            "t_ms": t * 1000.0,
            "v_ac": v_ac,
            "i_ac": i_ac,
            "v_adc": v_adc,
            "i_adc": i_adc,
        },
    }
