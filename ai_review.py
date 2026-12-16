"""Learn a verification probe and a permutation-invariant class from one labeled failure."""
from collections import Counter
from itertools import combinations, combinations_with_replacement, permutations
import json
import subprocess

from fusion import OUT as BASE, COMPILER, BOOT, VM, check, verify
from si.bridge import HERE, read_json, write_json, sha
from si.core import Session, compile_generated
from four_equations import items
from rl.e4_source import linked
from wave_inversion import reference_matrix

OUT = HERE / "evidence/ai-review"
LABELS = "abcd"
PROBES = {f"pulse-{b}-read-{a}":(i,j) for i,j in combinations_with_replacement(range(4),2)
          for a,b in [(LABELS[i],LABELS[j])]}


def signature(matrix):
    return "".join(str(int(2*matrix[i][j])) for i,j in PROBES.values())


def graph_response(edges):
    # Free endpoints, squared Courant number 1/2. Integer responses to amplitude two.
    return "".join(str(4-sum(a in edge for edge in edges)) if a == b else
                   str(int((a,b) in edges)) for a,b in combinations_with_replacement(LABELS,2))


def renamed(sample, permutation):
    values = dict(zip(combinations_with_replacement(LABELS,2),sample,strict=True))
    return "".join(values[tuple(sorted((permutation[i],permutation[j])))] for i,j in PROBES.values())


def reading(sample):
    return linked([["reading",p,"r"+v] for p,v in zip(PROBES,sample,strict=True)])


def native_check(probe, examples, label):
    # Compile the learned finite guards into RCL and exhaustively check the small domains.
    expr = '"unknown"'
    for sample in examples:
        expr = f'choose((v == "s{sample}"), "{label}", {expr})'
    lines = ["reality SIReview {",
             f'  reckon review(x : Text, y : Text) -> Text = choose((x == y), "accept", "{probe}")',
             f'  reckon recognize(v : Text) -> Text = {expr}']
    for a in range(4):
        for b in range(4):
            lines.append(f'  facet check.p{a}{b} : Text = review("r{a}", "r{b}")')
    return lines


