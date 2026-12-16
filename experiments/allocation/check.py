"""Independent exact bounds computed from pairwise signatures, no SI scheduler."""
from functools import cache
from wave_inversion import check
from experiments.depth.replay import verifier


def validator(lines):
    whole = verifier(lines)

    @cache
    def exact(pool,current,left,depth):
        best = 0
        for p in range(12):
            cost = 1 if p//4==current else 3
            if cost>left:
                continue
            groups = split(pool,p)
            if len(groups)<2:
                continue
            score = sum(1 if len(g)==1 else
                        exact(g,p//4,left-cost,depth-1) if depth>1 else 0 for g in groups)
            best = max(best,score)
        return best

    @cache
    def split(pool,p):
        keys = dict.fromkeys(lines[i][p] for i in pool)
        return [tuple(i for i in pool if lines[i][p]==key) for key in keys]

    def validate(pool,current,left,mode,p,score,stats):
        if mode.startswith("cap") or mode=="three":
            expected = whole(pool,current,left,mode)
            check(expected==(p,score,stats["eligible"],stats["expanded"],stats["depth"]),"Bulk mismatch")
            return
        jobs,values,bonus,actions = [],[],[],[]
        possible = False
        for q in sorted(range(12),key=lambda j:(j//4!=current,j)):
            groups = split(pool,q)
            if len(groups)<2:
                continue
            possible = True
            fee = 1 if q//4==current else 3
            if fee>left:
                continue
            immediate = sum(len(g)==1 for g in groups)
            subtotal = immediate
            for g in groups:
                if len(g)==1:
                    continue
                floor = exact(g,q//4,left-fee,1)
                subtotal += floor
                if left-fee>=2:
                    jobs.append([q,g[0],len(g),floor])
                    bonus.append(exact(g,q//4,left-fee,2)-floor)
            actions.append((q,immediate,fee))
            values.append(subtotal)
        check(jobs==stats["jobs"] and len(jobs)==stats["eligible"],"Unexpected job inventory")
        cap = int(mode.removeprefix("gain").removeprefix("order"))
        active = [i for i,j in enumerate(jobs) if j[2]>j[3]]
        if mode.startswith("gain"):
            active.sort(key=lambda i:jobs[i][3]-jobs[i][2])
        selected,pending = active[:cap],active[cap:]
        check(stats["selected"]==selected and stats["pending"]==pending and
              stats["expanded"]==len(selected),"Queue order or cap mismatch")
        if not actions:
            check(score==0 and p==("budget" if possible else "ambiguous"),"Bad refusal")
            return
        ranks = []
        for (q,immediate,fee),base in zip(actions,values):
            value = base+sum(bonus[i] for i in selected if jobs[i][0]==q)
            ranks.append((-value,-immediate,fee,q))
        neg,_,_,best = min(ranks)
        if neg==0:
            best = "pending" if pending else "abstain"
        check(score==-neg and p==best,"Partial action score mismatch")
    return validate
