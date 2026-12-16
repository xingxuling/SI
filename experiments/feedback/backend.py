"""Online SI feedback for compressed, session-local pure results."""
from hashlib import sha256
from sys import getsizeof
import json
import zlib
from time import perf_counter_ns as clock
from .rules import FILE,SOURCE,sha
from experiments.storage import backend as storage
from experiments.compact24 import Compact,compress
from rl.e8_runtime import check_data
from rl.e9_machine import MAX_FUEL

PIN = "940db8db745c378f1a1cd161613d755dae3a41d60a40ec6bbdf4f486eff254c8"
RESERVE = 16384
DELTA = {"raise":4,"reduce":-4,"same":0}


def updates():
    with FILE.open("rb") as stream:
        data = stream.read(16384)
    if sha256(data).hexdigest()!=PIN:
        return None
    obj = json.loads(data)
    return obj["updates"] if obj["source"]==sha(SOURCE) else None


class Feedback(Compact):
    def __init__(self,original,law,learning=True):
        super().__init__(original.inner,original.entry,original.rules)
        self.law = law
        self.learning = learning

    def clear(self):
        super().clear()
        # Charge a fixed allowance within the same byte budget for learner state.
        self.used = self.peak = RESERVE
        self.states = ["neutral"]*24
        self.offsets = [0]*24
        self.events = dict(loss=0,flat=0,gain=0,windfall=0)
        self.changes = self.overrides = self.saved_ns = self.fill_ns = 0

    def learn(self,group,event):
        self.events[event] += 1
        if not self.learning:
            return
        old = self.states[group]
        new = self.law[old+"/"+event]
        if new!=old:
            self.changes += 1
            self.states[group] = new
            self.offsets[group] = DELTA[self.law[new+"/price"]]

    def admit_timed(self,key,result,elapsed,tick):
        value = compress(result["value"])
        size = getsizeof(key)+getsizeof(value)+288
        fuel = result["primitiveFuel"]
        group = min(7,max(0,fuel.bit_length()-5))*3 + (size>512) + (size>1024)
        if size+RESERVE>self.budget or not self.capacity:
            self.skips += 1
            return
        # Score all residents with current learned offsets, not stale insertion prices.
        self.age = self.misses//96
        score = self.priority(fuel,0,size)
        if self.used+size>self.budget or len(self.cache)>=self.capacity:
            victims = []
            released = 0
            offsets = self.offsets
            for k,r in sorted(self.cache.items(),key=lambda pair:pair[1][0]+offsets[pair[1][6]]):
                reject = r[0]+offsets[r[6]] > score+offsets[group]
                self.overrides += int(reject!=(r[0]>score))
                if reject:
                    self.skips += 1
                    return
                victims.append(k)
                released += r[1]
                if self.used-released+size<=self.budget:
                    break
            for k in victims:
                old = self.cache.pop(k)
                self.evictions += 1
                self.used -= old[1]
                if not old[2]:
                    self.learn(old[6],"loss")
        # Debit the lookup and insertion cost against the first observed reuse.
        overhead = max(0,clock()-tick-elapsed)
        self.cache[key] = (score,size,0,value,fuel,result["artifactRoot"],group,elapsed,overhead)
        self.used += size
        self.peak = max(self.peak,self.used)

    def run(self,args,entry,fuel=100_000):
        if (type(entry) is not str or entry!=self.entry or type(args) is not list
                or len(args)!=1 or type(fuel) is not int or not 0<=fuel<=MAX_FUEL):
            return self.inner.run(args,entry,fuel)
        tick = clock()
        check_data(args[0])
        key = compress(args[0])
        record = self.cache.get(key)
        if record is None:
            self.misses += 1
            begin = clock()
            result = self.inner.run(args,entry,fuel)
            elapsed = clock()-begin
            self.admit_timed(key,result,elapsed,tick)
            self.fill_ns += clock()-tick-elapsed
            return result
        _,size,hits,value,used,digest,group,elapsed,debit = record
        if fuel<used:
            return self.inner.run(args,entry,fuel)
        self.cache[key] = (self.priority(used,hits+1,size),size,hits+1,value,used,digest,group,elapsed,0)
        self.cache.move_to_end(key)
        self.counts[entry] += 1
        self.hits += 1
        output = json.loads(zlib.decompress(value).decode("utf8","surrogatepass"))
        # Avoid allowing a single descheduled miss to dominate the feedback.
        gain = min(elapsed,20_000_000)-(clock()-tick)-debit
        self.saved_ns += gain
        event = "loss" if gain<=0 else "flat" if gain<50000 else "gain" if gain<1000000 else "windfall"
        self.learn(group,event)
        return dict(status="EXECUTED",value=output,primitiveFuel=used,artifactRoot=digest)


def load(path,trusted,mode="a26"):
    if mode not in ("a26","frozen"):
        return storage.load(path,trusted,mode)
    env,policy,info = storage.load(path,trusted,"a24")
    if info["route"]!="compact":
        return env,policy,info
    tick = clock()
    try:
        law = updates()
    except OSError:
        law = None
    if law is None:
        return env,policy,dict(info,feedbackCheck=clock()-tick)
    env = (*(Feedback(e,law,mode=="a26") for e in env[:2]),*env[2:])
    return env,policy,dict(info,route=mode,feedback=clock()-tick)