def run():
    OUT.mkdir(exist_ok=True)
    report = read_json(BASE/"report.json")
    verify(report)
    parent = read_json(BASE/"g50.json")
    state = json.loads(subprocess.check_output([VM,BASE/"g50.rbc"],timeout=30))["state"]
    check(state == parent["native"]["state"],"Parent execution changed")
    table = {tuple(path):state[f"probe.p{i}"] for i,path in enumerate(parent["inputs"])}
    known = {}
    for row in read_json(BASE/"identifications.json"):
        record = row["model"]
        key = (record["edges"],record["boundary"],record["twiceCourantSquared"])
        known[tuple(row["answers"])] = signature(reference_matrix(LABELS,key))

    def predict(sample):
        path = ()
        used = set()
        values = dict(zip(PROBES,sample,strict=True))
        while table[path] != "stop":
            p = table[path]
            used.add(p)
            path += ("r"+values[p],)
        return known.get(path),used

    session = Session()
    trainer = session.adopt(session.build((HERE/"examples/ai-review.si").read_text(encoding="utf-8")))
    seed = graph_response({("a","b"),("a","c"),("a","d")})
    augmented = sorted({renamed(seed,p) for p in permutations(LABELS)})
    conflicts = []
    for sample in augmented:
        predicted,_ = predict(sample)
        check(predicted and predicted != sample,"Expected an incorrect closed-set prediction")
        conflicts.append(["conflict",reading(sample),reading(predicted)])
    learned = session.run([linked(conflicts),linked(list(PROBES))],"learn")
    choices = items(learned["value"])
    check(len(choices)==1,"Expected a unique common distinguishing probe")
    probe = choices[0]
    label = "star"
    images = {}
    for entry, arguments in (("emit-check",[probe]),("emit-memory",[label,linked(["s"+x for x in augmented])])):
        program = session.run(arguments,entry)["value"]
        image = compile_generated(session.backend,program,{"trainer":trainer["imageRoot"],"seed":seed})
        images[program[1]] = session.adopt(image)
        write_json(OUT/f"{program[1]}.json",image)
        session.adopt(trainer)

    groups = {"known":sorted(known.values()),"seed":[seed],"renamed":[],"outside":[]}
    edges = list(combinations(LABELS,2))
    for count in range(3,7):
        for subset in combinations(edges,count):
            reached = {"a"}
            for _ in LABELS:
                for a,b in subset:
                    if a in reached or b in reached:
                        reached.update((a,b))
            if len(reached) != 4:
                continue
            sample = graph_response(subset)
            if sample in known.values() or sample == seed:
                continue
            groups["renamed" if count == 3 else "outside"].append(sample)
    check([len(v) for v in groups.values()] == [54,1,3,19],"Unexpected family sizes")
    samples = [x for group in groups.values() for x in group]
    lines = native_check(probe,augmented,label)
    lines.extend(f'  facet memory.p{i} : Text = recognize("s{x}")' for i,x in enumerate(samples))
    source,code = OUT/"review.rcl",OUT/"review.rbc"
    source.write_text("\n".join([*lines,"}",""]),encoding="utf-8")
    subprocess.run([COMPILER,BOOT,source,code],check=True,timeout=60,capture_output=True)
    native = json.loads(subprocess.check_output([VM,code],timeout=30))["state"]
    for i in range(4):
        for j in range(4):
            answer = session.backend.run(images["review"]["artifact"],"review",[f"r{i}",f"r{j}"])["value"]
            expected = "accept" if i==j else probe
            check(native[f"check.p{i}{j}"] == expected and answer == ("accept" if i==j else ["inspect",probe]),
                  "Guard differential failed")
    memory = {}
    for i,sample in enumerate(samples):
        answer = session.backend.run(images["recognize"]["artifact"],"recognize",["s"+sample])["value"]
        check(answer == native[f"memory.p{i}"] == (label if sample in augmented else "unknown"),
              "Memory differential failed")
        memory[sample] = answer
    results, strict = {}, {}
    for group, batch in groups.items():
        counts = Counter()
        full = Counter()
        for sample in batch:
            predicted, used = predict(sample)
            counts["initialProbes"] += len(used)
            counts["baselineWrong"] += int(predicted is not None and predicted != sample)
            if predicted is None:
                full["unknown"] += 1
            else:
                for idx,p in enumerate(PROBES):
                    if p in used:
                        continue
                    if native[f"check.p{predicted[idx]}{sample[idx]}"] != "accept":
                        full[memory[sample]] += 1
                        break
                else:
                    full["correct" if predicted == sample else "wrong"] += 1
            full["finalProbes"] += len(used) if predicted is None else len(PROBES)
            if predicted is not None:
                idx = list(PROBES).index(probe)
                used.add(probe)
                if native[f"check.p{predicted[idx]}{sample[idx]}"] == "accept":
                    outcome = "correct" if predicted==sample else "wrong"
                else:
                    used.update(PROBES)
                    outcome = memory[sample]
            else:
                outcome = "unknown"
            counts[outcome] += 1
            counts["finalProbes"] += len(used)
        results[group] = dict(counts)
        strict[group] = dict(full)
    check(results["known"]["correct"] == 54 and results["renamed"]["star"] == 3,"Regression")
    check(strict["outside"]["unknown"] == 19 and strict["known"]["correct"] == 54
          and strict["renamed"]["star"] == 3, "Full verification failed")
    evidence = {"status":"PASS_BOUNDED","probe":probe,"seed":seed,"augmented":augmented,"results":results,
                "strict":strict,"trainer":sha(HERE/"examples/ai-review.si"),"driver":sha(HERE/"ai_review.py"),
                "native":native,"parent":sha(BASE/"g50.rbc"),"hashes":{name:sha(OUT/name)
                for name in ["review.rcl","review.rbc","review.json","recognize.json"]}}
    write_json(OUT/"report.json",evidence)
    print(json.dumps({"single":results,"strict":strict}))


if __name__ == "__main__":
    run()
