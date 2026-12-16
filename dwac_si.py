"""Run native DWAC routing for the SI roadmap and native bounded build cycles."""
from argparse import ArgumentParser
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import ModuleType
from zipfile import ZipFile

from si.bridge import HERE, read_json, sha, write_json

NAMES = ("four_mode_router", "north_star_self_development")
CHECKOUT = HERE.parent / "dwac"
LOCAL_PIN = ("2b721815111508f03ae8df4a02e54dfc95852371997cfde1de08e08b3cfa709b",
             "ee5690c63b5c1399f9e6487d2b8acffb5b9aa4650a44562725b7346e678ae6c3")
TAOX_PIN = "17369d5a2fea876df445a74ae1eb9b17c2de3882c5da5c9feba3d7a05955b066"
ARCHIVE_PARTS = ("feec830b66b404c243f3bb4c3d2c66706429c670a0f4c396dee6246d5363ee44",
                 "3a263528f474cd2e7d318157db38b65e08683c22d8df4f2315010759a497ab86")


def checked_modules(payloads, pins, source):
    modules = []
    for name, data, pin in zip(NAMES, payloads, pins, strict=True):
        if sha256(data).hexdigest() != pin:
            raise RuntimeError(f"Reviewed DWAC module differs: {name}")
        target = ModuleType(f"si_{source}_{name}")
        sys.modules[target.__name__] = target
        exec(compile(data, target.__name__, "exec"), target.__dict__)
        modules.append(target)
    return modules


def routes(router):
    phases = {
        "NORTH_STAR": {"direction_stability": .98, "breadth": .25, "bottleneck_centrality": .30,
                       "evidence_density": .62, "urgency": .10, "adjacent_work_count": 1},
        "NORTH_STAR_BURST": {"direction_stability": .95, "breadth": .52, "bottleneck_centrality": .65,
                             "evidence_density": .86, "urgency": .70, "adjacent_work_count": 8},
        "DEEP_DEVELOPMENT": {"breadth": .38, "bottleneck_centrality": .97, "evidence_density": .8,
                             "adjacent_work_count": 1, "direction_stability": .7, "urgency": .25},
        "WHOLE_ARTIFACT": {"breadth": .96, "artifact_pressure": .94, "bottleneck_centrality": .72,
                           "evidence_density": .83, "adjacent_work_count": 3},
    }
    result = {}
    for mode, values in phases.items():
        routed = router.FourDevelopmentModeRouter().route(router.FourModeSignal(**values))
        if routed.mode.value != mode:
            raise RuntimeError(f"Expected {mode}, got {routed.mode.value}")
        result[mode] = {"signals":values,"decision":asdict(routed)}
    return result


def command(*args, stdin=None, timeout=90):
    run = subprocess.run([sys.executable, "-B", *args], cwd=HERE, text=True, encoding="utf-8",
                         input=stdin, capture_output=True, timeout=timeout)
    if run.returncode:
        raise RuntimeError(f"SI command failed: {run.stderr}")
    return run.stdout


def cli_smoke():
    with TemporaryDirectory(prefix="si-accept-cli-") as temp:
        image = Path(temp) / "demo.json"
        command("-m","si","compile","examples/demo.si","--out",str(image))
        result = json.loads(command("-m","si","run",str(image),"--args",'[["s","z"],["s","z"]]'))
        if result["value"] != ["output",["s",["s","z"]],["candidate","contains-world"]]:
            raise RuntimeError("CLI run differs")
        dialogue = "\n".join([":surface",":load examples/demo.si",
                              ":evolve examples/extension.si derive-extension [\"test!\",\"new-tool\",\"OK\",\"NO\"]",
                              "(test! (ok R))",":rollback","(test! (ok R))",":circle 2 (圆 toggle on)",":quit",""])
        repl = command("-m","si","repl",stdin=dialogue)
        for value in ('["classified","OK","R"]','["test!",["ok","R"]]','"trace":["off","on"]'):
            if value not in repl:
                raise RuntimeError("REPL learner, rollback, or demand smoke failed")
        machine = json.loads(command("-m","si","machine","examples/unary-turing.json"))
        if machine["status"] != "HALTED":
            raise RuntimeError("Machine CLI did not halt")
        equation = json.loads(command("-m","si","run","evidence/equation-machine.json","--args",'["t"]'))
        if equation["value"] != ["cons", "t", "nil"]:
            raise RuntimeError("Generated equation machine did not run through the CLI")
        wave = json.loads(command("-m","si","run","evidence/wave-stencil.json"))
        expected_stencil = ["stencil",["int","z","z"],["int",["s","z"],"z"],
                            ["int",["s","z"],"z"],["int","z",["s","z"]]]
        if wave["value"] != expected_stencil:
            raise RuntimeError("Generated wave stencil did not run through the CLI")
        write_json(HERE / "evidence/cli-smoke.json", {"status":"PASS","cli":result,"machine":machine,
                                                    "repl":repl,"equationMachine":equation,"waveStencil":wave})


