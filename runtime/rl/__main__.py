"""Command-line entry point for the RL candidate reference implementation."""

import argparse
from pathlib import Path
import sys

from . import code, derive, frontend, generation, hello, rewrite, scenarios, verify
from .wire import Rejected, canonical, keys, read_json, write_json


def source(path):
    with Path(path).open("rb") as stream:
        return stream.read(hello.MAX_SOURCE + 1)


def dispatch(args):
    command = args.command
    if command == "parse":
        return hello.parse_source(source(args.file))
    if command == "check":
        if Path(args.file).suffix.lower() == ".json":
            _, pack = scenarios.load_bundle(args.file)
            return {"status": "PASS", "rulesRoot": pack.content_root, "ruleCount": len(pack.rules)}
        parsed = hello.parse_source(source(args.file))
        return {"status": "PASS", **parsed}
    if command == "run":
        job = hello.make_job(source(args.file), args.max_leaves, args.max_values, args.max_shape_bytes)
        return hello.run(job, args.fuel)
    if command == "resume":
        value = read_json(args.file)
        if isinstance(value, dict) and value.get("format") == "rl.run.v0.1-candidate":
            verify.verify_run(value)
            value = value["checkpoint"]
        job, cursor = verify.verify_checkpoint(value)
        return hello.run(job, args.fuel, cursor)
    if command == "validate-run":
        return verify.verify_run(read_json(args.file), source(args.program) if args.program else None)
    if command == "rule-pack":
        return scenarios.rules_fixture(args.file)
    if command in {"propose-rule", "apply-rule", "run-rules"}:
        domain, parent = scenarios.load_bundle(args.file)
        if command == "run-rules":
            return derive.closure(parent)
        recipe = keys(read_json(args.recipe), "template bindings")
        if command == "propose-rule":
            return derive.propose(parent, recipe["template"], recipe["bindings"], domain)
        patch = read_json(args.patch)
        if not isinstance(patch, dict) or recipe["bindings"] != patch.get("bindings"):
            raise Rejected("INVALID_PATCH", "Patch bindings differ from the supplied recipe")
        child = derive.apply(parent, patch, domain, recipe["template"])
        return scenarios.bundle(domain, child)
    if command == "order":
        return scenarios.order_fixture(args.file)
    if command == "execute-code":
        return code.execute(read_json(args.file), args.symbol)
    if command == "grammar-base":
        return frontend.Grammar().wire()
    if command == "grammar-rollback":
        child = frontend.Grammar.load(read_json(args.file))
        parent = frontend.Grammar.load(read_json(args.parent))
        return frontend.rollback(child, parent).wire()
    if command == "frontend-execute":
        return frontend.execute_core(read_json(args.file))
    if command in {"grammar-learn", "grammar-apply", "frontend-run"}:
        grammar = frontend.Grammar.load(read_json(args.grammar))
        if command == "grammar-learn":
            return frontend.learn(grammar, read_json(args.file))
        if command == "grammar-apply":
            return frontend.apply(grammar, read_json(args.training), read_json(args.file)).wire()
        bindings = read_json(args.bindings) if args.bindings else {}
        return frontend.run(source(args.file), grammar, bindings)
    if command == "rewrite-boot":
        return generation.boot(read_json(args.file), read_json(args.seed)).wire()
    if command in {"rewrite-run", "rewrite-execute", "rewrite-adopt"}:
        pack = rewrite.Pack.load(read_json(args.pack))
        value = read_json(args.file)
        if command == "rewrite-run":
            return rewrite.run(pack, value, args.fuel)
        if command == "rewrite-execute":
            return generation.execute_mapping(pack, value, args.fuel)
        return generation.adopt(pack, value).wire()
    if command == "rewrite-rollback":
        child = rewrite.Pack.load(read_json(args.file))
        parent = rewrite.Pack.load(read_json(args.parent))
        return generation.rollback(child, parent).wire()
    if command in {"e4-seed", "e4-compile", "e4-run"}:
        from . import e4_machine

        value = read_json(args.file)
        if command == "e4-seed":
            try:
                from .e4_seed import compile_seed
            except ModuleNotFoundError as error:
                if error.name != "rl.e4_seed":
                    raise
                raise Rejected("SEED_UNAVAILABLE", "Stage 0 is absent from this runtime") from error
            artifact = compile_seed(value)
            e4_machine.Artifact.load(artifact)
            return artifact
        fuel = e4_machine.DEFAULT_FUEL if args.fuel is None else args.fuel
        if command == "e4-run":
            return e4_machine.execute_artifact(value, read_json(args.arguments), fuel)
        compiled = e4_machine.compile_with(read_json(args.compiler), value, fuel)
        return compiled if args.details else compiled["artifact"]
    if command in {"e5-run", "e5-compile"}:
        from . import e5_runtime

        value = read_json(args.file)
        vm = read_json(args.vm)
        transitions = (e5_runtime.MAX_TRANSITIONS if args.transitions is None else args.transitions)
        fuel = e5_runtime.MAX_SUBSTRATE_FUEL if args.substrate_fuel is None else args.substrate_fuel
        if command == "e5-run":
            return e5_runtime.execute(vm, value, read_json(args.arguments), transitions, fuel)
        compiled = e5_runtime.compile_guest(vm, read_json(args.compiler), value, transitions, fuel)
        return compiled if args.details else compiled["artifact"]
    if command == "e6-lower":
        from .e6_lower import lower

        return lower(read_json(args.file))
    if command in {"e6-run", "e6-compile"}:
        from . import e6_runtime

        value = read_json(args.file)
        rules = read_json(args.rules)
        transitions = e6_runtime.MAX_TRANSITIONS if args.transitions is None else args.transitions
        fuel = e6_runtime.MAX_REWRITES if args.rewrite_fuel is None else args.rewrite_fuel
        if command == "e6-run":
            return e6_runtime.execute(rules, value, read_json(args.arguments), transitions, fuel)
        compiled = e6_runtime.compile_guest(rules, read_json(args.compiler), value, transitions, fuel)
        return compiled if args.details else compiled["artifact"]
    if command == "e7-build":
        from .e7_lower import lower

        return lower(read_json(args.file))
    if command in {"e7-run", "e7-compile", "e7-probe"}:
        from . import e7_runtime

        value = read_json(args.file)
        meta = read_json(args.meta)
        rules = read_json(args.rules)
        rewrites = e7_runtime.MAX_REWRITES if args.rewrite_fuel is None else args.rewrite_fuel
        fuel = e7_runtime.MAX_FUEL if args.primitive_fuel is None else args.primitive_fuel
        if command == "e7-probe":
            return e7_runtime.probe(meta, rules, value, rewrites, fuel)
        transitions = e7_runtime.MAX_TRANSITIONS if args.transitions is None else args.transitions
        if command == "e7-run":
            return e7_runtime.execute(meta, rules, value, read_json(args.arguments),
                                      transitions, rewrites, fuel)
        compiled = e7_runtime.compile_guest(meta, rules, read_json(args.compiler), value,
                                            transitions, rewrites, fuel)
        return compiled if args.details else compiled["artifact"]
    if command in {"e8-lower", "e8-run-primitive"}:
        from . import e8_runtime

        fuel = e8_runtime.MAX_FUEL if args.primitive_fuel is None else args.primitive_fuel
        value = read_json(args.file)
        if command == "e8-run-primitive":
            return e8_runtime.execute(value, args.entry, read_json(args.arguments), fuel)
        compiled = e8_runtime.lower(read_json(args.lowerer), value, fuel)
        return compiled if args.details else compiled["artifact"]
    if command in {"e13-verify", "e13-bytecode", "e13-regenerate"}:
        from .e12_runtime import BytecodeLoader, inspect
        from .e13_runtime import Verifier

        value = read_json(args.file)
        validator = Verifier(read_json(args.verifier))
        if command == "e13-verify":
            result = inspect(value, verifier=validator.verify)
            return {**result, "verifierRoot": validator.root, "verifiedFunctions": validator.functions,
                    "verifiedInstructions": validator.instructions}
        loader = BytecodeLoader(read_json(args.bytecode_generator), read_json(args.loader_capsule),
                                verifier=validator.verify)
        if command == "e13-regenerate":
            return loader.regenerate(value)
        program = loader.bytecode(value)
        validator.entries(program)
        return program
    if command in {"e12-seed", "e12-bytecode", "e12-inspect", "e12-regenerate"}:
        from .e12_runtime import BytecodeLoader, inspect, seed

        value = read_json(args.file)
        if command == "e12-inspect":
            return inspect(value)
        cap = read_json(args.loader_capsule)
        if command == "e12-seed":
            return seed(value, cap)
        loader = BytecodeLoader(read_json(args.bytecode_generator), cap)
        return loader.bytecode(value) if command == "e12-bytecode" else loader.regenerate(value)
    if command in {"e11-seed", "e11-inspect", "e11-regenerate"}:
        from .e11_loader import Loader, seed

        value = read_json(args.file)
        if command == "e11-seed":
            return seed(value)
        loader = Loader(read_json(args.loader_capsule))
        return loader.proof(value) if command == "e11-inspect" else loader.regenerate(value)
    if command in {"e10-emit", "e10-call-carrier", "e11-emit", "e11-call-carrier",
                   "e12-emit", "e12-call-carrier", "e13-emit", "e13-call-carrier"}:
        from . import e10_runtime

        options = {}
        if command.startswith(("e12-", "e13-")):
            from .e12_runtime import BytecodeLoader

            checks = {}
            if command.startswith("e13-"):
                from .e13_runtime import Verifier

                checks["verifier"] = Verifier(read_json(args.verifier)).verify

            loader = BytecodeLoader(read_json(args.bytecode_generator), read_json(args.loader_capsule), **checks)
            options["loader"] = loader.load
        elif command.startswith("e11-"):
            from .e11_loader import Loader

            options["loader"] = Loader(read_json(args.loader_capsule)).load
        value = read_json(args.file)
        if command.endswith("call-carrier"):
            return e10_runtime.execute_plain(value, args.entry, read_json(args.arguments), **options)
        if args.emitter_carrier:
            artifact = e10_runtime.emit_direct(read_json(args.emitter_carrier), value, args.mode, **options)
            fuel = None
        else:
            if not args.policy:
                raise Rejected("INPUT_ERROR", "Register emitter requires a policy")
            artifact, fuel = e10_runtime.emit(read_json(args.emitter), value, args.mode, read_json(args.policy),
                                              legacy=getattr(args, "legacy", False), **options)
        return {"artifact": artifact, "primitiveFuel": fuel} if args.details else artifact
    if command.startswith(("e9-", "e10-", "e11-", "e12-", "e13-")):
        phase, action = command.split("-", 1)
        from . import e7_runtime, e8_runtime
        from .e9_machine import Policy

        receipt = {}
        if phase in {"e12", "e13"}:
            from .e10_runtime import GeneratedPolicy
            from .e12_code import entries
            from .e12_runtime import BytecodeLoader

            verifier = None
            if phase == "e13":
                from .e13_runtime import Verifier

                verifier = Verifier(read_json(args.verifier))
            callback = verifier.verify if verifier is not None else None
            loader = BytecodeLoader(read_json(args.bytecode_generator), read_json(args.loader_capsule),
                                    verifier=callback)
            carrier = read_json(args.policy)
            bytecode = loader.bytecode(carrier)
            policy = GeneratedPolicy(carrier, loader=lambda _: entries(bytecode, verifier=callback))
            receipt.update(loaderRoot=loader.root, generatorRoot=loader.generator_root,
                           policyBytecodeRoot=bytecode["bytecodeRoot"])
            if verifier is not None:
                receipt.update(verifierRoot=verifier.root, verifiedFunctions=verifier.functions,
                               verifiedInstructions=verifier.instructions)
        elif phase == "e11":
            from .e10_runtime import GeneratedPolicy
            from .e11_loader import Loader

            loader = Loader(read_json(args.loader_capsule))
            policy = GeneratedPolicy(read_json(args.policy), loader=loader.load)
            receipt["loaderRoot"] = loader.root
        elif phase == "e10":
            from .e10_runtime import GeneratedPolicy

            policy = GeneratedPolicy(read_json(args.policy))
        else:
            policy = Policy(read_json(args.policy))
        options = {"machine_factory": policy.machine}
        fuel = e8_runtime.MAX_FUEL if args.primitive_fuel is None else args.primitive_fuel
        value = read_json(args.file)
        if action == "lower":
            result = e8_runtime.lower(read_json(args.lowerer), value, fuel, **options)
        elif action == "run-primitive":
            result = e8_runtime.execute(value, args.entry, read_json(args.arguments), fuel, **options)
        else:
            meta = read_json(args.meta)
            rules = read_json(args.rules)
            transitions = e7_runtime.MAX_TRANSITIONS if args.transitions is None else args.transitions
            rewrites = e7_runtime.MAX_REWRITES if args.rewrite_fuel is None else args.rewrite_fuel
            if action == "compile":
                result = e7_runtime.compile_guest(meta, rules, read_json(args.compiler), value,
                                                  transitions, rewrites, fuel, **options)
            else:
                result = e7_runtime.execute(meta, rules, value, read_json(args.arguments),
                                             transitions, rewrites, fuel, **options)
        if action in {"compile", "lower"} and not args.details:
            return result["artifact"]
        backend = {"e9": "rl-equations-on-python-carrier", "e10": "rl-emitted-carrier",
                   "e11": "rl-loader-and-emitted-carrier", "e12": "rl-cpython311-wordcode",
                   "e13": "rl-verified-cpython311-wordcode"}[phase]
        return {**result, **receipt, "vmPolicyRoot": policy.root, "vmBackend": backend}
    raise AssertionError(command)


