"""SHA-256 manifest verifier for long-horizon research workspaces and checkpoints."""
from pathlib import Path
import hashlib
import json
import sys

BASE = Path(__file__).resolve().parent


def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as r:
        for b in iter(lambda: r.read(2**20), b""):
            h.update(b)
    return h.hexdigest()


def check(path):
    if not path.is_file():
        print("缺少校验清单", path.name)
        return False
    manifest = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(manifest, dict) or not manifest:
        print("空或格式错误", path.name)
        return False
    if path.name == "checkpoint_hashes.json" and not {"research_ledger.py", "run/state.json", "run/NEXT.txt"} <= manifest.keys():
        print("恢复清单缺少账本程序、状态文件或接续入口")
        return False
    if path.name == "package_hashes.json" and not {"research_ledger.py", "verify.py", "project.json"} <= manifest.keys():
        print("启动清单缺少核心控制文件")
        return False
    bad = []
    for name, expected in manifest.items():
        p = (BASE / name).resolve()
        if BASE not in p.parents or not p.is_file() or digest(p) != expected:
            bad.append(name)
    print(path.name, len(manifest), "项，缺失或字节变化", len(bad))
    if bad:
        print(*bad, sep="\n")
    return not bad


if __name__ == "__main__":
    if not set(sys.argv[1:]) <= {"--restore", "--core"}:
        raise SystemExit("用法: python verify.py [--restore] [--core]")
    ok = True
    files = ["package_hashes.json"]
    if "--restore" in sys.argv:
        files.append("checkpoint_hashes.json")
    for name in files:
        if (BASE / name).is_file() or name == "checkpoint_hashes.json":
            ok = check(BASE / name) and ok
    sys.exit(0 if ok else 1)
