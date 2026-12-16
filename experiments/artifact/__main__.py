"""Generate an SI decision bundle or run a bounded case with an external digest."""
import argparse
import json
from pathlib import Path
from time import perf_counter_ns as clock

from .bundle import generate,load
from .bench import inputs,timed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command",required=True)
    build = commands.add_parser("build")
    build.add_argument("path",type=Path)
    build.add_argument("--replace",action="store_true")
    run = commands.add_parser("run")
    run.add_argument("path",type=Path)
    run.add_argument("--digest",required=True,help="SHA-256 from a trusted build receipt")
    run.add_argument("--case",type=int,default=4)
    args = parser.parse_args()
    tick = clock()
    if args.command=="build":
        if args.path.exists() and not args.replace:
            parser.error("Output exists. Choose a fresh path or explicitly pass --replace.")
        result = generate(args.path)
    else:
        cases = list(inputs())
        if not 0<=args.case<len(cases):
            parser.error(f"Case must be in 0..{len(cases)-1}")
        name,context = cases[args.case]
        env,policy,info = load(args.path,args.digest)
        packet = timed("a19",env,context)
        result = dict(case=args.case,name=name,setup=info,policy=policy,**packet)
    print(json.dumps(dict(result,elapsedNs=clock()-tick),indent=2))


if __name__=="__main__":
    main()
