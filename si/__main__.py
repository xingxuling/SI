"""Batch and interactive entry points for SI."""
import argparse
from itertools import islice
import json
from pathlib import Path
import sys

from .bridge import HERE, RL, Rejected, canonical, generation, read_json, require, rewrite, root, write_json
from .core import Session, compile_generated, parse, plain
from rl.e4_source import linked


def text(path):
    return Path(path).read_text(encoding="utf-8-sig")


def data(source):
    try:
        return json.loads(source)
    except (ValueError, RecursionError) as error:
        raise Rejected("SI_INPUT", "Expected JSON arguments") from error


def shapes(generation_name, marker, first, second):
    e3 = RL / "evidence" / "e3"
    pack = rewrite.Pack.load(read_json(e3 / ("g1.json" if generation_name == "g1" else "g2.json")))
    if generation_name == "g3":
        pack = generation.adopt(pack, read_json(e3 / "transfer-run.json"))
    return generation.execute_mapping(pack, ["dispatch", marker, first, second], 120)


def make_machine(session, spec):
    require(type(spec) is dict and set(spec) == {"format", "transitions", "initial"}
            and spec["format"] == "si.machine-spec.v0.1-candidate", "SI_MACHINE", "Invalid machine specification")
    transitions = spec["transitions"]
    require(type(transitions) is list and 1 <= len(transitions) <= 16, "SI_MACHINE", "Expected bounded transitions")
    labels = set()
    halts = set()
    for rule in transitions:
        require(type(rule) is list and (len(rule) == 6 and rule[0] == "move" or
                len(rule) == 2 and rule[0] == "halt-state") and all(
                    type(x) is str and 0 < len(x) <= 128 for x in rule), "SI_MACHINE", "Malformed transition")
        if rule[0] == "move":
            require(rule[4] in {"left", "right", "stay"} and (rule[1], rule[2]) not in labels,
                    "SI_MACHINE", "Conflicting state and tape symbols")
            labels.add((rule[1], rule[2]))
        else:
            require(rule[1] not in halts, "SI_MACHINE", "Duplicate halt state")
            halts.add(rule[1])
    require(not halts.intersection(s for s, _ in labels), "SI_MACHINE", "Move and halt overlap")
    seed = spec["initial"]
    require(type(seed) is list and len(seed) == 5 and seed[0] == "cfg"
            and type(seed[1]) is str and type(seed[3]) is str, "SI_MACHINE", "Invalid configuration")
    for tape in (seed[2], seed[4]):
        size = 0
        while tape != "nil":
            require(type(tape) is list and len(tape) == 3 and tape[0] == "cons"
                    and type(tape[1]) is str and size < 32, "SI_MACHINE", "Invalid tape")
            tape = tape[2]
            size += 1
    factory = session.build(text(HERE / "examples/machine-builder.si"))
    result = session.backend.run(factory["artifact"], "manufacture", [linked(transitions)])
    lineage = {"factory": factory["imageRoot"], "specRoot": root("si-machine-spec", spec), "execution": result}
    return compile_generated(session.backend, result["value"], lineage)


def circle(session, expression, steps):
    shape = parse(expression)
    require(type(shape) is list and len(shape) == 3 and type(shape[0]) is str
            and session.forms.get(shape[0]) == "closure", "SI_CIRCLE", "Expected the generated circle form")
    require(0 <= steps <= 128, "SI_CIRCLE", "Step bound must be between 0 and 128")
    records = list(islice(session.demand(shape[1], plain(shape[2])), steps))
    return trace_result(records)


def trace_result(records):
    return {"status": "HALTED" if records and type(records[-1][0]) is list and records[-1][0][0] == "halt"
            else "PAUSED_BUDGET", "trace": [value for value, _ in records],
            "steps": len(records), "primitiveFuel": sum(fuel for _, fuel in records)}


def show(value):
    print(canonical(value).decode("utf-8"), flush=True)


def program(session, path):
    source = Path(path)
    return session.adopt(read_json(source) if source.suffix == ".json" else session.build(text(source)))


