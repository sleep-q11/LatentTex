import io
import unittest
from contextlib import redirect_stdout

from scripts.audit_project import audit, timings


class AuditTests(unittest.TestCase):
    def test_versioned_results(self):
        with redirect_stdout(io.StringIO()):
            audit()

    def test_duplicate_frame_is_not_a_replacement(self):
        row = dict(mode='a', frame=0, trial=0, gpu_ms=1)
        with self.assertRaisesRegex(ValueError, 'frame IDs'):
            timings([row, row], 'mode', ['a'], 1, 2, {}, street=True)
