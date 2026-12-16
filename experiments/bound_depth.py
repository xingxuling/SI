"""A22 supplemental coverage only. No changes to the locked timing cohort."""
import subprocess
import sys
from tempfile import TemporaryDirectory
from pathlib import Path

from experiments.bound.bench import PLAN, FILE, OUT, start, reference, protocol
from experiments.first_rank.selector import measure
from experiments.rankcache.advance import advance
from experiments.revalue.check import validator
from si.bridge import read_json, write_json, root
from wave_inversion import check


def exercise():
    protocol()
    plan = dict(PLAN, slots=[0,1,4,11])
    arms = [start(m,PLAN["artifact"])[0] for m in PLAN["modes"]]
    saved, expected, depths = {}, {}, {}
    for name,lines in reference(plan)[2].items():
        verify = validator(lines)
        for prefix in plan["prefixes"]:
            groups = {}
            for i,line in enumerate(lines):
                groups.setdefault(tuple(line[q] for q in prefix),[]).append(i)
            for pool in groups.values():
                if len(pool)<4:
                    continue
                args = lines,pool,0,list(range(len(prefix),12)),5
                ref = measure("a19",*arms[0],args)
                n = len(ref[4]["history"])
                if n<=8:
                    continue
                got = measure("a19",*arms[1],args)
                check(all(ref[i]==got[i] for i in (0,1,3,4)),"Supplemental drift")
                verify(tuple(pool),0,5,"live48",*got[0])
                key = ref[3]["contextRoot"]
                states = [ref[3],got[3]]
                for step in range(1,n+1):
                    states = [advance(s,e,rank,state,1,key)
                              for (s,e,_,rank),state in zip(arms,states)]
                    check(states[0]==states[1],"Step mismatch")
                    if step==8:
                        saved[key] = states[1]
                check(states[1]==ref[4],"Incremental mismatch")
                expected[key] = ref[4]
                depths[key] = dict(name=name, prefix=prefix, steps=n, fuel=ref[1]["fuel"])
    check(saved and len(saved)==len(expected),"Missing deep checkpoint")
    digest = root("a18-bundle",saved)
    with TemporaryDirectory() as tmp:
        source,target = Path(tmp)/"saved.json",Path(tmp)/"result.json"
        write_json(source,saved)
        subprocess.run([sys.executable,"-B","-m","experiments.bound.resume",str(source),
                        str(target),digest,"40",str(FILE),PLAN["artifact"]],check=True)
        check(read_json(target)==expected,"Cross-process restore mismatch")
    return dict(slots=plan["slots"],remaining=5,minPool=4,depths=depths,snapshot=digest,
                final=root("a18-bundle",expected),timed=False)


if __name__=="__main__":
    report = exercise()
    path = OUT/"supplement.json"
    if path.exists():
        check(report==read_json(path),"Supplement changed")
    else:
        write_json(path,report)
    print("A22 deep resumes",len(report["depths"]))
