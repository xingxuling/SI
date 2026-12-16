"""A24: charge resident bytes and rank pure results using compiled SI rules."""
from hashlib import sha256
import json
from sys import getsizeof
from time import perf_counter_ns as clock
from .rules import TABLE, SOURCE, sha
from experiments.tail import backend as tail
from rl.e8_runtime import check_data, freeze, thaw
from rl.e9_machine import MAX_FUEL

PIN = "8a93b662898465a73fce07869251e0fae9ac8ae520900d46a2b4dc36290d0118"


def prices():
    with TABLE.open("rb") as f:
        raw = f.read(16384)
    if sha256(raw).hexdigest()!=PIN:
        return None
    data = json.loads(raw)
    return data["prices"] if data["source"]==sha(SOURCE) else None


def weight(value):
    if type(value) is tuple:
        return getsizeof(value)+sum(map(weight,value))
    return getsizeof(value)


class Retain(tail.Memo):
    def __init__(self, executor, entry, rules, budget=384*1024):
        super().__init__(executor,entry)
        self.rules = rules
        self.budget = budget
        self.clear()

    def clear(self):
        super().clear()
        self.used = self.peak = self.evictions = self.skips = self.age = 0

    def priority(self, fuel, hits, size):
        work = min(12,fuel.bit_length())
        band = min(7,max(0,size.bit_length()-9))
        return self.age+self.rules[32*work+8*min(3,hits)+band]

    def admit(self,key,result):
        value = freeze(result["value"])
        # Fixed allowance for the index and metadata. Physical peaks measured separately.
        size = getsizeof(key)+weight(value)+288
        fuel = result["primitiveFuel"]
        score = self.priority(fuel,0,size)
        if size>self.budget or self.capacity<1:
            self.skips += 1
            return
        if self.used+size>self.budget or len(self.cache)>=self.capacity:
            # Plan eviction before mutation. Equal priorities favor the newer item.
            victims = []
            released = 0
            for k,record in sorted(self.cache.items(),key=lambda pair:pair[1][0]):
                if record[0]>score:
                    self.skips += 1
                    self.age += 1
                    return
                victims.append(k)
                released += record[1]
                if self.used-released+size<=self.budget:
                    break
            for k in victims:
                old = self.cache.pop(k)
                self.used -= old[1]
                self.evictions += 1
        self.cache[key] = (score,size,0,value,fuel,result["artifactRoot"])
        self.used += size
        self.peak = max(self.peak,self.used)

    def run(self,args,entry,fuel=100_000):
        if (type(entry) is not str or entry!=self.entry or type(args) is not list
                or len(args)!=1 or type(fuel) is not int or not 0<=fuel<=MAX_FUEL):
            return self.inner.run(args,entry,fuel)
        check_data(args[0])
        # Only exact lists and strings pass check_data. Their repr is unambiguous.
        key = repr(args[0])
        record = self.cache.get(key)
        if record is not None:
            _,size,hits,value,used,root = record
            if fuel<used:
                return self.inner.run(args,entry,fuel)
            self.cache[key] = (self.priority(used,hits+1,size),size,hits+1,value,used,root)
            self.cache.move_to_end(key)
            self.counts[entry] += 1
            self.hits += 1
            return dict(status="EXECUTED",value=thaw(value),primitiveFuel=used,artifactRoot=root)
        self.misses += 1
        result = self.inner.run(args,entry,fuel)
        self.admit(key,result)
        return result


def load(path,trusted):
    env,policy,info = tail.load(path,trusted)
    if info["route"]=="fallback":
        return env,policy,info
    tick = clock()
    try:
        rules = prices()
    except OSError:
        rules = None
    if rules is None:
        return env,policy,dict(info,ruleCheck=clock()-tick)
    env = (*(Retain(e.inner,e.entry,rules) for e in env[:2]),*env[2:])
    return env,policy,dict(info,route="retain",ruleCheck=clock()-tick)
