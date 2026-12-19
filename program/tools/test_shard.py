"""يقسم ملفات الاختبارات على عدة أجهزة بالتوازي (بالحجم، ليتقارب وقت كل جهاز).
الاستعمال: python tools/test_shard.py <رقم الجزء من 0> <عدد الأجزاء>"""
import glob
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def shard(k, n, root=HERE):
    files = sorted(glob.glob(os.path.join(root, "tests", "test_*.py")), key=lambda f: (-os.path.getsize(f), f))
    bins = [[0, []] for _ in range(n)]
    for f in files:
        b = min(bins, key=lambda x: x[0])
        b[0] += os.path.getsize(f); b[1].append(os.path.relpath(f, root).replace("\\", "/"))
    return sorted(bins[k][1])


if __name__ == "__main__":
    print(" ".join(shard(int(sys.argv[1]), int(sys.argv[2]))))
