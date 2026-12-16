"""SI computes the four-cell policy once. Dispatch never reads trial results."""
from si.bridge import HERE,sha,read_json,root
from si.core import Session
from wave_inversion import linked,items,check
from experiments.batch import runner as old
from experiments.batch import selector as batch
from experiments.revalue import selector as full
from .seal import PLAN,OUT

SOURCE = HERE/"examples/route.si"
TRAIN = old.OUT/"measurements.json"
PIN = "36f558be416227e3b8fdaf44b0ab1b075899a689ea9f3e8575acea6ec0852057"
ENGINES = {"full":full,"batch":batch}


def cell(pool,left):
    return 2*int(left<=1)+int(len(pool)<=3)


def learn():
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"Plan changed")
    check(sha(TRAIN)==PLAN["training"] and sha(SOURCE)==PLAN["source"],"Training drift")
    counts = [[0,0] for _ in range(4)]
    for (name,args),row in zip(old.inputs(),read_json(TRAIN),strict=True):
        lines,pool,cur,free,left = args
        ctx = dict(lines=lines,pool=pool,cur=cur,free=free,left=left)
        check(name==row["name"] and root("a11-input",ctx)==row["result"][2]["contextRoot"],"Training order")
        times = row["ns"]
        counts[cell(pool,left)][int(sum(times["batch"])<=sum(times["full"]))] += 1
    s = Session()
    image = s.adopt(s.build(SOURCE.read_text(encoding="utf8")))
    votes = linked([["cell",linked(["vote"]*f),linked(["vote"]*b)] for f,b in counts])
    receipt = s.run([votes],"policy")
    routes = list(items(receipt["value"]))
    check(routes==["full" if f>b else "batch" for f,b in counts],"SI policy drift")
    return dict(routes=routes,counts=counts,image=image["imageRoot"],fuel=receipt["primitiveFuel"])


def route(policy,pool,left):
    return policy["routes"][cell(pool,left)]


def resume(sessions,policy,snap,key,extra):
    ctx = snap["context"]
    label = route(policy,ctx["pool"],ctx["left"])
    return ENGINES[label].advance(sessions[label],snap,extra,key)
