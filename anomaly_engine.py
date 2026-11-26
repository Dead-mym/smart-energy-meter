"""Adaptive Rolling-Window Statistical Anomaly Engine.

Computes constant-time sliding-window mean, variance, standard deviation, and
Z-score over a 24-sample deque with baseline contamination protection for
critical spikes (Z > 3.0). Also tracks a static 800W reference threshold to
benchmark false-positive reduction.
"""

from collections import deque
import numpy as np


class RollingAnomalyDetector:
    def __init__(
        self,
        window_size: int = 24,
        warmup_samples: int = 6,
        warning_z: float = 2.0,
        critical_z: float = 3.0,
        static_cutoff_w: float = 800.0,
        eps: float = 1e-6,
    ):
        self.window_size = window_size
        self.warmup_samples = warmup_samples
        self.warning_z = warning_z
        self.critical_z = critical_z
        self.static_cutoff_w = static_cutoff_w
        self.eps = eps
        self.window = deque(maxlen=window_size)

    def reset(self) -> None:
        self.window.clear()

    def evaluate(self, power_w: float) -> dict:
        static_alert = power_w > self.static_cutoff_w

        if len(self.window) < self.warmup_samples:
            self.window.append(float(power_w))
            mu = float(np.mean(self.window))
            var = float(np.var(self.window))
            sigma = float(np.sqrt(var))
            return {
                "mean_w": round(mu, 2),
                "variance_w2": round(var, 2),
                "std_w": round(sigma, 2),
                "z_score": 0.0,
                "alert_status": "WARMING UP",
                "baseline_protected": False,
                "static_800w_alert": static_alert,
                "window_fill": len(self.window),
            }

        mu = float(np.mean(self.window))
        var = float(np.var(self.window))
        sigma = float(np.sqrt(var))
        z_score = (float(power_w) - mu) / (sigma + self.eps)

        if z_score > self.critical_z:
            status = "CRITICAL FAULT"
            # Baseline contamination guard: reject critical spikes from active deque
            baseline_protected = True
        elif z_score > self.warning_z:
            status = "WARNING"
            self.window.append(float(power_w))
            baseline_protected = False
        else:
            status = "NORMAL"
            self.window.append(float(power_w))
            baseline_protected = False

        return {
            "mean_w": round(mu, 2),
            "variance_w2": round(var, 2),
            "std_w": round(sigma, 2),
            "z_score": round(float(z_score), 2),
            "alert_status": status,
            "baseline_protected": baseline_protected,
            "static_800w_alert": static_alert,
            "window_fill": len(self.window),
        }
