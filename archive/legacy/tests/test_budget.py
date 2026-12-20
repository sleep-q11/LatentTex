import itertools
import random
import unittest
from pathlib import Path

from src.budget import Option, solve


class BudgetTest(unittest.TestCase):
    def test_frozen_experiment(self):
        from scripts.report_budget import summarize
        from viewer.allocate import read
        folder = Path(__file__).resolve().parents[1]/'research/2k/measurements'
        plans,assets,paired = summarize(folder)
        self.assertEqual((len(plans),len(assets),len(paired)),(13,468,7))
        for rows,source in ((plans,'summary'),(assets,'assets'),(paired,'paired')):
            for r,ref in zip(rows,read(folder/(source+'.csv')),strict=True):
                self.assertEqual(r.keys(),ref.keys())
                for k,value in r.items():
                    if isinstance(value,str):
                        self.assertEqual(value,ref[k])
                    else:
                        self.assertAlmostEqual(value,float(ref[k]))

    def test_exact_against_enumeration(self):
        rng = random.Random(2026)
        for _ in range(40):
            groups = [[Option(str(i),rng.randint(1,6),i==3,rng.random()*12)
                       for i in range(4)] for _ in range(4)]
            budget,limit = rng.randint(5,21),rng.randint(0,4)
            scores = [sum(r.score for r in picks) for picks in itertools.product(*groups)
                      if sum(r.kib for r in picks)<=budget and sum(r.neural for r in picks)<=limit]
            if not scores:
                with self.assertRaises(ValueError):
                    solve(groups,budget,limit)
                continue
            selected = solve(groups,budget,limit)
            self.assertAlmostEqual(sum(r.score for r in selected),max(scores))
            self.assertLessEqual(sum(r.kib for r in selected),budget)
            self.assertLessEqual(sum(r.neural for r in selected),limit)
            self.assertTrue(all(r in g for r,g in zip(selected,groups,strict=True)))

    def test_tie_and_invalid(self):
        a,b,c = Option('bc',4,False,1),Option('bc2',3,False,1),Option('qat',2,True,1)
        self.assertEqual(solve([[a,b,c]],4,1),[b])
        self.assertEqual(solve([[a,b,c]],2,1),[c])
        for bad in [[],[a,a],[Option('x',1,False,float('nan'))],[Option('x',0,False,1)]]:
            with self.assertRaises(ValueError):
                solve([bad],5,1)
