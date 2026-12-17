import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from at_postleitzahl_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for subject in ('Austria Postleitzahl', 'Austrian Postleitzahl', 'Austrian postal code'):
            self.assertEqual(claims('We validate ' + subject + '.'), (True, False))
            self.assertEqual(claims(subject + ' verification works.'), (True, False))
            self.assertEqual(claims('We do not check ' + subject + '.'), (False, True))
        self.assertEqual(claims('No Austrian postal code checking; verify Austrian Postleitzahl.'), (True, True))
        self.assertEqual(claims(prose('```python\nvalidate Austrian postal code\n```\n~~~\ncheck Austria Postleitzahl\n~~~')), (False, False))
        self.assertEqual(claims('We validate postal code.'), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.at.postleitzahl\nstdnum.at.postleitzahl.validate(x)',
                       'import stdnum.at.postleitzahl as p\np.is_valid(x)',
                       'from stdnum.at import postleitzahl as p\np.is_valid(x)',
                       'from stdnum.at.postleitzahl import validate as check\ncheck(x)',
                       'from custom import is_valid_postleitzahl\nis_valid_postleitzahl(x)',
                       'obj.check_postleitzahl(x)', 'verify_postleitzahl(x)',
                       'validate_at_postleitzahl(x)', 'validate_austrian_postleitzahl(x)',
                       'validate_austrian_postal_code(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.at.postleitzahl import validate\nvalidate = other\nvalidate(x)',
                       'from stdnum.at import postleitzahl\npostleitzahl: object = other\npostleitzahl.validate(x)',
                       'from stdnum.at.postleitzahl import validate as validate_postleitzahl\nvalidate_postleitzahl = other\nvalidate_postleitzahl(x)',
                       'def validate(x): pass\nvalidate(x)',
                       'import stdnum.de.postleitzahl\nstdnum.de.postleitzahl.validate(x)',
                       'from stdnum.de.postleitzahl import validate_postleitzahl\nvalidate_postleitzahl(x)',
                       'import stdnum.de.postleitzahl as p\np.check_postleitzahl(x)',
                       'from stdnum.at import uid as validate_postleitzahl\nvalidate_postleitzahl(x)',
                       'from stdnum.at import postleitzahl as p\np = other\np.check_postleitzahl(x)', 'broken !'):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Austrian Postleitzahl.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.at.postleitzahl import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'at_postleitzahl_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-at-postleitzahl-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate Austrian postal code.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.at.postleitzahl import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-at-postleitzahl-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run([sys.executable, '-m', 'at_postleitzahl_validation_claim_audit', 'audit', str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))

    def test_version(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
        result = subprocess.run([sys.executable, '-m', 'at_postleitzahl_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_postleitzahl(self):
        from stdnum.at import postleitzahl as p
        from stdnum.exceptions import InvalidFormat, InvalidLength, InvalidComponent
        for name in ('validate', 'is_valid', 'compact', 'clean', 'info'):
            self.assertTrue(callable(getattr(p, name)))
        for name in ('format', 'calc_check_digit', 'split', 'mask', 'checksum', 'get_type', 'region', 'city'):
            self.assertFalse(hasattr(p, name))
        for value, expected in ((v, v) for v in ('1010', '4020', '8010', '9020', '2700', '6850', '5090')):
            self.assertEqual(p.validate(value), expected)
            self.assertTrue(p.is_valid(value))
        for value in (' 1010 ', '１０１０'):
            self.assertEqual(p.compact(value), '1010')
            self.assertEqual(p.validate(value), '1010')
        for value in ('10 10', '1-010', '1.010', '1/010'):
            self.assertEqual(p.compact(value), value)
        for value, location, region in (('1010', 'Wien', 'Wien'), ('4020', 'Linz', 'Oberösterreich'), ('8010', 'Graz', 'Steiermark'), ('9020', 'Klagenfurt am Wörthersee', 'Kärnten'), ('5090', 'Lofer', 'Salzburg')):
            self.assertEqual(p.info(value), {'location': location, 'region': region})
        for value in ('9999', '0000', '101', 'abcd'):
            self.assertEqual(p.info(value), {})
        for exc, values in ((InvalidFormat, ('', 'abcd', '101A', '12A', '12345A', '1010 Wien', 'A-1010', 'AT-1010', '10 10', '1.010', '1-010', '1/010')),
                            (InvalidLength, ('101', '12', '10100', '123456')),
                            (InvalidComponent, ('1011', '1000', '0000', '9999', '0101', '4231'))):
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(exc):
                        p.validate(value)
                    self.assertFalse(p.is_valid(value))


if __name__ == '__main__':
    unittest.main()
