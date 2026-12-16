"""Fresh-process continuation. Old engine formats and image checks remain active."""
from pathlib import Path
import sys
from si.bridge import root,read_json,write_json
from wave_inversion import check
from experiments.reuse.deep import old,batch
from experiments.reuse import deep
from .advance import advance
from .rank import compile_rank


def restore(path,digest,extra):
    saved = read_json(path)
    check(root("a18-bundle",saved)==digest,"Checkpoint digest mismatch")
    s,evaluator = old.planner(batch),old.planner(deep)
    rank,_ = compile_rank()
    return {key:advance(s,evaluator,rank,snap,extra,key) for key,snap in saved.items()}


if __name__=="__main__":
    source,target,digest,extra = sys.argv[1:]
    check(Path(source).resolve()!=Path(target).resolve(),"Refuse to overwrite source")
    write_json(Path(target),restore(Path(source),digest,int(extra)))
