"""Restore an A19-compatible checkpoint after loading the verified A20 bundle."""
from pathlib import Path
import sys
from si.bridge import read_json,write_json,root
from wave_inversion import check
from experiments.rankcache.advance import advance
from .backend import load


def restore(source,expected,extra,path,trusted):
    states = read_json(source)
    check(root("a18-bundle",states)==expected,"Checkpoint digest mismatch")
    (s,evaluator,_,rank),_,info = load(path,trusted)
    return {k:advance(s,evaluator,rank,state,extra,k) for k,state in states.items()},info


if __name__=="__main__":
    source,target,digest,extra,path,trusted = sys.argv[1:]
    check(Path(target).resolve() not in (Path(source).resolve(),Path(path).resolve()),"Choose a new destination")
    result,info = restore(source,digest,int(extra),path,trusted)
    check(info["route"]=="retain","Resume test requires direct loading")
    write_json(Path(target),result)
