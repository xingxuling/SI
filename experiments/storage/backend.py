"""Matched JSON / zlib and LRU / SI arms plus adaptive per-call storage."""
import json
import zlib
from hashlib import sha256
from sys import getsizeof
from time import perf_counter_ns as clock
from .rules import FILE,SOURCE,sha
from experiments.compact24 import Compact,compact_load
from experiments.retain.backend import Retain,load as retain,tail,check_data,MAX_FUEL

PIN = "0003b47f0b61824dda5af0c7d1247daaa00787ca5089baff32ad1e1684c0d2b4"


def choices():
    with FILE.open("rb") as stream:
        data = stream.read(16384)
    if sha256(data).hexdigest()!=PIN:
        return None
    obj = json.loads(data)
    return obj["choices"] if obj["source"]==sha(SOURCE) else None


def raw(value):
    return json.dumps(value,ensure_ascii=False,separators=(",",":")).encode("utf8","surrogatepass")


def band(n):
    return "small" if n<128 else "medium" if n<512 else "large"


class LRU:
    def priority(self,fuel,hits,size):
        # Stable ties in Retain.admit give oldest-first eviction.
        return 0


class ZipLRU(LRU,Compact):
    pass


class Plain(Retain):
    def run(self,args,entry,fuel=100_000):
        if (type(entry) is not str or entry!=self.entry or type(args) is not list
                or len(args)!=1 or type(fuel) is not int or not 0<=fuel<=MAX_FUEL):
            return self.inner.run(args,entry,fuel)
        check_data(args[0])
        key = self.key(raw(args[0]))
        record = self.cache.get(key)
        if record is None:
            self.misses += 1
            result = self.inner.run(args,entry,fuel)
            self.store(key,result)
            return result
        _,size,hits,value,used,digest = record
        if fuel<used:
            return self.inner.run(args,entry,fuel)
        self.cache[key] = (self.priority(used,hits+1,size),size,hits+1,value,used,digest)
        self.cache.move_to_end(key)
        self.counts[entry] += 1
        self.hits += 1
        return dict(status="EXECUTED",value=json.loads(self.unpack(value).decode("utf8","surrogatepass")),
                    primitiveFuel=used,artifactRoot=digest)

    def key(self,data):
        return data

    def unpack(self,data):
        return data

    def store(self,key,result):
        self.admit(key,dict(result,value=raw(result["value"])))


class PlainLRU(LRU,Plain):
    pass


class Adaptive(Plain):
    def clear(self):
        super().clear()
        self.raw_count = self.zip_count = self.deferred = 0

    def key(self,data):
        action = self.table["key/unknown/"+band(len(data))+"/open"]
        return zlib.compress(data,1) if action=="zip" else data

    def unpack(self,data):
        return zlib.decompress(data) if data.startswith(b"x") else data

    def store(self,key,result):
        # Exact JSON arrays/strings and level-one zlib streams have disjoint headers.
        fuel = result["primitiveFuel"]
        data = raw(result["value"])
        size = getsizeof(key)+getsizeof(data)+288
        pressure = "full" if len(self.cache)>=self.capacity or self.used+size>self.budget else "open"
        cost = "cheap" if fuel<128 else "costly"
        action = self.table["/".join(("value",cost,band(len(data)),pressure))]
        if action=="recompute":
            self.skips += 1
            self.deferred += 1
            return
        if action=="zip":
            data = zlib.compress(data,1)
        size = getsizeof(key)+getsizeof(data)+288
        if size>self.budget or self.capacity<1:
            self.skips += 1
            return
        # Slowly age priorities without changing logical instruction accounting.
        self.age = self.misses//64
        score = self.priority(fuel,0,size)
        if self.used+size>self.budget or len(self.cache)>=self.capacity:
            victims = []
            released = 0
            for k,record in sorted(self.cache.items(),key=lambda p:p[1][0]):
                price = "lower" if score<record[0] else "other"
                if self.table["victim/"+price+"/"+band(size)+"/full"]=="recompute":
                    self.skips += 1
                    return
                victims.append(k)
                released += record[1]
                if self.used-released+size<=self.budget:
                    break
            for k in victims:
                self.used -= self.cache.pop(k)[1]
                self.evictions += 1
        self.cache[key] = (score,size,0,data,fuel,result["artifactRoot"])
        self.used += size
        self.peak = max(self.peak,self.used)
        self.zip_count += int(action=="zip")
        self.raw_count += int(action=="raw")


def load(path,trusted,mode="a25"):
    if mode=="a23":
        return tail.load(path,trusted)
    if mode=="a24":
        return compact_load(path,trusted)
    cls = {"plainLRU":PlainLRU,"plainSI":Plain,"zipLRU":ZipLRU,"a25":Adaptive}[mode]
    env,policy,info = retain(path,trusted)
    if info["route"]!="retain":
        return env,policy,info
    tick = clock()
    if cls is Adaptive:
        try:
            table = choices()
        except OSError:
            table = None
        if table is None:
            return env,policy,dict(info,storage=clock()-tick)
    env = (*(cls(e.inner,e.entry,e.rules) for e in env[:2]),*env[2:])
    if cls is Adaptive:
        env[0].table = env[1].table = table
    return env,policy,dict(info,route=mode,storage=clock()-tick)
