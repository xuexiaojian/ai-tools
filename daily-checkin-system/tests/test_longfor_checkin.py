import unittest

from scripts.longfor_checkin import is_signed, summarize_clock, summarize_page_info


class LongforCheckinTest(unittest.TestCase):
    def test_summarizes_signed_page_info(self):
        summary = summarize_page_info(
            """
            {
              "code": "0000",
              "data": {
                "current_date_time": "1777384710977",
                "day_received_rewards": [{"reward_num": 5}],
                "seven_days_signs": [
                  {"sign_year": 2026, "sign_month": 4, "sign_day": 28, "sign_status": 20}
                ]
              }
            }
            """
        )

        self.assertEqual("0000", summary.code)
        self.assertEqual(20, summary.sign_status)
        self.assertEqual(1, summary.received_reward_count)
        self.assertTrue(is_signed(summary))

    def test_summarizes_unsigned_page_info(self):
        summary = summarize_page_info(
            """
            {
              "code": "0000",
              "data": {
                "current_date_time": "1777471110977",
                "day_received_rewards": [],
                "seven_days_signs": [
                  {"sign_year": 2026, "sign_month": 4, "sign_day": 29, "sign_status": 10}
                ]
              }
            }
            """
        )

        self.assertEqual(10, summary.sign_status)
        self.assertEqual(0, summary.received_reward_count)
        self.assertFalse(is_signed(summary))

    def test_summarizes_clock_rewards(self):
        summary = summarize_clock(
            """
            {
              "code": "0000",
              "data": {
                "is_popup": 1,
                "reward_info": [{"reward_type": 20, "reward_num": 5.0, "sign_type": 10}]
              }
            }
            """
        )

        self.assertEqual("0000", summary.code)
        self.assertEqual(1, summary.is_popup)
        self.assertEqual(["type=20,num=5.0,sign_type=10"], summary.rewards)


if __name__ == "__main__":
    unittest.main()
