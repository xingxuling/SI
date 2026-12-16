"""A4 parent, generated child, cost control, exhaustive check and real rollback."""
from functools import cache

from experiments.online.provider import drive
from si.bridge import read_json, write_json, sha
from si.core import Session
from rl.e4_source import linked
from .learn import A3, PIN, check, generate, kind, project, residuals, training
from .seal import OUT, P, E


def sensor(bits, changed, j):
    v = 4-sum(int(x) for x,e in zip(bits,E) if j in e) if j<6 else int(bits[j-6])
    return "r"+str((v+1)%4 if changed==j else v)


def decide(mode, catalog, inspect, actions):
    pool, seen = catalog, {}
    while pool:
        if mode=="strict" or len(seen)<6:
            if len(seen)==21:
                break
            p = len(seen)
        else:
            rows = residuals(P,6,seen)
            options = tuple((j,*rows[a],*rows[b]) for j,(a,b) in enumerate(P) if j>=6 and j not in seen)
            p = inspect(options)
            if p=="accept":
                if mode!="parent":
                    pending = [item[0] for item in options]
                    selected = [j for j in pending if actions[kind(rows,P[j])]=="measure"]
                    for j in (pending[:len(selected)] if mode=="equal_cost" else selected):
                        seen[j] = yield j
                        pool = {k:s for k,s in pool.items() if s[j]==seen[j]}
                        if not pool:
                            return "unknown", None
                break
        if p in seen:
            return "error", "repeat"
        seen[p] = yield p
        pool = {k:s for k,s in pool.items() if s[p]==seen[p]}
    if not pool:
        return "unknown",None
    if len(pool)>1:
        return "ambiguous",sorted(pool)
    return "identified",next(iter(pool))


def evaluate(session, seal, modes, actions=None):
    # No cache shared across adoption or rollback boundaries.
    @cache
    def inspect(options):
        args = linked([["edge", f"p{j}", *[f"n{x}" for x in row]] for j,*row in options])
        value = session.run([args],"inspect")["value"]
        return value if value=="accept" else int(value[1:])

    catalog = {bits:[sensor(bits,None,j) for j in range(21)] for family in ("path","cycle")
               for bits in seal["families"][family]}
    trials = []
    for family in ("path","cycle","fork"):
        for bits in seal["families"][family]:
            for changed in ([None] if family=="fork" else [None,*range(21)]):
                for mode in modes:
                    for budget in seal["budgets"]:
                        trial = drive(decide(mode,catalog,inspect,actions),
                                      lambda j:sensor(bits,changed,j),range(21),budget)
                        check(trial["status"] in ("budget_exhausted","identified","unknown"),str(trial))
                        events = [[j,v] for j,v,_,_ in trial["events"]]
                        trials.append([family,bits,changed,mode,budget,trial["status"],trial["value"],events])
    return trials


def run():
    from .replay import audit
    check(sha(OUT/"seal.json")==PIN,"Changed A4 seal")
    seal = read_json(OUT/"seal.json")
    records = training()
    session = Session()
    parent = session.adopt(read_json(A3/"image.json"))
    before = evaluate(session,seal,["parent"])
    child = generate(session,records,seal["ties"])
    actions = project(session,seal["ties"])
    after = evaluate(session,seal,["child","strict","equal_cost"],actions)
    check(session.rollback()==parent and not session.calls,"Rollback did not restore parent")
    restored = evaluate(session,seal,["parent"])
    check(before==restored,"Rollback transcript drift")
    for name,data in [("training",records),("child",child),("parent",before),("competition",after),
                      ("restored",restored)]:
        write_json(OUT/f"{name}.json",data)
    report = audit()
    write_json(OUT/"report.json",report)
    print(report["status"], report["budgets"]["21"])


if __name__=="__main__":
    run()
