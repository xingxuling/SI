"""A20 trusted, data-only SI decision artifacts. No pickle or executable host code."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import sys
from time import perf_counter_ns as clock

from si.bridge import HERE,Backend,canonical,root,sha,write_json
from rl.wire import MAX_JSON_BYTES
from experiments.first_rank.bench import setup
from experiments.reuse import deep
from experiments.reuse.deep import batch
from experiments.rankcache.rank import SOURCE as RANK
from experiments.sizing.selector import SOURCE as SIZING

FORMAT = "si.decision.a20.v1"
MAPS = ("prefer","keep","effective","disposition")


class Invalid(ValueError):
    pass


def dependencies():
    sources = [Path(__file__).resolve(),batch.BATCH,batch.LIVE,batch.RULE,batch.DEPTH,batch.SOURCE,
               batch.REL,batch.OLD,batch.ANCESTOR,batch.FILTER,deep.SOURCE,RANK,SIZING]
    sources.extend(HERE/name for name in (
        "examples/bootstrap.si","examples/construction-labels.json","si/core.py","si/bridge.py",
        "wave_inversion.py","experiments/first_rank/bench.py","experiments/first_rank/selector.py",
        "experiments/sizing/seal.py","experiments/sizing/selector.py","experiments/batch/selector.py",
        "experiments/batch/runner.py","experiments/rankcache/rank.py","experiments/rankcache/advance.py",
        "experiments/reuse/deep.py","experiments/workload/selector.py","experiments/horizon/selector.py",
        "four_equations.py","equation_cycle.py"))
    return {p.relative_to(HERE).as_posix():sha(p) for p in sources}


def abi():
    return [sys.implementation.name,*sys.version_info[:3],sys.platform]


class Executor:
    """Only execute a previously verified image, never adopt arbitrary new source."""
    def __init__(self,backend,image):
        self.current = image
        self.backend = backend
        self.counts = Counter()

    def run(self,args,entry,fuel=100000):
        self.counts[entry] += 1
        return self.backend.run(self.current["artifact"],entry,args,fuel)


def pack(env,policy):
    planner,evaluator,table,rank = env
    lookup = {k:[[list(pair),value] for pair,value in v.items()] if k in MAPS else v
              for k,v in rank.items()}
    return dict(format=FORMAT,abi=abi(),dependencies=dependencies(),pins=planner.backend.pins,
                policy=policy,planner=planner.current,evaluator=evaluator.current,table=table,rank=lookup)


def decode(path,trusted):
    # Read once. Never derive the trusted digest from the file being loaded.
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_JSON_BYTES+1)
    if len(raw)>MAX_JSON_BYTES or sha256(raw).hexdigest()!=trusted:
        raise Invalid("digest")
    data = json.loads(raw)
    if canonical(data)+b"\n"!=raw:
        raise Invalid("encoding")
    if data["format"]!=FORMAT or data["abi"]!=abi():
        raise Invalid("version")
    if data["dependencies"]!=dependencies():
        raise Invalid("dependencies")
    for key in ("planner","evaluator"):
        image = data[key]
        body = {k:v for k,v in image.items() if k!="imageRoot"}
        if image["backend"]!="RL-E13" or root("si-image",body)!=image["imageRoot"]:
            raise Invalid("image")
    policy = data["policy"]
    if root("a16-table",data["table"])!=policy["digest"] or data["rank"]["digest"]!=policy["rank"]["digest"]:
        raise Invalid("table")
    return data


def load(path,trusted):
    tick = clock()
    try:
        data = decode(path,trusted)
    except (OSError,ValueError,TypeError,KeyError,RecursionError) as exc:
        reason = "missing" if isinstance(exc,FileNotFoundError) else str(exc) if isinstance(exc,Invalid) else "malformed"
        checked = clock()
        env,policy,times = setup()
        return env,policy,dict(route="fallback",reason=reason,verify=checked-tick,**times)
    checked = clock()
    # Backend validates the original E13 evidence independently. Never bypass its failure.
    backend = Backend()
    if backend.pins!=data["pins"]:
        env,policy,times = setup()
        return env,policy,dict(route="fallback",reason="pins",verify=clock()-tick,**times)
    rank = data["rank"]
    for k in MAPS:
        rank[k] = {tuple(p):v for p,v in rank[k]}
    env = (Executor(backend,data["planner"]),Executor(backend,data["evaluator"]),data["table"],rank)
    return env,data["policy"],dict(route="direct",verify=checked-tick,load=clock()-checked)


def generate(path):
    tick = clock()
    before = dependencies()
    env,policy,stages = setup()
    built = clock()
    bundle = pack(env,policy)
    if before!=bundle["dependencies"]:
        raise Invalid("inputs changed during build")
    digest = sha256(canonical(bundle)+b"\n").hexdigest()
    write_json(path,bundle)
    saved = clock()
    restored,receipt,info = load(path,digest)
    if info["route"]!="direct" or receipt!=policy or restored[2:]!=env[2:] or any(
            a.current!=b.current for a,b in zip(restored[:2],env[:2])):
        raise Invalid("roundtrip")
    return dict(digest=digest,bytes=Path(path).stat().st_size,policy=policy,stages=stages,
                build=built-tick,save=saved-built,verifyAndLoad=clock()-saved)
