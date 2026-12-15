import json
import unittest

from scripts.holdout import PANEL, STUDY
from scripts.cohort_data import names
from scripts.report_holdout import read, summarize


class HoldoutTests(unittest.TestCase):
    def test_partitions_and_picks(self):
        panel = names(PANEL)
        self.assertEqual(len(panel), 12)
        self.assertFalse(set(panel) & set(names()))
        picks = json.loads((STUDY/'picks.json').read_text())
        self.assertEqual(set(picks),set(panel))
        self.assertEqual(set(picks.values()),{'qat4','bcf'})

    def test_equal_asset_weights(self):
        rows = [dict(shape=shape,qat4=30.,bcf=32.,prefit=v,auto=32.,oracle=32.)
                for shape in ('plane','sphere') for v in (30.,32.)]
        result = {(r['shape'],r['method']):r for r in summarize(rows)}
        self.assertEqual(result['plane','prefit']['optimal'],1)
        self.assertEqual(result['sphere','auto']['prefit_minus'],-1.)
        self.assertEqual(result['plane','qat4']['wins'],1)

    def test_frozen_measurements(self):
        path = STUDY/'measurements'
        picks = json.loads((STUDY/'picks.json').read_text())
        values = read(path/'selection.csv')
        self.assertEqual(len(values),24)
        for row in values:
            method = picks[row['material']]
            self.assertEqual(row[method],row['prefit'])
            self.assertEqual(row[row['preview']],row['auto'])
            self.assertEqual(float(row['regret']),max(float(row[k]) for k in ('bcf','qat4'))-float(row[method]))
        self.assertEqual(len(read(path/'sphere.csv')),96)
        self.assertEqual(len(read(path/'lights.csv')),384)
