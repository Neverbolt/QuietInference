"""UI smoke test using only simulated hardware; skip if no Tk display."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class DemoTests(unittest.TestCase):
    def test_dashboard_and_exports(self):
        try:
            import tkinter as tk
        except ImportError:
            self.skipTest("Tk not installed")
        from quietinference.hardware.agent import DemoAgent
        from quietinference.ui.app import App

        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("No Tk display")
        agent = DemoAgent()
        app = None
        try:
            app = App(root, agent, None, True)
            root.update()
            app.tick()
            app.manual.set("20")
            app.apply()
            self.assertEqual(agent.cap, 20)
            app.auto()
            self.assertEqual(app.mode, "Adaptive")
            app.lm.last_demo = 0
            app.start -= 15
            app.tick()
            self.assertTrue(app.hist)
            self.assertTrue(app.lm.events)
            app.draw_both()
            with tempfile.TemporaryDirectory() as directory:
                hardware = Path(directory) / "hardware.csv"
                metrics = Path(directory) / "metrics.csv"
                with patch("tkinter.filedialog.asksaveasfilename", return_value=str(hardware)):
                    app.export()
                with patch("tkinter.filedialog.asksaveasfilename", return_value=str(metrics)):
                    app.lm.export()
                self.assertIn("fan_1_rpm", hardware.read_text())
                self.assertIn("omlx_reported", metrics.read_text())
            app.pause()
            app.restore()
            self.assertEqual(agent.cap, agent.original)
        finally:
            if app is None:
                root.destroy()
            else:
                app.close()


if __name__ == "__main__":
    unittest.main()
