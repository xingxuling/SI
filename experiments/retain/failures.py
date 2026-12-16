"""Isolated failure fixtures. Never edit the installed bundle."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns as clock
from unittest.mock import patch
from si.bridge import Backend,root,read_json,sha,write_json
from wave_inversion import check
from .bench import inputs,FILE,OUT,timed
from .backend import load


CASES = {"missing":"missing","truncated":"digest","wrong_pin":"digest",
         "schema":"version","abi":"version","source":"dependencies",
         "planner":"image","sizing":"table","runtime":"pins"}


def exercise():
    receipt = read_json(FILE.parent/"generation.json")
    trusted = receipt["digest"]
    rows = read_json(OUT/"worker0.json")["rows"]
    i = max(range(len(rows)),key=lambda j:rows[j]["result"][2]["expanded"])
    args = list(inputs())[i][1]
    expected = root("a20-result",[rows[i]["result"],rows[i]["cost"]["a23"]])
    def compare(path,digest,route,reason=None):
        tick = clock()
        env,policy,info = load(path,digest)
        packet = timed("a19",env,args)
        duration = clock()-tick
        actual = root("a20-result",[packet["result"],packet["cost"]])
        check(policy==receipt["policy"] and actual==expected,"Fallback result changed")
        check(info["route"]==route and info.get("reason")==reason,"Wrong route")
        return dict(setup=info,key=actual,elapsed=duration)
    with patch.object(Backend,"compile",side_effect=AssertionError("Unexpected SI compilation")):
        direct = compare(FILE,trusted,"retain")
    cases = {}
    with TemporaryDirectory() as folder:
        for name,reason in CASES.items():
            path = Path(folder)/(name+".json")
            data = read_json(FILE)
            digest = trusted
            if name=="truncated":
                path.write_bytes(FILE.read_bytes()[:31])
            elif name=="wrong_pin":
                path.write_bytes(FILE.read_bytes())
                digest = "0"*64
            elif name!="missing":
                if name=="schema":
                    data["format"] = "retired"
                elif name=="abi":
                    data["abi"][2] += 1
                elif name=="source":
                    data["dependencies"]["examples/rankcache.si"] = "0"*64
                elif name=="planner":
                    data["planner"]["artifact"] = []
                elif name=="sizing":
                    data["table"][1][1] = 99
                elif name=="runtime":
                    data["pins"]["e13"] = "0"*64
                # Supply a matching file digest to exercise the inner compatibility checks.
                write_json(path,data)
                digest = sha(path)
            before = sha(path) if path.exists() else None
            cases[name] = compare(path,digest,"fallback",reason)
            check(before==(sha(path) if path.exists() else None),"Fallback changed the input")
    check(sha(FILE)==trusted,"Installed bundle changed")
    write_json(OUT/"failures.json",dict(index=i,direct=direct,cases=cases))
