"""Run a decision twice against one loaded A26 environment."""
import argparse
import json
from .bench import inputs,timed,stats,load


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    parser.add_argument("--digest",required=True)
    parser.add_argument("--case",type=int,default=0)
    args = parser.parse_args()
    tasks = list(inputs())
    if not 0<=args.case<len(tasks):
        parser.error(f"Expected index 0..{len(tasks)-1}")
    env,_,info = load(args.path,args.digest)
    name,task = tasks[args.case]
    output = []
    for _ in range(2):
        packet = timed("a19",env,task)
        if info["route"] in ("a26","compact","retain","memo"):
            packet["cache"] = [stats(x) for x in env[:2]]
        output.append(packet)
    print(json.dumps(dict(setup=info,scenario=name,runs=output),indent=2))


if __name__=="__main__":
    main()
