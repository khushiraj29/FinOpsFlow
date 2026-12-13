import unittest

import pandas as pd

from src.metrics import (
    calculate_commitment_utilization,
    calculate_cost_per_resource_unit,
    calculate_daily_unit_economics,
    calculate_provider_allocation,
)


class MetricsTests(unittest.TestCase):
    def test_daily_unit_economics_separates_usage_and_handles_zero_orders(self):
        charges = pd.DataFrame(
            {
                "ChargePeriodStart": [
                    "2026-01-01T04:00:00Z",
                    "2026-01-01T12:00:00Z",
                    "2026-01-02T00:00:00Z",
                ],
                "ChargeCategory": ["Usage", "Tax", "Usage"],
                "EffectiveCost": [90.0, 10.0, 40.0],
            }
        )
        orders = pd.DataFrame(
            {"Date": ["2026-01-01", "2026-01-02"], "Orders": [50, 0]}
        )

        result = calculate_daily_unit_economics(charges, orders).set_index("Date")

        first_day = pd.Timestamp("2026-01-01", tz="UTC")
        second_day = pd.Timestamp("2026-01-02", tz="UTC")
        self.assertEqual(result.loc[first_day, "EffectiveCost"], 100.0)
        self.assertEqual(result.loc[first_day, "UsageEffectiveCost"], 90.0)
        self.assertEqual(result.loc[first_day, "CostPer1000Orders"], 2000.0)
        self.assertEqual(result.loc[first_day, "UsageCostPer1000Orders"], 1800.0)
        self.assertTrue(pd.isna(result.loc[second_day, "CostPer1000Orders"]))

    def test_resource_cost_filters_usage_category_and_scales_tokens(self):
        focus = pd.DataFrame(
            {
                "ChargeCategory": ["Usage", "Usage", "Tax"],
                "ServiceCategory": ["AI and Machine Learning"] * 3,
                "Unit": ["Tokens"] * 3,
                "EffectiveCost": [2.0, 1.0, 50.0],
                "ConsumedQuantity": [1_000_000, 500_000, 1_000_000],
            }
        )

        self.assertEqual(
            calculate_cost_per_resource_unit(
                focus, "AI and Machine Learning", "Tokens", quantity_scale=1_000_000
            ),
            2.0,
        )
        self.assertTrue(
            pd.isna(calculate_cost_per_resource_unit(focus, "Storage", "GB"))
        )

    def test_commitment_utilization_and_provider_shares(self):
        focus = pd.DataFrame(
            {
                "CommitmentDiscountId": ["sp-1", "sp-1", "sp-2", None],
                "CommitmentDiscountStatus": ["Used", "Unused", "Used", None],
                "ServiceProviderName": ["AWS", "AWS", "Azure", "GCP"],
                "EffectiveCost": [75.0, 25.0, 20.0, 5.0],
            }
        )

        utilization = calculate_commitment_utilization(focus).set_index(
            "CommitmentDiscountId"
        )
        allocation = calculate_provider_allocation(focus).set_index(
            "ServiceProviderName"
        )

        self.assertEqual(utilization.loc["sp-1", "UtilizationPercent"], 75.0)
        self.assertEqual(utilization.loc["sp-1", "WastePercent"], 25.0)
        self.assertEqual(utilization.loc["sp-2", "UtilizationPercent"], 100.0)
        self.assertAlmostEqual(allocation["SpendPercent"].sum(), 100.0)
        self.assertEqual(allocation.loc["AWS", "EffectiveCost"], 100.0)


if __name__ == "__main__":
    unittest.main()