def repl(session, initial=None):
    if initial:
        program(session, initial)
    print("SI v0.1 | :load PATH | :eval FORM | :run JSON | :circle STEPS FORM | :evolve GENERATOR ENTRY JSON | :rollback | :quit")
    while True:
        try:
            line = input("si> ").strip()
        except EOFError:
            return
        if not line:
            continue
        try:
            command, _, value = line.partition(" ")
            if command == ":quit":
                return
            if command == ":load":
                show({"imageRoot": program(session, value)["imageRoot"]})
            elif command == ":run":
                show(session.run(data(value)))
            elif command == ":circle":
                steps, _, form = value.partition(" ")
                show(circle(session, form, int(steps)))
            elif command == ":evolve":
                parts = value.split(maxsplit=2)
                require(len(parts) == 3, "SI_INPUT", "Expected generator path, entry and JSON arguments")
                path, entry, raw = parts
                child = session.extend(session.build(text(path)), entry, data(raw))
                show({"imageRoot": child["imageRoot"], "syntax": child["bindings"]})
            elif command == ":rollback":
                show({"imageRoot": session.rollback()["imageRoot"]})
            elif command == ":surface":
                show(session.surface)
            else:
                show(session.evaluate(value if command == ":eval" else line))
        except (Rejected, OSError, ValueError) as error:
            show({"status": "REFUSED", "code": getattr(error, "code", "SI_INPUT"), "message": str(error)})


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="si")
    cmds = p.add_subparsers(dest="command", required=True)
    for command in ("compile", "run", "eval", "circle", "rcl-export"):
        flag = cmds.add_parser(command)
        flag.add_argument("file")
        if command == "compile":
            flag.add_argument("--out")
        elif command in {"run", "rcl-export"}:
            inputs = flag.add_mutually_exclusive_group()
            inputs.add_argument("--args", default="[]")
            inputs.add_argument("--args-file")
            flag.add_argument("--entry")
            if command == "rcl-export":
                flag.add_argument("--out")
        else:
            flag.add_argument("expression")
            if command == "circle":
                flag.add_argument("--steps", type=int, default=16)
    m = cmds.add_parser("machine")
    m.add_argument("spec")
    m.add_argument("--steps", type=int, default=16)
    m.add_argument("--out")
    r = cmds.add_parser("repl")
    r.add_argument("file", nargs="?")
    cmds.add_parser("surface")
    shape = cmds.add_parser("shape")
    shape.add_argument("generation", choices=("g1", "g2", "g3"))
    shape.add_argument("marker")
    shape.add_argument("args")
    args = p.parse_args()
    try:
        session = Session()
        if args.command == "shape":
            operands = data(args.args)
            require(type(operands) is list and len(operands) == 2, "SI_CALL", "Expected exactly two operands")
            show(shapes(args.generation, args.marker, *operands))
        elif args.command == "surface":
            show(session.surface)
        elif args.command == "repl":
            repl(session, args.file)
        elif args.command == "compile":
            result = session.build(text(args.file))
            if args.out:
                write_json(args.out, result)
            else:
                show(result)
        elif args.command == "machine":
            require(0 <= args.steps <= 128, "SI_CIRCLE", "Step bound must be between 0 and 128")
            spec = read_json(args.spec)
            image = session.adopt(make_machine(session, spec))
            if args.out:
                write_json(args.out, image)
            show(trace_result(list(islice(session.demand("step", spec["initial"]), args.steps))))
        else:
            program(session, args.file)
            if args.command in {"run", "rcl-export"}:
                arguments = read_json(args.args_file) if args.args_file else data(args.args)
                outcome = session.run(arguments, args.entry)
                if args.command == "run":
                    show(outcome)
                else:
                    from .ports import rcl_projection

                    projection = rcl_projection(outcome["value"])
                    if args.out:
                        Path(args.out).write_text(projection["source"], encoding="utf-8", newline="\n")
                    show(projection)
            elif args.command == "eval":
                show(session.evaluate(args.expression))
            else:
                show(circle(session, args.expression, args.steps))
    except (Rejected, OSError, ValueError) as error:
        sys.stderr.write(json.dumps({"status": "REFUSED", "code": getattr(error, "code", "SI_INPUT"),
                                     "message": str(error)}, ensure_ascii=False) + "\n")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
