"""Post-hoc A25 checks. Preserve the complete six-round primary report."""
from .storage.replay import OUT,MODES,inputs,read_json,write_json,root,metrics,check
from .retain.bench import inputs as a24
from .tail.bench import inputs as a23
from .compact24 import cases


def digest(args):
    return root("a11-input",dict(zip(("lines","pool","cur","free","left"),args)))


def analyze():
    current = {digest(args) for _,args in inputs()}
    earlier = {"a23":(args for _,args in a23()),"a24":(args for _,args in a24()),"compact":cases()}
    overlap = {k:len(current.intersection(map(digest,group))) for k,group in earlier.items()}
    result = {}
    for mode in MODES:
        ws = [read_json(OUT/f"{mode}-{i}.json") for i in range(6)]
        result[mode] = [{k:metrics(ws[:i]+ws[i+1:],k)["p99"] for k in ("repeat","complex")}
                        for i in range(6)]
    return dict(overlap=overlap,omittedRoundZeroBased=list(range(6)),p99Ns=result)


if __name__=="__main__":
    path = OUT/"sensitivity.json"
    data = analyze()
    if path.exists():
        check(read_json(path)==data,"Sensitivity drift")
    else:
        write_json(path,data)
    print(data["overlap"])
