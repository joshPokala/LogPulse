"""Read-only access to the artifact bundle. Truth labels are loaded only by evaluation views."""
import json, os
from functools import lru_cache
import pandas as pd

class Store:
    def __init__(self, root="artifacts"):
        self.root = root

    def datasets(self):
        return [d for d in ["BGL", "HDFS", "Hadoop", "OpenStack"]
                if os.path.exists(f"{self.root}/{d}/detector.json")]

    def json(self, ds, name, default=None):
        p = f"{self.root}/{ds}/{name}.json"
        if not os.path.exists(p): return default
        with open(p) as f: return json.load(f)

    def manifest(self):
        p = f"{self.root}/manifest.json"
        if not os.path.exists(p): return {}
        with open(p) as f: return json.load(f)

    def events(self, ds, scope):
        df = _events(f"{self.root}/{ds}/events.csv.gz", os.path.getmtime(f"{self.root}/{ds}/events.csv.gz"))
        return df[df.scope == scope].copy()

@lru_cache(maxsize=8)
def _events(path, mtime):
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df["count"] = df["count"].replace("", "1").astype(int)
    df["line_no"] = df.line_no.replace("", "0").astype(int)
    return df
