import unittest

import numpy as np

from scripts.godot_adaptive_pack import gate_table, MATERIALS, MODES
from scripts.godot_adaptive_report import trial_summary
from scripts.time_gates import predictor


class GodotResponses(unittest.TestCase):
    def test_shader_layout_and_signed_responses(self):
        rng = np.random.default_rng(14)
        q = rng.integers(0,256,(3,4,8),dtype='u1')
        values = dict(frames=np.array([0,20,80]), norm=np.stack([q.mean((0,1)),q.std((0,1))]).astype('f2'),
                      gates=rng.normal(size=(8,9)).astype('f2'),
                      table=rng.normal(size=(3,6,17)).astype('f2'))
        a,b = gate_table(values)
        params = np.frombuffer(a,'<f2').reshape(22,4).astype('f4')
        knots = np.frombuffer(b,dtype=[('t','<f4'),('v','<f2',(26,4))])
        np.testing.assert_array_equal(knots['t'],[0,.25,1])
        # Match the GPU's 2xvec4 dot products and signed spatial gates at t=35.
        z = (q-params[:2].ravel())/params[2:4].ravel()
        h = np.maximum(0,z@params[4:20].reshape(8,8).T+params[20:].ravel())
        w = np.array([0,.75,.25])@knots['v'].reshape(3,-1)
        x = np.concatenate([z,h],axis=2) @ w[:96].reshape(6,16).T + w[96:102]
        np.testing.assert_allclose(x,predictor(q,values)(35),atol=1e-5)

    def test_invalid_normalization(self):
        with self.assertRaises(ValueError):
            gate_table(dict(norm=np.zeros((2,8)), gates=np.zeros((8,9)),
                            frames=np.array([0,10]),table=np.zeros((2,6,17))))

    def test_first_pass_is_not_a_warm_measurement(self):
        runs = []
        for i in range(5):
            for k in MODES[i:]+MODES[:i]:
                runs.append(dict(mode=k,round=i,gpu=[100 if not i else .25],cpu=[.1],
                                 bytes=128,payload=96,load_ms=1,ready_ms=4,
                                 transcodes=[dict(material=m) for m in MATERIALS]
                                 if i==0 and k.startswith('base') else []))
        timing = dict(rounds=5,frames=1,runs=runs)
        data,_,raw = trial_summary(timing)
        self.assertEqual(data['results']['gate_hi']['gpu']['p95'],.25)
        self.assertEqual(len(raw),20)
        runs[0]['transcodes']=[]
        with self.assertRaises(ValueError):
            trial_summary(timing)
