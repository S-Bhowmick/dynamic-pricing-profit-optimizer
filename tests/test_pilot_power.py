import unittest

from pricing.pilot_power import plan_sample_size


class PilotPowerTests(unittest.TestCase):
    def test_half_sd_effect_matches_reference_and_is_minimal(self):
        at_target = plan_sample_size(effect=50, store_sd=100, available_stores=128)
        below_target = plan_sample_size(effect=50, store_sd=100, available_stores=126)
        self.assertEqual(at_target.analysed_per_arm, 64)
        self.assertGreaterEqual(at_target.estimated_power, .80)
        self.assertLess(below_target.estimated_power, .80)

    def test_attrition_rounds_recruitment_up_and_retained_stores_down(self):
        sizing = plan_sample_size(effect=50, store_sd=100, available_stores=143, attrition=.10)
        self.assertEqual(sizing.recruit_per_arm, 72)
        self.assertLess(sizing.estimated_power, .80)
        self.assertIsNone(plan_sample_size(
            effect=50, store_sd=100, available_stores=6, attrition=.10,
        ).estimated_power)

    def test_small_effect_exceeds_store_limit(self):
        sizing = plan_sample_size(effect=5, store_sd=100, available_stores=200)
        self.assertIsNone(sizing.analysed_per_arm)
        self.assertIsNone(sizing.recruit_per_arm)
        self.assertLess(sizing.estimated_power, .80)

    def test_invalid_standard_deviation(self):
        with self.assertRaisesRegex(ValueError, "standard deviation"):
            plan_sample_size(effect=50, store_sd=0, available_stores=10)


if __name__ == "__main__":
    unittest.main()