def main():
    parser = argparse.ArgumentParser(prog="rl")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("parse", "check", "run", "resume", "validate-run", "rule-pack", "propose-rule",
                 "apply-rule", "run-rules", "order", "execute-code", "grammar-base",
                 "grammar-learn", "grammar-apply", "grammar-rollback", "frontend-run", "frontend-execute",
                 "rewrite-boot", "rewrite-run", "rewrite-execute", "rewrite-adopt", "rewrite-rollback",
                 "e4-seed", "e4-compile", "e4-run", "e5-run", "e5-compile",
                 "e6-lower", "e6-run", "e6-compile",
                 "e7-build", "e7-run", "e7-compile", "e7-probe", "e8-lower", "e8-run-primitive",
                 "e9-lower", "e9-run-primitive", "e9-compile", "e9-run",
                 "e10-lower", "e10-run-primitive", "e10-compile", "e10-run", "e10-emit", "e10-call-carrier",
                 "e11-seed", "e11-inspect", "e11-regenerate", "e11-emit", "e11-call-carrier",
                 "e11-lower", "e11-run-primitive", "e11-compile", "e11-run",
                 "e12-seed", "e12-bytecode", "e12-inspect", "e12-regenerate", "e12-emit", "e12-call-carrier",
                 "e12-lower", "e12-run-primitive", "e12-compile", "e12-run",
                 "e13-verify", "e13-bytecode", "e13-regenerate", "e13-emit", "e13-call-carrier",
                 "e13-lower", "e13-run-primitive", "e13-compile", "e13-run"):
        sub = commands.add_parser(name)
        if name != "grammar-base":
            sub.add_argument("file")
        sub.add_argument("--out", help="write the result atomically to this file")
        if name == "run":
            sub.add_argument("--max-leaves", type=int, default=4)
            sub.add_argument("--max-values", type=int, default=102)
            sub.add_argument("--max-shape-bytes", type=int, default=hello.MAX_SHAPE_BYTES)
        if name in {"run", "resume", "rewrite-run", "rewrite-execute"}:
            sub.add_argument("--fuel", type=int, default=256 if name.startswith("rewrite-") else 102)
        if name == "validate-run":
            sub.add_argument("--program")
        if name in {"propose-rule", "apply-rule"}:
            sub.add_argument("--recipe", required=True)
        if name == "apply-rule":
            sub.add_argument("--patch", required=True)
        if name == "execute-code":
            sub.add_argument("symbol")
        if name in {"grammar-learn", "grammar-apply", "frontend-run"}:
            sub.add_argument("--grammar", required=True)
        if name == "grammar-apply":
            sub.add_argument("--training", required=True)
        if name in {"grammar-rollback", "rewrite-rollback"}:
            sub.add_argument("--parent", required=True)
        if name == "frontend-run":
            sub.add_argument("--bindings")
        if name == "rewrite-boot":
            sub.add_argument("--seed", required=True)
        if name in {"rewrite-run", "rewrite-execute", "rewrite-adopt"}:
            sub.add_argument("--pack", required=True)
        if name in {"e4-compile", "e4-run"}:
            sub.add_argument("--fuel", type=int)
        if name in {"e4-compile", "e5-compile", "e6-compile", "e7-compile", "e9-compile", "e10-compile", "e11-compile", "e12-compile", "e13-compile"}:
            sub.add_argument("--compiler", required=True)
            sub.add_argument("--details", action="store_true")
        if name in {"e4-run", "e5-run", "e6-run", "e7-run", "e9-run", "e10-run", "e11-run", "e12-run", "e13-run"}:
            sub.add_argument("--arguments", required=True)
        if name in {"e5-run", "e5-compile"}:
            sub.add_argument("--vm", required=True)
            sub.add_argument("--transitions", type=int)
            sub.add_argument("--substrate-fuel", type=int)
        if name in {"e6-run", "e6-compile"}:
            sub.add_argument("--rules", required=True)
            sub.add_argument("--transitions", type=int)
            sub.add_argument("--rewrite-fuel", type=int)
        if name in {"e8-lower", "e8-run-primitive", "e9-lower", "e9-run-primitive", "e10-lower",
                    "e10-run-primitive", "e11-lower", "e11-run-primitive", "e12-lower", "e12-run-primitive", "e13-lower", "e13-run-primitive"}:
            sub.add_argument("--primitive-fuel", type=int)
        if name in {"e8-lower", "e9-lower", "e10-lower", "e11-lower", "e12-lower", "e13-lower"}:
            sub.add_argument("--lowerer", required=True)
            sub.add_argument("--details", action="store_true")
        if name in {"e8-run-primitive", "e9-run-primitive", "e10-run-primitive", "e10-call-carrier", "e11-run-primitive", "e11-call-carrier", "e12-run-primitive", "e12-call-carrier", "e13-run-primitive", "e13-call-carrier"}:
            sub.add_argument("--entry", required=True)
            sub.add_argument("--arguments", required=True)
        if name in {"e10-emit", "e11-emit", "e12-emit", "e13-emit"}:
            origin = sub.add_mutually_exclusive_group(required=True)
            origin.add_argument("--emitter")
            origin.add_argument("--emitter-carrier")
            sub.add_argument("--policy")
            if name == "e10-emit":
                sub.add_argument("--legacy", action="store_true")
            sub.add_argument("--mode", choices=("plain", "carrier"), required=True)
            sub.add_argument("--details", action="store_true")
        if name.startswith("e11-") and name != "e11-seed":
            sub.add_argument("--loader-capsule", required=True)
        if name.startswith("e12-") and name != "e12-inspect":
            sub.add_argument("--loader-capsule", required=True)
            if name != "e12-seed":
                sub.add_argument("--bytecode-generator", required=True)
        if name.startswith("e13-"):
            sub.add_argument("--verifier", required=True)
            if name != "e13-verify":
                sub.add_argument("--loader-capsule", required=True)
                sub.add_argument("--bytecode-generator", required=True)
        if name in {"e9-lower", "e9-run-primitive", "e9-run", "e9-compile",
                    "e10-lower", "e10-run-primitive", "e10-run", "e10-compile",
                    "e11-lower", "e11-run-primitive", "e11-run", "e11-compile",
                    "e12-lower", "e12-run-primitive", "e12-run", "e12-compile",
                    "e13-lower", "e13-run-primitive", "e13-run", "e13-compile"}:
            sub.add_argument("--policy", required=True)
        if name in {"e7-run", "e7-compile", "e7-probe", "e9-run", "e9-compile", "e10-run", "e10-compile", "e11-run", "e11-compile", "e12-run", "e12-compile", "e13-run", "e13-compile"}:
            sub.add_argument("--meta", required=True)
            sub.add_argument("--rules", required=True)
            sub.add_argument("--rewrite-fuel", type=int)
            sub.add_argument("--primitive-fuel", type=int)
        if name in {"e7-run", "e7-compile", "e9-run", "e9-compile", "e10-run", "e10-compile", "e11-run", "e11-compile", "e12-run", "e12-compile", "e13-run", "e13-compile"}:
            sub.add_argument("--transitions", type=int)
    args = parser.parse_args()
    try:
        value = dispatch(args)
        if args.out:
            write_json(args.out, value)
        else:
            sys.stdout.buffer.write(canonical(value) + b"\n")
    except (Rejected, OSError, UnicodeError) as error:
        diagnostic = {"status": "REFUSED", "code": getattr(error, "code", "INPUT_ERROR"),
                      "message": str(error)}
        sys.stderr.buffer.write(canonical(diagnostic) + b"\n")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

