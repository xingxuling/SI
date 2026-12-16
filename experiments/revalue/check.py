"""Independently enumerate exact continuation values and verify every SI choice."""
from functools import cache
from wave_inversion import check
from experiments.allocation.check import validator as static_validator


def validator(lines):
    static = static_validator(lines)

    @cache
    def groups(pool,p):
        return [tuple(i for i in pool if lines[i][p]==v)
                for v in dict.fromkeys(lines[i][p] for i in pool)]

    @cache
    def value(pool,cur,left,depth):
        if len(pool)==1:
            return 1
        if not left or not depth:
            return 0
        return max([0]+[sum(value(g,p//4,left-fee,depth-1) for g in groups(pool,p))
                        for p in range(12) for fee in [1+2*(p//4!=cur)]
                        if fee<=left and len(groups(pool,p))>1])

    def validate(pool,cur,left,mode,action,score,stats):
        if not mode.startswith("live"):
            return static(pool,cur,left,mode,action,score,stats)
        cap = int(mode[4:])
        jobs,rows = [],{}
        possible = False
        for p in sorted(range(12),key=lambda q:(q//4!=cur,q)):
            parts = groups(pool,p)
            if len(parts)<2:
                continue
            possible = True
            rest = left-1-2*(p//4!=cur)
            if rest<0:
                continue
            lo = hi = 0
            for part in parts:
                floor = value(part,p//4,rest,1)
                lo += floor
                if rest>=2 and floor<len(part):
                    exact = value(part,p//4,rest,2)
                    jobs.append((p,len(part)-floor,exact,floor))
                    hi += len(part)
                else:
                    hi += floor
            rows[p] = [lo,hi,sum(len(g)==1 for g in parts)]
        check(stats["eligible"]==len(jobs),"Different branch inventory")
        if not rows:
            check(action==("budget" if possible else "ambiguous") and not stats["history"],"No split")
            return
        def rank(p,upper=False):
            return (rows[p][int(upper)],rows[p][2],int(p//4==cur),-p)
        def pick():
            leader = max(rows,key=rank)
            base = rows[leader][0]
            challengers = [q for q in rows if rank(q,True)>rank(leader) and (not base or q!=leader)]
            if not challengers:
                check(leader==max(rows,key=lambda q:(exact_final[q],*rank(q)[1:])) or
                      (base==0 and max(exact_final.values())==0),"Invalid certificate")
                return leader if base else "abstain",base,None,None
            q = max(challengers,key=lambda p:rank(p,True))
            j = max((i for i in unspent if jobs[i][0]==q),key=lambda i:(jobs[i][1],-i))
            return leader if base else "pending",base,q,j

        exact_final = {q:r[0]+sum(v-b for p,_,v,b in jobs if p==q) for q,r in rows.items()}
        unspent = set(range(len(jobs)))
        for a,v,p,i,result in stats["history"]:
            check(pick()==(a,v,p,i) and result==jobs[i][2],"Stale priority or score")
            unspent.remove(i)
            _,gap,_,floor = jobs[i]
            rows[p][0] += result-floor
            rows[p][1] -= floor+gap-result
        a,v,_,j = pick()
        n = len(stats["history"])
        check(n==stats["expanded"]<=cap and (j is None or n==cap),"Quota mismatch")
        check((a,v,j)==(action,score,stats["next"]),"Wrong final action")
        check(stats["pending"]==(sorted(unspent) if j is not None else []) and
              stats["pruned"]==(sorted(unspent) if j is None else []),"Lost work")
    return validate
