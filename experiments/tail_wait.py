"""Supplemental multi-call batch clocks. No subtractions per short request."""
from time import thread_time_ns, perf_counter_ns
from si.bridge import read_json, write_json
from wave_inversion import check
from experiments.tail.profile import multiple
from experiments.tail.bench import FILE, OUT, PLAN, MODES, inputs, start, timed, protocol


def run():
    protocol()
    rows = read_json(OUT/"worker0.json")["rows"]
    tasks = [(args,row) for (_,args),row in zip(inputs(),rows,strict=True) if multiple(row)]
    arms = {m:start(m,PLAN["artifact"])[0] for m in MODES}
    for env in arms.values():
        for args,_ in tasks:
            timed("a19",env,args)
    result = {m:[] for m in MODES}
    for i in range(4):
        for m in MODES[::1 if i%2==0 else -1]:
            env = arms[m]
            for x in env[:2]:
                if m=="a23":
                    x.clear()
            a = perf_counter_ns()
            b = thread_time_ns()
            packets = [timed("a19",env,args) for _ in range(2) for args,_ in tasks]
            cpu = thread_time_ns()-b
            wall = perf_counter_ns()-a
            for packet,(_,row) in zip(packets,tasks*2,strict=True):
                check(packet["result"]==row["result"] and packet["cost"]==row["cost"][m],"Wait replay drift")
            result[m].append(dict(count=len(packets),wall=wall,cpu=cpu,residual=wall-cpu))
            del packets
    return result


if __name__=="__main__":
    data = run()
    write_json(OUT/"wait.json",data)
    print(data)
