"""Five principal numerical checks, not field validation or ML evaluation."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import Scenario, calculate, compare, load_profile


class PrincipalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = load_profile(Path(__file__).resolve().parents[1] / 'config/pvdaq2107_candidate_v1.json')

    def run_case(self, irradiance=600, temperature=25, wind=1):
        return calculate(self.profile, Scenario(irradiance, temperature, wind), experimental=True)

    def test_zero_irradiance_and_units(self):
        result = self.run_case(0)
        self.assertEqual(result['ac_power_kw'], 0)
        self.assertEqual(result['dc_power_kw'], 0)
        self.assertEqual(result['estimated_cell_temperature_c'], 25)
        self.assertAlmostEqual(result['ac_limit_kw'], 662.4)

    def test_irradiance_and_air_temperature_effects(self):
        lower_light, higher_light = self.run_case(400), self.run_case(700)
        cooler, hotter = self.run_case(600, 20), self.run_case(600, 35)
        self.assertGreater(higher_light['ac_power_kw'], lower_light['ac_power_kw'])
        self.assertLess(hotter['ac_power_kw'], cooler['ac_power_kw'])
        self.assertGreater(cooler['estimated_cell_temperature_c'], 20)

    def test_inverter_clipping_and_power_balance(self):
        result = self.run_case(1400, -10, 10)
        self.assertTrue(result['inverter_clipped'])
        self.assertAlmostEqual(result['ac_power_kw'], result['ac_limit_kw'])
        self.assertLessEqual(result['ac_power_kw'], result['dc_after_losses_kw'])

    def test_comparison_sign_zero_reference_and_repeatability(self):
        a, b = Scenario(800, 25, 1), Scenario(600, 35, 1)
        first = compare(self.profile, a, b, experimental=True)
        self.assertEqual(first, compare(self.profile, a, b, experimental=True))
        self.assertAlmostEqual(first['delta_ac_kw'], first['scenario']['ac_power_kw'] - first['reference']['ac_power_kw'])
        self.assertLess(first['delta_ac_kw'], 0)
        self.assertIsNone(first['energy_kwh'])
        self.assertIsNone(compare(self.profile, Scenario(0, 25, 1), b, experimental=True)['delta_ac_percent'])

    def test_invalid_or_unsupported_inputs_and_explicit_experimental_mode(self):
        for value in (-1, math.nan, True):
            with self.subTest(poa=value), self.assertRaises(ValueError):
                Scenario(value, 25, 1)
        with self.assertRaises(ValueError):
            Scenario.from_dict({'poa_w_m2': 800, 'ambient_temperature_c': 25, 'wind_speed_m_s': 1, 'disabled_panel': True})
        with self.assertRaises(ValueError):
            calculate(self.profile, Scenario(800, 25, 1))


if __name__ == '__main__':
    unittest.main()
