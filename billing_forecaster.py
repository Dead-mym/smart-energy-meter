"""Exponential Moving Average (EMA) Forecaster & Progressive Indian Tariff Engine.

Implements next-hour load forecasting (alpha = 0.3) and progressive Indian LT
electricity slab billing (FY 2026-27 reference rates) with a 15% Time-of-Day
peak surcharge between 18:00 and 22:00 IST.
"""

SLAB_1_LIMIT = 50.0
SLAB_2_LIMIT = 150.0
SLAB_1_RATE = 5.67  # INR / kWh (0 - 50 units)
SLAB_2_RATE = 6.45  # INR / kWh (50 - 150 units)
SLAB_3_RATE = 7.05  # INR / kWh (> 150 units)
PEAK_SURCHARGE_RATE = 0.15


class BillingForecaster:
    def __init__(self, alpha: float = 0.3):
        self.alpha = alpha
        self.ema_w: float | None = None
        self.total_kwh: float = 0.0
        self.peak_kwh: float = 0.0
        self.offpeak_kwh: float = 0.0
        self.cumulative_cost_inr: float = 0.0
        self.cumulative_surcharge_inr: float = 0.0

    def reset(self) -> None:
        self.ema_w = None
        self.total_kwh = 0.0
        self.peak_kwh = 0.0
        self.offpeak_kwh = 0.0
        self.cumulative_cost_inr = 0.0
        self.cumulative_surcharge_inr = 0.0

    @staticmethod
    def is_peak_hour(hour_24: int) -> bool:
        return 18 <= int(hour_24) < 22

    @staticmethod
    def calculate_progressive_slab_cost(kwh: float) -> float:
        kwh = max(float(kwh), 0.0)
        if kwh <= SLAB_1_LIMIT:
            return kwh * SLAB_1_RATE
        if kwh <= SLAB_2_LIMIT:
            return (SLAB_1_LIMIT * SLAB_1_RATE) + (kwh - SLAB_1_LIMIT) * SLAB_2_RATE
        return (
            (SLAB_1_LIMIT * SLAB_1_RATE)
            + ((SLAB_2_LIMIT - SLAB_1_LIMIT) * SLAB_2_RATE)
            + (kwh - SLAB_2_LIMIT) * SLAB_3_RATE
        )

    def get_slab_breakdown(self) -> list[dict]:
        s1_units = min(self.total_kwh, SLAB_1_LIMIT)
        s2_units = min(max(self.total_kwh - SLAB_1_LIMIT, 0.0), SLAB_2_LIMIT - SLAB_1_LIMIT)
        s3_units = max(self.total_kwh - SLAB_2_LIMIT, 0.0)
        return [
            {
                "Slab": "0 - 50 kWh",
                "Rate (INR/kWh)": SLAB_1_RATE,
                "Units (kWh)": round(s1_units, 4),
                "Base Cost (INR)": round(s1_units * SLAB_1_RATE, 2),
            },
            {
                "Slab": "50 - 150 kWh",
                "Rate (INR/kWh)": SLAB_2_RATE,
                "Units (kWh)": round(s2_units, 4),
                "Base Cost (INR)": round(s2_units * SLAB_2_RATE, 2),
            },
            {
                "Slab": "> 150 kWh",
                "Rate (INR/kWh)": SLAB_3_RATE,
                "Units (kWh)": round(s3_units, 4),
                "Base Cost (INR)": round(s3_units * SLAB_3_RATE, 2),
            },
        ]

    def update(self, power_w: float, interval_hours: float = 0.25, peak_hour: bool = False) -> dict:
        power_w = max(float(power_w), 0.0)
        if self.ema_w is None:
            self.ema_w = power_w
        else:
            self.ema_w = self.alpha * power_w + (1.0 - self.alpha) * self.ema_w

        prev_base_cost = self.calculate_progressive_slab_cost(self.total_kwh)
        step_kwh = (power_w / 1000.0) * interval_hours
        self.total_kwh += step_kwh
        new_base_cost = self.calculate_progressive_slab_cost(self.total_kwh)

        step_base_cost = new_base_cost - prev_base_cost
        step_surcharge = step_base_cost * PEAK_SURCHARGE_RATE if peak_hour else 0.0

        if peak_hour:
            self.peak_kwh += step_kwh
        else:
            self.offpeak_kwh += step_kwh

        self.cumulative_surcharge_inr += step_surcharge
        self.cumulative_cost_inr = new_base_cost + self.cumulative_surcharge_inr

        # Active marginal rate for UI display
        if self.total_kwh <= SLAB_1_LIMIT:
            active_slab = "Slab 1 (INR 5.67/kWh)"
        elif self.total_kwh <= SLAB_2_LIMIT:
            active_slab = "Slab 2 (INR 6.45/kWh)"
        else:
            active_slab = "Slab 3 (INR 7.05/kWh)"

        return {
            "ema_forecast_w": round(self.ema_w, 2),
            "step_kwh": round(step_kwh, 5),
            "total_kwh": round(self.total_kwh, 4),
            "peak_kwh": round(self.peak_kwh, 4),
            "cumulative_surcharge_inr": round(self.cumulative_surcharge_inr, 2),
            "cumulative_cost_inr": round(self.cumulative_cost_inr, 2),
            "peak_surcharge_applied": peak_hour,
            "active_slab": active_slab,
        }
