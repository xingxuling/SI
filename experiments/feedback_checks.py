"""Check disjointness and leave-one-rotation-out sensitivity outside the measured loop."""
from .feedback.replay import inputs,OUT,MODES,metrics,read_json,write_json,root,check
from .storage.bench import inputs as a25
from .retain.bench import inputs as a24
from .compact24 import cases
from .tail.bench import inputs as a23


def digest(args):
    return root("a11-input",dict(zip(("lines","pool","cur","free","left"),args)))


def analyze():
    current = {digest(args) for _,args in inputs()}
    prior = {k:(args for _,args in factory()) for k,factory in (("a25",a25),("a24",a24),("a23",a23))}
    prior["compact"] = cases()
    overlap = {k:len(current.intersection(map(digest,group))) for k,group in prior.items()}
    result = {}
    for mode in MODES:
        ws = [read_json(OUT/f"{mode}-{i}.json") for i in range(len(MODES))]
        result[mode] = [{k:metrics(ws[:i]+ws[i+1:],k)["p99"] for k in ("repeat","complex")}
                        for i in range(len(ws))]
    return dict(overlap=overlap,omittedRoundZeroBased=list(range(len(MODES))),p99Ns=result)


if __name__=="__main__":
    path = OUT/"sensitivity.json"
    data = analyze()
    if path.exists():
        check(read_json(path)==data,"Sensitivity drift")
    else:
        write_json(path,data)
    print(data["overlap"])
