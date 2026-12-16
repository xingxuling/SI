import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from si.bridge import read_json,write_json,root
from si.core import Session
from rl.wire import Rejected
from wave_inversion import items,linked
from experiments.routing.selector import OUT,SOURCE,ENGINES,learn,route,resume,old
from experiments.routing.resume import restore
from experiments.routing.replay import latency
from experiments.routing.runner import inputs


class Routing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = learn()
        cls.sessions = {k:old.planner(m) for k,m in ENGINES.items()}

    def test_si_votes_change_output_and_tie_is_batch(self):
        s = Session()
        s.adopt(s.build(SOURCE.read_text(encoding="utf8")))
        rows = linked([["cell",linked(["vote"]*a),linked(["vote"]*b)]
                       for a,b in [(0,0),(3,2),(1,2),(2,2)]])
        self.assertEqual(list(items(s.run([rows],"policy")["value"])),["batch","full","batch","batch"])

    def test_thresholds_and_small_context(self):
        for size,left,expected in [(3,2,"full"),(4,1,"full"),(4,2,"batch"),(2,0,"full")]:
            self.assertEqual(route(self.policy,range(size),left),expected)
        args = next(a for _,a in inputs() if len(a[1])<=3 and a[4]==5)
        engine = ENGINES["full"]
        s = self.sessions["full"]
        start = engine.begin(s,*args)
        key = start["contextRoot"]
        self.assertEqual(resume(self.sessions,self.policy,start,key,48),
                         engine.advance(s,start,48,key))

    def test_persisted_decisions_match_step_by_step(self):
        saved = read_json(OUT/"saved.json")
        completed = read_json(OUT/"resumed.json")
        self.assertTrue(saved)
        for key,snap in saved.items():
            states = {k:m.begin(self.sessions[k],**snap["context"]) for k,m in ENGINES.items()}
            selected = route(self.policy,snap["context"]["pool"],snap["context"]["left"])
            for i in range(49):
                for field in ("decision","jobs","actions","history","partitions"):
                    self.assertEqual(states["batch"][field],states["full"][field],(key,i,field))
                if i==8:
                    self.assertEqual(states[selected],snap)
                if i==48 or states[selected]["decision"][3] is None:
                    break
                states = {k:m.advance(self.sessions[k],states[k],1,key) for k,m in ENGINES.items()}
            self.assertEqual(states[selected],completed[key])

    def test_tamper_rejected(self):
        saved = read_json(OUT/"saved.json")
        key = next(iter(saved))
        bad = deepcopy(saved)
        bad[key]["context"]["left"] = 0
        with self.assertRaises(Rejected):
            resume(self.sessions,self.policy,bad[key],key,1)
        with TemporaryDirectory() as folder:
            path = Path(folder)/"changed.json"
            write_json(path,bad)
            with self.assertRaisesRegex(Rejected,"digest"):
                restore(path,root("a14-bundle",saved),40)

    def test_tail_nearest_rank(self):
        self.assertEqual(latency(range(100,0,-1)),dict(p50=50,p95=95,p99=99,p100=100))
        self.assertEqual(latency([3,2,1])["p99"],3)
