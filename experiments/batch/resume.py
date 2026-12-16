"""Resume one or more saved A13 decisions in a fresh process."""
import argparse
from time import perf_counter_ns as clock
from pathlib import Path
from si.bridge import read_json,write_json,root
from si.core import Session
from wave_inversion import check
from .selector import advance,build


def restore(source,digest,extra,context=None):
    saved = read_json(source)
    check(root("a13-bundle",saved)==digest,"Checkpoint digest mismatch")
    check(context is None or context in saved,"Decision missing from checkpoint")
    start = clock()
    s = Session()
    build(s)
    ready = clock()
    result = {key:advance(s,saved[key],extra,key) for key in ([context] if context else saved)}
    print(ready-start,clock()-ready)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source",type=Path)
    parser.add_argument("dest",type=Path)
    parser.add_argument("--digest",required=True)
    parser.add_argument("--extra",required=True,type=int)
    parser.add_argument("--context")
    args = parser.parse_args()
    check(args.source.resolve()!=args.dest.resolve(),"Keep source and destination separate")
    result = restore(args.source,args.digest,args.extra,args.context)
    write_json(args.dest,result)
    print(root("a13-bundle",result))


if __name__=="__main__":
    main()
