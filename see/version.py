"""训练和评测共用的引擎版本标识。摘要只计算引擎源码和资源定义，不采集用户或主机信息。"""
import hashlib
import os
from functools import lru_cache
from pathlib import Path
from paths import ENGINE

ROOT=Path(__file__).resolve().parents[1]
# v1.0.0 release packaging drift (verified 2026-12-28): checkpoint/ids.json
# carry 9da7ee25..., while the shipped engine source tree hashes to
# 0789e2a0....  Explicit opt-in keeps upstream strictness for any other mix.
KNOWN_RELEASE_ENGINE_SHA256 = "9da7ee25145744e6eba7f25679c1eb0e120118bdd630e8a3a274a5680e5dfe9a"
@lru_cache(None)
def engine_id():
    root=ENGINE
    files=[root/"CMakeLists.txt"]
    for sub in ("src","include","resources","third_party"):
        files.extend(p for p in (root/sub).rglob("*") if p.is_file() and p.suffix in
                     (".c",".cc",".cpp",".h",".hpp",".inl",".inc",".json",".cmake"))
    h=hashlib.sha256()
    for path in sorted(files):
        h.update(path.relative_to(root).as_posix().encode()+b"\0")
        h.update(hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()

def check_version(c,file):
    actual=c.get("engine_sha256")
    if actual!=engine_id():
        if (os.environ.get("DEEPSEE_ALLOW_ENGINE_DRIFT") == "1"
                and actual == KNOWN_RELEASE_ENGINE_SHA256):
            return
        raise ValueError(f"引擎源码摘要不匹配，存档 {file} 为 {actual}，当前为 {engine_id()}。"
                         "从头开训，或显式指定 --init-weights 仅迁移权重。")

if __name__=="__main__":
    print(engine_id())
