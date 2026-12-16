"""Exécuter les tests des trois modèles solaires et du service IA local."""
from pathlib import Path
import unittest


if __name__=='__main__':
    root=Path(__file__).resolve().parent
    suite=unittest.TestSuite()
    for folder in (root/'anomaly/tests',root/'classification/tests',root/'forecast/tests',root/'tests'):
        suite.addTests(unittest.TestLoader().discover(str(folder)))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
