"""Automated Streamlit AppTest suite for the Week 3 FinOpsFlow dashboard."""

from pathlib import Path
import unittest
from streamlit.testing.v1 import AppTest

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


class TestFinOpsFlowDashboard(unittest.TestCase):
    """Verify 4-tab Streamlit UI rendering, metrics, and interactive controls."""

    def test_dashboard_initial_render_four_tabs_and_kpis(self) -> None:
        at = AppTest.from_file(APP_PATH, default_timeout=60)
        at.run()

        self.assertFalse(at.exception, [e.value for e in at.exception])
        self.assertEqual(len(at.tabs), 4)
        self.assertEqual(len(at.metric), 13)
        self.assertEqual(
            [t.label for t in at.tabs],
            [
                "1. Executive Overview & Unit Economics",
                "2. Multi-Cloud & Allocation",
                "3. Anomaly & Waste Tracker",
                "4. Forecasting & Recommendations",
            ],
        )

    def test_z_score_slider_and_provider_filter_update_cleanly(self) -> None:
        at = AppTest.from_file(APP_PATH, default_timeout=60)
        at.run()
        self.assertFalse(at.exception)

        # Raise Z-score threshold to isolate critical onset spike
        at.slider[0].set_value(5.0).run()
        self.assertFalse(at.exception, [e.value for e in at.exception])

        # Filter sidebar provider multiselect to AWS only
        at.sidebar.multiselect[0].set_value(["AWS"]).run()
        self.assertFalse(at.exception, [e.value for e in at.exception])
        self.assertEqual(len(at.tabs), 4)

    def test_forecast_sliders_and_csv_export_buttons_render(self) -> None:
        at = AppTest.from_file(APP_PATH, default_timeout=60)
        at.run()
        self.assertFalse(at.exception, [e.value for e in at.exception])

        # Adjust holdout window (slider 1) and forward horizon (slider 2)
        at.slider[1].set_value(45).run()
        at.slider[2].set_value(21).run()
        self.assertFalse(at.exception, [e.value for e in at.exception])
        self.assertGreaterEqual(len(at.get("download_button")), 3)

    def test_team_sidebar_filter_updates_cleanly(self) -> None:
        at = AppTest.from_file(APP_PATH, default_timeout=60)
        at.run()
        self.assertFalse(at.exception, [e.value for e in at.exception])

        # Filter sidebar Teams multiselect (index 1) to ml-research
        at.sidebar.multiselect[1].set_value(["ml-research"]).run()
        self.assertFalse(at.exception, [e.value for e in at.exception])
        self.assertEqual(len(at.tabs), 4)


if __name__ == "__main__":
    unittest.main()
