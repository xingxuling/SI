"""Fresh-process continuation. Old engine formats and image checks remain active."""
from pathlib import Path
import sys
from si.bridge import root,read_json,write_json
from wave_inversion import check
from .selector import ENGINES,learn,resume,old


def restore(path,digest,extra):
    saved = read_json(path)
    check(root("a15-bundle",saved)==digest,"Checkpoint digest mismatch")
    policy = learn()
    sessions = {k:old.planner(m) for k,m in ENGINES.items()}
    return {key:resume(sessions,policy,snap,key,extra) for key,snap in saved.items()}


if __name__=="__main__":
    source,target,digest,extra = sys.argv[1:]
    check(Path(source).resolve()!=Path(target).resolve(),"Refuse to overwrite source")
    write_json(Path(target),restore(Path(source),digest,int(extra)))
