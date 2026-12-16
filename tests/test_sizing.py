import unittest
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path

from experiments.sizing.replay import verify_cuts,aggregate,OUT,inputs,MODES
from experiments.sizing.selector import compile_table,cuts,measure,batch,old,prepare
from experiments.batch.resume import restore
from si.bridge import read_json,write_json,root
from rl.wire import Rejected


class Sizing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table,_ = compile_table()
        cls.s = old.planner(batch)

    def test_shape_controls_admission(self):
        small = [((i,),) for i in range(1,65)]
        large = [((i,)*33,) for i in range(1,65)]
        self.assertEqual(cuts("auto",small,self.table),[64])
        self.assertEqual(cuts("auto",large,self.table),[32,64])
        mixed = small[:63]+large[:1]+small[:1]
        self.assertEqual(cuts("auto",mixed,self.table),[63,65])
        self.assertEqual(cuts("auto",[],self.table),[])
        with self.assertRaises(Rejected):
            verify_cuts("auto",mixed,[64,65])
        with self.assertRaises(Rejected):
            cuts("auto",[((1,)*577,)],self.table)

    def test_all_boundaries(self):
        changed = 0
        for _,args in inputs():
            opts = list(dict.fromkeys(prepare(*args)[2]))
            boundaries = {m:cuts(m,opts,self.table) for m in MODES}
            for m,ends in boundaries.items():
                verify_cuts(m,opts,ends)
            changed += boundaries["fixed32"]!=boundaries["auto"]
        self.assertGreater(changed,0)

    def test_every_resume_step(self):
        saved = {n:read_json(OUT/f"saved{n}.json") for n in (1,8)}
        final = {n:read_json(OUT/f"resumed{n}.json") for n in saved}
        self.assertTrue(saved[1])
        for key,snap in saved[1].items():
            c = snap["context"]
            args = tuple(c[k] for k in ("lines","pool","cur","free","left"))
            states = {m:measure(m,self.s,self.table,args)[3] for m in MODES}
            for i in range(49):
                state = states["auto"]
                for other in states.values():
                    # Each additional floors invocation has its own fuel charge.
                    for field in ("decision","history","jobs","actions","rows","partitions"):
                        self.assertEqual(state[field],other[field],(key,i,field))
                if i in saved and key in saved[i]:
                    self.assertEqual(state,saved[i][key])
                if i==48 or state["decision"][3] is None:
                    break
                states = {m:batch.advance(self.s,x,1,key) for m,x in states.items()}
            for n in saved:
                if key in saved[n]:
                    self.assertEqual(state,final[n][key])

    def test_reject_changed_checkpoint(self):
        saved = read_json(OUT/"saved1.json")
        bad = deepcopy(saved)
        bad[next(iter(bad))]["jobs"].clear()
        with TemporaryDirectory() as folder:
            path = Path(folder)/"bad.json"
            write_json(path,bad)
            with self.assertRaisesRegex(Rejected,"digest"):
                restore(path,root("a13-bundle",saved),47)

    def test_time_includes_scheduling(self):
        workers = [read_json(OUT/f"worker{i}.json") for i in range(3)]
        for m in MODES:
            metrics = aggregate(workers,m)
            self.assertEqual(metrics["totalNs"],sum(metrics["phaseNs"].values()))
            self.assertEqual(metrics["samples"],1224)
            self.assertGreater(metrics["phaseNs"]["schedule"],0)
