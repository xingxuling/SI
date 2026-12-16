"""Finite decision tree optimum with uniform target weight; only small budgets."""
from functools import cache


def optimizer(lines):
    @cache
    def solve(pool, current, available, left):
        # Minimize negative singletons first, then total future spend.
        best = (-int(len(pool)==1),0,None)
        if len(pool)==1 or left==0:
            return best
        for p in available:
            fee = 1+2*(p//4!=current)
            if fee>left:
                continue
            groups = {}
            for i in pool:
                groups.setdefault(lines[i][p],[]).append(i)
            if len(groups)==1:
                # A constant read can be deleted. Direct switching never costs more.
                continue
            rest = tuple(q for q in available if q!=p)
            branches = [solve(tuple(part),p//4,rest,left-fee) for part in groups.values()]
            score = (sum(x[0] for x in branches),fee*len(pool)+sum(x[1] for x in branches))
            if score<best[:2]:
                best = (*score,p)
        return best
    return solve
