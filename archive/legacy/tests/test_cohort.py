import unittest
from scripts.cohort_data import groups, names
from scripts.report_cohort import aggregate, summarize, LIGHTS, METHODS


class CohortTests(unittest.TestCase):
    def setUp(self):
        self.partitions = {'brick':['trial']}
        self.rows = [dict(material='trial',seed=seed,light=a,method=m,psnr=30+METHODS.index(m))
                     for m in METHODS for a in LIGHTS
                     for seed in ([''] if m.startswith('bc') and m!='bcf' else ['42','43','44'])]

    def test_disjoint_assets(self):
        self.assertEqual(len(set(names())),24)
        self.assertEqual(len(groups()['pilot']),4)
        self.assertEqual(len(groups()['brick']),len(groups()['rust']))

    def test_asset_is_unit(self):
        x = aggregate(self.rows,self.partitions)
        stats = summarize(x,'example')
        self.assertEqual(stats['n'],1)
        self.assertEqual(stats['delta_wins'],1)
        self.assertEqual(stats['delta_low'],1.)
        self.assertEqual(stats['delta_high'],1.)

    def test_incomplete_and_duplicate(self):
        for rows in [self.rows[1:],self.rows+[self.rows[0]]]:
            with self.assertRaises(ValueError):
                aggregate(rows,self.partitions)
