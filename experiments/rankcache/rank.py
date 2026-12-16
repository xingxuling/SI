"""Decision-local comparison certificates for A17 reranking."""
from itertools import product
from si.bridge import HERE,sha,root
from si.core import Session,parse,lower
from wave_inversion import linked,items,check,compile_source,clauses
from four_equations import nat
from experiments.reuse.deep import batch

SOURCE = HERE/"examples/rankcache.si"
LIMIT = 54


def compile_rank():
    s = Session()
    forms = parse(SOURCE.read_text(encoding="utf8"))
    forms.extend(clauses(batch.SOURCE,{"prefer"}))
    image = s.adopt(compile_source(s,lower(forms,s.forms),
                   {p.name:sha(p) for p in (SOURCE,batch.SOURCE)}))
    numbers = s.run([nat(LIMIT)],"ordinals",fuel=2000000)
    matrix = [list(items(r)) for r in items(numbers["value"])]
    check(matrix==[["greater" if i>j else "equal" if i==j else "smaller"
                    for j in range(55)] for i in range(55)],"Ordinal drift")
    cases = [["case",a,b,c,d] for a,b,c,d in product(("smaller","equal","greater"),
            ("smaller","equal","greater"),("yes","no"),("yes","no"))]
    result = s.run([linked(cases)],"compile-rank")
    lookup = dict(order=matrix,prefer={},keep={},effective={},disposition={})
    for (_,a,b,c,d),(_,win,valid,bound,decision) in zip(cases,items(result["value"]),strict=True):
        lookup["prefer"][a,b] = int(win=="right")
        flags = c=="yes",d=="yes"
        lookup["keep"][flags] = valid=="keep"
        lookup["effective"][flags] = int(bound=="upper")
        lookup["disposition"][flags] = decision
    receipt = dict(image=image["imageRoot"],fuel=numbers["primitiveFuel"]+result["primitiveFuel"],
                   digest=root("a18-compiled",[image["imageRoot"],matrix,result["value"]]))
    lookup["digest"] = receipt["digest"]
    return lookup,receipt


def winner(policy,left,right):
    order = policy["order"]
    return (left,right)[policy["prefer"][order[left[1]][right[1]],order[left[2]][right[2]]]]


def tournament(policy,leaves,cache,counters):
    # Stable adjacent pairs. A bye never changes the order of tied actions.
    level = leaves
    slot = 0
    while len(level)>1:
        after = []
        for i in range(0,len(level)-1,2):
            a,b = level[i],level[i+1]
            prior = cache[slot] if cache is not None else None
            if prior and policy["keep"][a==prior[0],b==prior[1]]:
                win = prior[2]
                counters["hits"] += 1
            else:
                win = winner(policy,a,b)
                counters["invalid" if prior else "cold"] += 1
                if cache is not None:
                    cache[slot] = [a,b,win]
            after.append(win)
            slot += 1
        if len(level)%2:
            after.append(level[-1])
        level = after
    return level[0]


def attach(state,policy,cached):
    check(len(state["context"]["pool"])<=LIMIT,"Outside bounded ranking domain")
    state.update(format="si.a18.decision.v1",rankImage=policy["digest"],
                 comparisons=dict(hits=0,cold=0,invalid=0,swaps=0),lower=None,upper=None)
    # A17 has already chosen the first job. Do not build a tree on terminal states.
    if cached and state["decision"][3] is not None:
        n = len(state["actions"])-1
        state.update(lower=[None]*n,upper=[None]*n)
    del state["rows"]


def assess(policy,state):
    jobs = state["jobs"]
    lows,highs = [],[]
    for p,hits,base,ids in state["actions"]:
        lo = hi = base
        for i in ids:
            _,group,_,floor,v = jobs[i]
            lo += floor if v is None else v
            hi += len(group) if v is None else v
        lows.append([p,lo,hits])
        highs.append([p,hi,hits])
    stats = state["comparisons"]
    p,v,_ = tournament(policy,lows,state["lower"],stats)
    stats["swaps"] += int(state["leader"]!=p)
    state["leader"] = p
    # A positive leader now competes at its floor; the previous one regains
    # its ceiling. Row position, action identity, effective value and hits matter.
    leaves = [(a,b)[policy["effective"][v>0,a[0]==p]] for a,b in zip(lows,highs)]
    q,u,_ = tournament(policy,leaves,state["upper"],stats)
    verdict = policy["disposition"][v>0,q==p if v else u==0]
    if verdict!="probe":
        state["decision"] = [p if verdict=="done" else "abstain",v,None,None]
        return
    # Job availability is not part of the comparison proof. Select afresh
    # even if all winners stayed identical.
    candidates = next(ids for action,_,_,ids in state["actions"] if action==q)
    best = None
    for i in candidates:
        _,group,_,floor,value = jobs[i]
        if value is None:
            item = [i,len(group)-floor,0]
            best = item if best is None else winner(policy,best,item)
    check(best is not None,"No pending challenge")
    state["decision"] = [p if v else "pending",v,q,best[0]]
