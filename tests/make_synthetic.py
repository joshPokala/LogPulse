"""Generates SYNTHETIC logs in the Loghub folder layout so the whole pipeline can be tested without Kaggle.
    python tests/make_synthetic.py            -> builds ./artifacts_synthetic
These logs are invented. Never quote their metrics as results."""
import os, random, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def bgl(root, rng):
    os.makedirs(f"{root}/BGL")
    out, base = [], 1117800000
    def line(tag, t, node, comp, lvl, msg):
        out.append((t, f"{tag} {t} 2005.06.03 {node} 2005-06-03-00.00.00.000000 {node} RAS {comp} {lvl} {msg}\n"))
    node = lambda: f"R{rng.randint(0, 7):02d}-M{rng.randint(0, 1)}-N{rng.randint(0, 3)}"
    for h in range(900):
        t = base + h * 3600
        for _ in range(rng.randint(5, 30)):
            line("-", t + rng.randint(0, 3599), node(), "KERNEL", "INFO", "instruction cache parity error corrected")
        if h % 97 == 50:                                   # normal busy hour
            for _ in range(300):
                line("-", t + rng.randint(0, 3599), node(), "KERNEL", "INFO", "generating core." + str(rng.randint(1, 999)))
        if h % 41 == 20:                                   # episode: warnings, then failure 2-4 hours later
            bad = node()
            for k in range(1, 4):
                for _ in range(8 * k):
                    line("-", t + (k - 1) * 3600 + rng.randint(0, 3599), bad, "KERNEL", "WARNING", "data TLB error interrupt")
            for _ in range(60):
                line("KERNDTLB", t + 3 * 3600 + rng.randint(0, 3599), bad, "APP", "FATAL",
                     "ciod: Error reading message prefix on CioStream socket to 172.16.96.116:33370 Link has been severed")
    open(f"{root}/BGL/BGL.log", "w").writelines(l for _, l in sorted(out))

def hdfs(root, rng):
    os.makedirs(f"{root}/HDFS/preprocessed")
    T = {"E5": "[*]Receiving block[*]src:[*]dest:[*]", "E22": "[*]BLOCK* NameSystem[*]allocateBlock:[*]",
         "E11": "[*]PacketResponder[*]for block[*]terminating[*]", "E9": "[*]Received block[*]of size[*]from[*]",
         "E26": "[*]BLOCK* NameSystem[*]addStoredBlock: blockMap updated:[*]is added to[*]size[*]",
         "E7": "[*]writeBlock[*]received exception[*]", "E10": "[*]PacketResponder[*]Exception[*]",
         "E20": "[*]Unexpected error trying to delete block[*]BlockInfo not found in volumeMap[*]"}
    def msg(e, b, ip):
        return {"E5": ("DataNode$DataXceiver", f"Receiving block {b} src: /{ip}:50010 dest: /{ip}:50010"),
                "E22": ("FSNamesystem", f"BLOCK* NameSystem.allocateBlock: /user/f {b}"),
                "E11": ("DataNode$PacketResponder", f"PacketResponder 1 for block {b} terminating"),
                "E9": ("DataNode$PacketResponder", f"Received block {b} of size 67108864 from /{ip}"),
                "E26": ("FSNamesystem", f"BLOCK* NameSystem.addStoredBlock: blockMap updated: {ip}:50010 is added to {b} size 67108864"),
                "E7": ("DataNode$DataXceiver", f"writeBlock {b} received exception java.io.IOException: Connection reset"),
                "E10": ("DataNode$PacketResponder", f"PacketResponder {b} 0 Exception java.io.EOFException"),
                "E20": ("FSDataset", f"Unexpected error trying to delete block {b}. BlockInfo not found in volumeMap.")}[e]
    traces, labels, lines = ["BlockId,Label,Type,Features,TimeInterval,Latency"], ["BlockId,Label"], []
    for i in range(1500):
        b = f"blk_{1000000 + i}"; fail = rng.random() < 0.07
        sec = i * 15; ip = f"10.250.{(i // 40) % 4}.{rng.randint(1, 3)}"
        seq = ["E5", "E22", "E5", "E5"] + (["E10", "E7"] if fail and rng.random() < .7 else ["E11", "E9"])
        seq += ["E26", "E11", "E9", "E26", "E26", "E11"] + (["E7", "E20", "E20"] if fail else [])
        traces.append(f'{b},{"Fail" if fail else "Success"},,"[{",".join(seq)}]","[{", ".join(["1.0"] * (len(seq) - 1))}]",{len(seq)}')
        labels.append(f"{b},{'Anomaly' if fail else 'Normal'}")
        for n, e in enumerate(seq):
            comp, m = msg(e, b, ip); s = sec + n
            lines.append((s, f"081109 {s // 3600:02d}{(s % 3600) // 60:02d}{s % 60:02d} 1 {'WARN' if e in ('E7', 'E10', 'E20') else 'INFO'} dfs.{comp}: {m}\n"))
    p = f"{root}/HDFS/preprocessed"
    open(f"{p}/Event_traces.csv", "w").write("\n".join(traces))
    open(f"{p}/anomaly_label.csv", "w").write("\n".join(labels))
    open(f"{p}/HDFS.log_templates.csv", "w").write("EventId,EventTemplate\n" + "".join(f'{k},"{v}"\n' for k, v in T.items()))
    open(f"{root}/HDFS/HDFS.log", "w").writelines(l for _, l in sorted(lines))