GOAL = "Unify exact linear algebra, graph, periodic string and minimum equations on the SI cycle"


def native_cycle(dwac, mode, callback, evidence_name, *, wave_inversion=False, evolution=False, fusion=False):
    evidence = HERE / "evidence" / evidence_name
    goal = ("Recover graph, boundary and wave propagation and regenerate a minimum SI mechanism"
            if wave_inversion else GOAL)
    if evolution:
        goal = "Replay and verify fifteen generations of adaptive SI observation rules"
    if fusion:
        goal = "Run native RCL feedback through SI generation and RL E13 differential validation"
    ai_review = evidence_name == "ai-review/report.json"
    online = evidence_name == "online/a1/report.json"
    adaptive = evidence_name == "online/a2/report.json"
    shift = evidence_name == "online/a3/report.json"
    regenerate = evidence_name == "online/a4/report.json"
    transfer = evidence_name == "online/a5/report.json"
    dynamic = evidence_name == "online/a6/report.json"
    design = evidence_name == "online/a7/report.json"
    horizon = evidence_name == "online/a8/report.json"
    depth = evidence_name == "online/a9/report.json"
    allocation = evidence_name == "online/a10/report.json"
    revalue = evidence_name == "online/a11/report.json"
    incremental = evidence_name == "online/a12/report.json"
    batch = evidence_name == "online/a13/report.json"
    routing = evidence_name == "online/a14/report.json"
    workload = evidence_name == "online/a15/report.json"
    sizing = evidence_name == "online/a16/report.json"
    reuse = evidence_name == "online/a17/report.json"
    rankcache = evidence_name == "online/a18/report.json"
    first_rank = evidence_name == "online/a19/report.json"
    artifact_load = evidence_name == "online/a20/report.json"
    lazy = evidence_name == "online/a21/report.json"
    bound = evidence_name == "online/a22/report.json"
    tail = evidence_name == "online/a23/report.json"
    retain = evidence_name == "online/a24/report.json"
    storage = evidence_name == "online/a25/report.json"
    feedback = evidence_name == "online/a26/report.json"
    if feedback:
        goal = "Audit SI online reuse learning, prior-only signals and equal-budget tails"
    elif storage:
        goal = "Audit SI adaptive storage, crossed equal budgets and repeated task tails"
    elif retain:
        goal = "Check SI cost-aware retention, repeated tail latency, peak memory and A23 parity"
    elif tail:
        goal = "Validate multi-call latency, CPU attribution and A22 decision parity"
    elif bound:
        goal = "Check SI first binding, safe reuse, warm stability and parity against A21"
    elif lazy:
        goal = "Validate on-demand E13, first use cost, fallback and decision parity against A20"
    elif artifact_load:
        goal = "Check trusted SI artifact load, startup costs, invalidation and decision parity"
    elif first_rank:
        goal = "Verify compiled SI first rank and matched cold and warm A18 comparisons"
    elif rankcache:
        goal = "Validate SI comparison invalidation, checkpoint parity and paired rerank latency"
    elif reuse:
        goal = "Reuse deep SI scores while preserving logical costs and resumable decisions"
    elif sizing:
        goal = "Schedule SI scoring batches by workload and audit paired P99 and resumability"
    elif workload:
        goal = "Measure structure-driven SI dispatch, cost, tails and checkpoint equivalence"
    elif routing:
        goal = "Verify SI planner selection, paired tail latency and checkpoint consistency"
    elif batch:
        goal = "Batch SI rank decisions and verify equivalence, resumption and paired latency"
    elif incremental:
        goal = "Maintain incremental SI priorities and compare every expansion to A11"
    elif revalue:
        goal = "Revalue SI challengers after every expansion and resume bounded planning"
    if allocation:
        goal = "Verify selective SI branch expansion, explicit pending jobs and matched caps"
    if depth:
        goal = "Verify SI stopping and resource-gated third-step planning against exact trees"
    if horizon:
        goal = "Separate the effect of singleton scoring and two-step SI planning"
    if design:
        goal = "Check SI excitation switches, mixed costs and exhaustive decision trees"
    if dynamic:
        goal = "Run SI rational minimax wave selection and verify ambiguity and extra excitation"
    if transfer:
        goal = "Transfer SI rule generation and rollback to partial graph-wave inversion"
    if regenerate:
        goal = "Regenerate SI guard from A3 failures and compare matched probes and parent rollback"
    if shift:
        goal = "Check sealed topology splits, parameter shifts and corrupted responses"
    if adaptive:
        goal = "Verify SI adaptive review on G50 and quantify out-of-model failures"
    if online:
        goal = "Verify budgeted G50 observations against independent rational replay"
    if ai_review:
        goal = "Learn a counterexample check and verify rejection of unfamiliar graph mechanisms"
    obs = dwac.Observation("SI-WITNESS", "language", "Generated mechanisms must execute with independently checked results",
                           .95, .92, .86, evidence=(evidence_name,))
    cand = dwac.BottleneckCandidate("SI-"+mode, "language", goal, .98, .90, .86, .9, .24, .16,
                                    evidence=(evidence_name,))
    policy = dwac.NorthStarSaturationPolicy(max_portfolio_size=1, alternate_modes=False,
                                            start_mode=dwac.DevelopmentMode(mode))
    loop = dwac.NorthStarAutonomousLoop(dwac.NorthStarSelfDevelopmentController(dwac.NorthStarSpec(goal)),
                                       max_cycles=1, saturation_policy=policy)

    def execute(decision):
        if decision.mode.value != mode:
            raise RuntimeError("Native controller changed the requested mode")
        callback()
        return dwac.CycleExecutionResult(dwac.CandidateState.CANDIDATE, ("evidence/" + evidence_name + "#" + sha(evidence),))

    def validate(decision, outcome):
        report = read_json(evidence)
        expected = "PASS_BOUNDED" if mode == "DEEP_DEVELOPMENT" else "PASS"
        if report["status"] != expected:
            return dwac.CycleExecutionResult(dwac.CandidateState.UNRESOLVED)
        if feedback:
            from experiments.feedback.replay import audit
            if audit() != report:
                raise RuntimeError("A26 replay mismatch")
        elif storage:
            from experiments.storage.replay import audit
            if audit() != report:
                raise RuntimeError("A25 replay mismatch")
        elif retain:
            from experiments.retain.replay import audit
            if audit() != report:
                raise RuntimeError("A24 replay mismatch")
        elif tail:
            from experiments.tail.replay import audit
            if audit() != report:
                raise RuntimeError("A23 replay mismatch")
        elif bound:
            from experiments.bound.replay import audit
            if audit() != report:
                raise RuntimeError("A22 replay mismatch")
        elif lazy:
            from experiments.lazy.replay import audit
            if audit() != report:
                raise RuntimeError("A21 replay mismatch")
        elif artifact_load:
            from experiments.artifact.replay import audit
            if audit() != report:
                raise RuntimeError("A20 replay mismatch")
        elif first_rank:
            from experiments.first_rank.replay import audit
            if audit() != report:
                raise RuntimeError("A19 replay mismatch")
        elif rankcache:
            from experiments.rankcache.replay import audit
            if audit() != report:
                raise RuntimeError("A18 replay mismatch")
        elif reuse:
            from experiments.reuse.replay import audit
            if audit() != report:
                raise RuntimeError("A17 replay mismatch")
        elif sizing:
            from experiments.sizing.replay import audit
            if audit() != report:
                raise RuntimeError("A16 replay mismatch")
        elif workload:
            from experiments.workload.replay import audit
            if audit() != report:
                raise RuntimeError("A15 replay mismatch")
        elif routing:
            from experiments.routing.replay import audit
            if audit() != report:
                raise RuntimeError("A14 replay mismatch")
        elif batch:
            from experiments.batch.replay import audit
            if audit() != report:
                raise RuntimeError("A13 replay mismatch")
        elif incremental:
            from experiments.incremental.replay import audit
            if audit() != report:
                raise RuntimeError("A12 replay mismatch")
        elif revalue:
            from experiments.revalue.replay import audit
            if audit() != report:
                raise RuntimeError("A11 replay mismatch")
        elif allocation:
            from experiments.allocation.replay import audit
            if audit() != report:
                raise RuntimeError("A10 replay mismatch")
        elif depth:
            from experiments.depth.replay import audit
            if audit() != report:
                raise RuntimeError("A9 replay mismatch")
        elif horizon:
            from experiments.horizon.replay import audit
            if audit() != report:
                raise RuntimeError("A8 replay mismatch")
        elif design:
            from experiments.design.replay import audit
            if audit() != report:
                raise RuntimeError("A7 replay mismatch")
        elif dynamic:
            from experiments.dynamic.replay import audit
            if audit() != report:
                raise RuntimeError("A6 replay mismatch")
        elif transfer:
            from experiments.transfer.replay import audit
            if audit() != report:
                raise RuntimeError("A5 replay mismatch")
        elif regenerate:
            from experiments.regenerate.replay import audit
            if audit() != report:
                raise RuntimeError("A4 replay mismatch")
        elif shift:
            from experiments.shift.replay import audit
            if audit() != report:
                raise RuntimeError("A3 replay mismatch")
        elif adaptive:
            from experiments.adaptive.replay import audit
            if audit() != report:
                raise RuntimeError("A2 replay mismatch")
        elif online:
            from experiments.online.replay import audit
            if audit() != report:
                raise RuntimeError("Online replay mismatch")
        elif ai_review:
            if any(sha(evidence.parent/name) != digest for name,digest in report["hashes"].items()):
                raise RuntimeError("Changed AI review evidence")
        elif fusion:
            from fusion import verify
            verify(report)
        elif evolution:
            from evolve15 import verify_chain
            if verify_chain() != sha(evidence):
                raise RuntimeError("Evolution report changed during replay")
        elif mode == "DEEP_DEVELOPMENT" and set(report["experiments"]) != {f"E{i}" for i in range(1,9)}:
            raise RuntimeError("Missing experiment")
        if wave_inversion:
            result = report["waveInversion"]
            if result["status"] != "PASS_BOUNDED_WAVE_INVERSION" or any(
                sha(HERE/"evidence"/filename) != digest for filename,digest in result["artifactSha256"].items()
            ):
                return dwac.CycleExecutionResult(dwac.CandidateState.UNRESOLVED)
        return dwac.CycleExecutionResult(dwac.CandidateState.CLOSED, outcome.evidence)

    observations, candidates = (obs,), (cand,)
    if mode == "WHOLE_ARTIFACT":
        domains = ("language", "interaction", "packaging")
        observations = tuple(dwac.Observation("SI-" + domain, domain, domain, .95, .92, .86,
                                              evidence=(evidence_name,)) for domain in domains)
        candidates = tuple(dwac.BottleneckCandidate("SI-" + domain, domain, GOAL,
                         .98, .90, .86, .9, .24, .16, evidence=(evidence_name,)) for domain in domains)
    receipt = loop.run(lambda i, past: (observations, candidates), execute, validate).to_dict()
    if receipt["status"] != "BOUNDED_COMPLETE" or receipt["cycles"][0]["state"] != "CLOSED":
        raise RuntimeError(f"DWAC ended before acceptance: {receipt['status']}")
    return receipt


