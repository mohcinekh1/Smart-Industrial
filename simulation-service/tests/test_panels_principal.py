"""Four essential checks for the pedagogical circuit, not field validation."""
import json
import sys
import unittest
from pathlib import Path

import numpy as np
import pvlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import Scenario
from panel_engine import load_panel_profile, calculate, compare_panels, diode_parameters


class PrincipalPanelChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile, cls.row = load_panel_profile()
        cls.weather = Scenario(800, 25, 1)

    def compare(self, shade=None, amount=0, disconnect=None, weather=None):
        return compare_panels(self.profile, self.row, weather or self.weather, shade, amount, disconnect, experimental=True)

    def test_healthy_array_agrees_with_independent_single_module_mpp(self):
        value = self.compare()
        self.assertEqual(value['reference'], value['scenario'])
        out = value['reference']
        params = diode_parameters(800, out['panels'][0]['estimated_cell_temperature_c'], self.row)
        expected = float(pvlib.pvsystem.singlediode(*params)['p_mp']) * 9 / 1000
        self.assertAlmostEqual(out['dc_power_kw'], expected, delta=1e-8)
        self.assertLess(out['ac_power_kw'], expected)

    def test_shading_changes_only_affected_string_and_matches_global_grid_search(self):
        for attenuation in (50, 100):
            value = self.compare('P1', attenuation)
            a, b = value['reference'], value['scenario']
            self.assertGreater(b['ac_power_kw'], 0)
            self.assertLess(b['ac_power_kw'], a['ac_power_kw'])
            self.assertEqual(a['strings'][1:], b['strings'][1:])
            # Dense independent current sweep checks the chosen bypass branch's global maximum.
            currents = np.linspace(0, float(self.row['I_sc_ref']), 12001)
            voltages = np.zeros_like(currents)
            for panel in b['panels'][:3]:
                g = panel['effective_irradiance_w_m2']
                v = np.full_like(currents, -.5)
                if g > 0:
                    params = diode_parameters(g, panel['estimated_cell_temperature_c'], self.row)
                    threshold = float(pvlib.pvsystem.i_from_v(-.5, *params))
                    mask = currents < threshold
                    v[mask] = np.maximum(-.5, pvlib.pvsystem.v_from_i(currents[mask], *params))
                voltages += v
            expected = max(currents * voltages) / 1000
            self.assertAlmostEqual(b['strings'][0]['dc_power_kw'], expected, delta=1e-5)
            if attenuation == 100:
                self.assertTrue(b['panels'][0]['bypassed'])

    def test_disconnection_opens_string_combined_effect_and_night(self):
        value = self.compare(disconnect='P1')
        a, b = value['reference'], value['scenario']
        self.assertEqual(b['strings'][0]['status'], 'OPEN_CIRCUIT')
        self.assertEqual(b['strings'][0]['dc_power_kw'], 0)
        self.assertAlmostEqual(b['dc_power_kw'], a['dc_power_kw'] * 2 / 3, delta=1e-10)
        self.assertEqual(a['strings'][1:], b['strings'][1:])
        self.assertEqual(b['dc_power_kw'], self.compare('P1', 100, 'P1')['scenario']['dc_power_kw'])
        combined = self.compare('P4', 50, 'P1')['scenario']
        self.assertLess(combined['ac_power_kw'], b['ac_power_kw'])
        night = self.compare('P4', 100, 'P1', Scenario(0, 10, 1))
        self.assertEqual(night['scenario']['ac_power_kw'], 0)
        self.assertIsNone(night['delta_ac_percent'])

    def test_invalid_effects_rejected_and_profile_is_explicit(self):
        for shade, amount, disconnected in [('P10', 50, None), ('P1', 101, None), (None, 50, None), ('P1', float('nan'), None), ('P1', True, None), (None, 0, 'P0')]:
            with self.assertRaises(ValueError):
                self.compare(shade, amount, disconnected)
        self.assertEqual(self.profile.document['physical_scope'], 'PEDAGOGICAL_NINE_PANEL_ARRAY_NOT_PVDAQ')
        with self.assertRaises(ValueError):
            compare_panels(self.profile, self.row, self.weather, None, 0, None)


if __name__ == '__main__':
    unittest.main()