def hadoop(root, rng):
    labels = ["Normal:"]
    fails = ["Machine down:"]
    for run in range(6):
        for j in range(3):
            app = f"application_14451{run:08d}_{j:04d}"
            d = f"{root}/Hadoop/{app}"; os.makedirs(d)
            bad = j == 2
            (fails if bad else labels).append(f"+ {app}")
            for c in range(3):
                rows = [f"2015-10-18 18:{run:02d}:{k:02d},000 INFO [main] org.apache.hadoop.mapred.Task: Progress of TaskAttempt is {k}\n" for k in range(30)]
                if bad:
                    rows += [f"2015-10-18 18:{run:02d}:{40 + k:02d},000 WARN [main] org.apache.hadoop.ipc.Client: Retrying connect to server: host{run}. Already tried {k} time(s)\n" for k in range(5)]
                    rows += [f"2015-10-18 18:{run:02d}:50,000 ERROR [main] org.apache.hadoop.mapred.Child: java.net.NoRouteToHostException: No route to host\n"]
                open(f"{d}/container_14451{run:08d}_{j:04d}_01_{c:06d}.log", "w").writelines(rows)
    open(f"{root}/Hadoop/abnormal_label.txt", "w").write("\n".join(labels + fails))

def openstack(root, rng):
    os.makedirs(f"{root}/OpenStack")
    bad = []
    for name, n in [("openstack_normal1.log", 60), ("openstack_normal2.log", 60), ("openstack_abnormal.log", 20)]:
        rows = []
        for i in range(n):
            u = f"{rng.getrandbits(32):08x}-0000-0000-0000-{rng.getrandbits(48):012x}"
            msgs = ["VM Started (Lifecycle Event)", "Instance spawned successfully.", "VM Stopped (Lifecycle Event)"]
            if name.endswith("abnormal.log") and i < 3:
                msgs[1] = "Timeout waiting for network event, instance failed to spawn"; bad.append(u)
            rows += [f"{name} 2017-05-16 00:{i % 60:02d}:{k:02d}.000 1 INFO nova.compute.manager [req-1 a b - - -] [instance: {u}] {m}\n" for k, m in enumerate(msgs)]
        open(f"{root}/OpenStack/{name}", "w").writelines(rows)
    open(f"{root}/OpenStack/anomaly_labels.txt", "w").write("\n".join(bad))

def generate(root, seed=7):
    rng = random.Random(seed)
    for f in (bgl, hdfs, hadoop, openstack): f(root, rng)
    open(f"{root}/SYNTHETIC.txt", "w").write("invented test data\n")

if __name__ == "__main__":
    from logpulse import build
    tmp = tempfile.mkdtemp()
    generate(tmp)
    sys.argv = ["build", "--data", tmp, "--out", "artifacts_synthetic"]
    build.main()