def portfolios(dwac):
    controller = dwac.NorthStarSelfDevelopmentController(dwac.NorthStarSpec(GOAL))
    entries = [("SI-language", "language"), ("SI-inverse", "mathematics"), ("SI-machine", "machine"),
               ("SI-transfer", "world"), ("SI-rebuild", "compiler")]
    observations = [dwac.Observation(key+"-obs", domain, key, .94, .91, .87) for key,domain in entries]
    candidates = [dwac.BottleneckCandidate(key, domain, key, .98, .92, .88, .91, .21, .14)
                  for key,domain in entries]
    return {mode:controller.diagnose(observations,candidates,
                                    saturation_policy=dwac.NorthStarSaturationPolicy(max_portfolio_size=size)).to_dict()
            for mode,size in [("NORTH_STAR",1),("NORTH_STAR_BURST",5)]}


def main():
    parser = ArgumentParser()
    parser.add_argument("--dwac-source", type=Path, default=Path(os.environ.get("SI_DWAC_DIR",CHECKOUT)))
    parser.add_argument("--taox-zip", type=Path, default=HERE.parents[1] / "sources" / "TaoX-main.zip")
    parser.add_argument("--wave-inversion", action="store_true", help="Run only the native DWAC deep cycle")
    parser.add_argument("--evolve15", action="store_true")
    parser.add_argument("--fusion", action="store_true")
    parser.add_argument("--ai-review", action="store_true")
    experiments = parser.add_mutually_exclusive_group()
    experiments.add_argument("--online", action="store_true")
    experiments.add_argument("--adaptive", action="store_true")
    experiments.add_argument("--shift", action="store_true")
    experiments.add_argument("--regenerate", action="store_true")
    experiments.add_argument("--transfer", action="store_true")
    experiments.add_argument("--dynamic", action="store_true")
    experiments.add_argument("--design", action="store_true")
    experiments.add_argument("--horizon", action="store_true")
    experiments.add_argument("--depth", action="store_true")
    experiments.add_argument("--allocation", action="store_true")
    experiments.add_argument("--reuse-audit", action="store_true")
    experiments.add_argument("--feedback", action="store_true")
    experiments.add_argument("--feedback-audit", action="store_true")
    experiments.add_argument("--storage", action="store_true")
    experiments.add_argument("--storage-audit", action="store_true")
    experiments.add_argument("--retain", action="store_true")
    experiments.add_argument("--retain-warm", action="store_true")
    experiments.add_argument("--retain-audit", action="store_true")
    experiments.add_argument("--tail", action="store_true")
    experiments.add_argument("--tail-warm", action="store_true")
    experiments.add_argument("--tail-audit", action="store_true")
    experiments.add_argument("--bound", action="store_true")
    experiments.add_argument("--bound-warm", action="store_true")
    experiments.add_argument("--bound-audit", action="store_true")
    experiments.add_argument("--lazy", action="store_true")
    experiments.add_argument("--lazy-warm", action="store_true")
    experiments.add_argument("--lazy-audit", action="store_true")
    experiments.add_argument("--artifact-load", action="store_true")
    experiments.add_argument("--artifact-warm", action="store_true")
    experiments.add_argument("--artifact-audit", action="store_true")
    experiments.add_argument("--first-rank", action="store_true")
    experiments.add_argument("--first-rank-warm", action="store_true")
    experiments.add_argument("--first-rank-audit", action="store_true")
    experiments.add_argument("--rankcache", action="store_true")
    experiments.add_argument("--rankcache-audit", action="store_true")
    experiments.add_argument("--reuse", action="store_true")
    experiments.add_argument("--sizing", action="store_true")
    experiments.add_argument("--workload", action="store_true")
    experiments.add_argument("--routing", action="store_true")
    experiments.add_argument("--batch", action="store_true")
    experiments.add_argument("--incremental", action="store_true")
    experiments.add_argument("--revalue", action="store_true")
    options = parser.parse_args()
    result = {}
    if options.dwac_source.is_dir():
        parent=options.dwac_source / "structural_generation" / "dwac_structural"
        independent=checked_modules([(parent / f"{name}.py").read_bytes() for name in NAMES],LOCAL_PIN,"independent")
        result["independentDWAC"]={"routes":routes(independent[0]),"moduleSha256":dict(zip(NAMES,LOCAL_PIN))}
    else:
        independent=None
        result["independentDWAC"]={"status":"BLOCKED_MISSING_CHECKOUT"}
    if any((options.online, options.adaptive, options.shift, options.regenerate,
            options.transfer, options.dynamic, options.design, options.horizon, options.depth,
            options.allocation, options.revalue, options.incremental, options.batch, options.routing, options.workload, options.sizing, options.reuse, options.reuse_audit,
            options.rankcache, options.rankcache_audit, options.first_rank,
            options.first_rank_warm, options.first_rank_audit, options.artifact_load,
            options.artifact_warm, options.artifact_audit, options.lazy, options.lazy_warm, options.lazy_audit,
            options.bound, options.bound_warm, options.bound_audit,
            options.tail, options.tail_warm, options.tail_audit,
            options.retain, options.retain_warm, options.retain_audit,
            options.storage, options.storage_audit, options.feedback, options.feedback_audit)):
        if independent is None:
            raise RuntimeError("No pinned independent DWAC checkout")
        if options.feedback_audit:
            from experiments.feedback.replay import verify_archive as run, OUT
        elif options.feedback:
            from experiments.feedback.replay import run, OUT
        elif options.storage_audit:
            from experiments.storage.replay import verify_archive as run, OUT
        elif options.storage:
            from experiments.storage.replay import run, OUT
        elif options.retain_audit:
            from experiments.retain.runner import verify_archive as run, OUT
        elif options.retain_warm:
            from experiments.retain.runner import warm_trials as run, OUT
        elif options.retain:
            from experiments.retain.runner import run, OUT
        elif options.tail_audit:
            from experiments.tail.runner import verify_archive as run, OUT
        elif options.tail_warm:
            from experiments.tail.runner import warm_trials as run, OUT
        elif options.tail:
            from experiments.tail.runner import run, OUT
        elif options.bound_audit:
            from experiments.bound.runner import verify_archive as run, OUT
        elif options.bound_warm:
            from experiments.bound.runner import warm_trials as run, OUT
        elif options.bound:
            from experiments.bound.runner import run, OUT
        elif options.lazy_audit:
            from experiments.lazy.runner import verify_archive as run, OUT
        elif options.lazy_warm:
            from experiments.lazy.runner import warm_trials as run, OUT
        elif options.lazy:
            from experiments.lazy.runner import run, OUT
        elif options.artifact_audit:
            from experiments.artifact.runner import verify_archive as run, OUT
        elif options.artifact_warm:
            from experiments.artifact.runner import warm_trials as run, OUT
        elif options.artifact_load:
            from experiments.artifact.runner import run, OUT
        elif options.first_rank_audit:
            from experiments.first_rank.runner import verify_archive as run, OUT
        elif options.first_rank_warm:
            from experiments.first_rank.runner import warm_trials as run, OUT
        elif options.first_rank:
            from experiments.first_rank.runner import run, OUT
        elif options.rankcache_audit:
            from experiments.rankcache.runner import verify_archive as run, OUT
        elif options.rankcache:
            from experiments.rankcache.runner import run, OUT
        elif options.reuse_audit:
            from experiments.reuse.runner import verify_archive as run, OUT
        elif options.reuse:
            from experiments.reuse.runner import run, OUT
        elif options.sizing:
            from experiments.sizing.runner import run, OUT
        elif options.workload:
            from experiments.workload.runner import run, OUT
        elif options.routing:
            from experiments.routing.runner import run, OUT
        elif options.batch:
            from experiments.batch.runner import run, OUT
        elif options.incremental:
            from experiments.incremental.runner import run, OUT
        elif options.revalue:
            from experiments.revalue.runner import run, OUT
        elif options.allocation:
            from experiments.allocation.runner import run, OUT
        elif options.depth:
            from experiments.depth.runner import run, OUT
        elif options.horizon:
            from experiments.horizon.runner import run, OUT
        elif options.design:
            from experiments.design.runner import run, OUT
        elif options.dynamic:
            from experiments.dynamic.runner import run, OUT
        elif options.transfer:
            from experiments.transfer.runner import run, OUT
        elif options.regenerate:
            from experiments.regenerate.runner import run, OUT
        elif options.shift:
            from experiments.shift.runner import run, OUT
        elif options.adaptive:
            from experiments.adaptive.runner import run, OUT
        else:
            from experiments.online.runner import run, OUT
        name = (OUT/"report.json").relative_to(HERE/"evidence").as_posix()
        receipt = native_cycle(independent[1], "DEEP_DEVELOPMENT", run, name)
        (OUT/"dwac.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
        print(receipt["status"])
        return
    if options.ai_review:
        if independent is None:
            raise RuntimeError("No pinned independent DWAC checkout")
        receipt = native_cycle(independent[1],"DEEP_DEVELOPMENT",lambda:command("ai_review.py"),
                               "ai-review/report.json")
        (HERE/"evidence/ai-review/dwac.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
        print(receipt["status"])
        return
    if options.fusion:
        if independent is None:
            raise RuntimeError("No pinned independent DWAC checkout")
        receipt = native_cycle(independent[1],"DEEP_DEVELOPMENT",lambda:command("fusion.py",timeout=420),
                               "fusion/report.json",fusion=True)
        (HERE/"evidence/fusion/dwac.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
        print(receipt["status"])
        return
    if options.evolve15:
        if independent is None:
            raise RuntimeError("No pinned independent DWAC checkout")
        receipt = native_cycle(independent[1],"DEEP_DEVELOPMENT",lambda:command("evolve15.py"),
                               "evolution15/report.json",evolution=True)
        (HERE/"evidence/evolution15/dwac.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
        print(receipt["status"])
        return
    if options.wave_inversion:
        if independent is None:
            raise RuntimeError("No pinned independent DWAC checkout")
        receipt = native_cycle(independent[1],"DEEP_DEVELOPMENT",lambda:command("acceptance.py"),
                               "acceptance.json",wave_inversion=True)
        result.update({"status":"PASS_BOUNDED","cycle":receipt,"mode":"DEEP_DEVELOPMENT",
                       "executionBoundary":"Native independent DWAC scheduled and verified the local replay"})
        (HERE/"evidence/wave-inversion-dwac.json").write_text(
            json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
        print(json.dumps({"status":result["status"],"mode":result["mode"],"cycle":receipt["status"]}))
        return
    if options.taox_zip.is_file():
        if sha(options.taox_zip)!=TAOX_PIN:
            raise RuntimeError("TaoX archive pin differs")
        with ZipFile(options.taox_zip) as archive:
            taox=checked_modules([archive.read(f"TaoX-main/structural_generation/dwac_structural/{n}.py") for n in NAMES],
                                 ARCHIVE_PARTS,"taox")
        result["taox"]={"routes":routes(taox[0]),"archiveSha256":TAOX_PIN}
    else:
        taox=None
        result["taox"]={"status":"BLOCKED_MISSING_ARCHIVE"}
    if independent is None and taox is None:
        raise RuntimeError("No pinned native DWAC or TaoX source")
    active=(independent or taox)[1]
    result["portfolios"]=portfolios(active)
    result["implementationCycles"]={
        "DEEP_DEVELOPMENT":native_cycle(active,"DEEP_DEVELOPMENT",lambda:command("acceptance.py"),"acceptance.json"),
        "WHOLE_ARTIFACT":native_cycle(active,"WHOLE_ARTIFACT",cli_smoke,"cli-smoke.json")}
    result["executionBoundary"]="Native controllers scheduled and validated local Codex-authored callbacks"
    result["status"]="PASS_BOUNDED"
    (HERE/"evidence/dwac.json").write_text(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"status":result["status"],"cycles":[v["status"] for v in result["implementationCycles"].values()]}))


if __name__ == "__main__":
    main()
