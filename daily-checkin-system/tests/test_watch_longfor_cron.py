import tempfile
import unittest
from datetime import date
from pathlib import Path

from scripts.watch_longfor_cron import log_has_today_run, state_has_today_run


class WatchLongforCronTest(unittest.TestCase):
    def test_state_has_today_run(self):
        today = date(2026, 4, 28)

        self.assertTrue(
            state_has_today_run({"last_run_at": "2026-04-28T09:10:00", "last_result": "already_signed"}, today)
        )
        self.assertFalse(state_has_today_run({"last_run_at": "2026-04-28T07:10:00", "last_result": "too_early"}, today))
        self.assertFalse(state_has_today_run({"last_run_at": "2026-04-27T09:10:00", "last_result": "signed"}, today))

    def test_log_has_today_run(self):
        today = date(2026, 4, 28)
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "checkin.log"
            log_path.write_text(
                "[2026-04-27 09:10:00 CST] longfor check-in start\n"
                "[2026-04-28 09:10:00 CST] longfor check-in start\n",
                encoding="utf-8",
            )

            self.assertTrue(log_has_today_run(log_path, today))
            self.assertFalse(log_has_today_run(log_path, date(2026, 4, 29)))


if __name__ == "__main__":
    unittest.main()
