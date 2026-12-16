"""Run an SI decision with an A20 artifact and the adaptive retention execution policy."""
import argparse
import json
from time import perf_counter_ns as clock
from .bench import inputs, timed, load


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    parser.add_argument("--digest", required=True)
    parser.add_argument("--case", type=int, default=4)
    args = parser.parse_args()
    cases = list(inputs())
    if not 0 <= args.case < len(cases):
        parser.error(f"Expected a case in 0..{len(cases)-1}")
    name, context = cases[args.case]
    tick = clock()
    env, policy, info = load(args.path, args.digest)
    packet = timed("a19", env, context)
    print(json.dumps(dict(case=args.case, name=name, setup=info, policy=policy,
                          bindings=[getattr(x,"bind_ns",0) for x in env[:2]], firstUseNs=getattr(env[0].backend, "init_ns", 0),
                          elapsedNs=clock()-tick, **packet), indent=2))


if __name__ == "__main__":
    main()
