"""Verify compact execution separately from the sealed A24 timing experiment."""
from tempfile import TemporaryDirectory
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch
from .compact24 import cases, compact_load, audit, PLAN, OUT, FILE, start, check, read_json, write_json, root
from .retain import resume, failures
from .retain.bench import inputs
from .first_rank.selector import measure
from .rankcache.advance import advance


def context(args):
    return root("a11-input",dict(zip(("lines","pool","cur","free","left"),args)))


def verify():
    storage = read_json(OUT/"storage.json")
    check(audit(storage["data"])==storage["report"],"Storage audit drift")
    main = {context(args) for _,args in inputs()}
    ref = start("a23",PLAN["artifact"])[0]
    env,_,info = compact_load(FILE,PLAN["artifact"])
    check(info["route"]=="compact","No compression")
    checkpoints = {1:{},8:{}}
    finals = {}
    for args in cases():
        key = context(args)
        check(key not in main and key not in finals,"Repeated context")
        a,b = [measure("a19",*arm,args) for arm in (ref,env)]
        check(all(a[i]==b[i] for i in (0,1,3,4)),"Compact decision or budget drift")
        finals[key] = a[4]
        for n,group in checkpoints.items():
            if len(a[4]["history"])>n:
                group[key] = advance(env[0],env[1],env[3],b[3],n,key)
    with TemporaryDirectory() as d:
        src,dst = Path(d)/"saved.json",Path(d)/"result.json"
        for n,group in checkpoints.items():
            write_json(src,group)
            subprocess.run([sys.executable,"-B","-m","experiments.compact24_check",str(src),str(dst),
                            root("a18-bundle",group),str(48-n)],check=True)
            check(read_json(dst)=={k:finals[k] for k in group},"Compact resume mismatch")
    # Use the original nine A24 fault fixtures with an isolated output file.
    direct = {}
    def adapter(*args):
        arm,policy,info = compact_load(*args)
        if info["route"]=="compact":
            direct["seen"] = True
            info = dict(info,route="retain")
        return arm,policy,info
    def capture(path,data):
        if path==OUT/"failures.json":
            direct["cases"] = list(data["cases"])
        else:
            write_json(path,data)
    with patch.object(failures,"load",adapter),patch.object(failures,"write_json",capture):
        failures.exercise()
    check(direct["seen"] and len(direct["cases"])==9,"Fault coverage drift")
    result = dict(states=len(finals),resumes={str(n):len(g) for n,g in checkpoints.items()},
                  failures=direct["cases"],final=root("compact-results",finals))
    write_json(OUT/"compact-check.json",result)
    print(result)


if __name__=="__main__":
    if len(sys.argv)>1:
        src,dst,digest,steps = sys.argv[1:]
        with patch.object(resume,"load",compact_load):
            result,info = resume.restore(src,digest,int(steps),FILE,PLAN["artifact"])
        check(info["route"]=="compact","Fallback on restore")
        write_json(Path(dst),result)
    else:
        verify()
