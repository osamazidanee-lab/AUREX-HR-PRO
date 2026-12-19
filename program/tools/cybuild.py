# -*- coding: utf-8 -*-
"""100.13.0 — حماية الكود: يحوّل كل ملفات البرنامج (zkdesk وzkapp) من كود Python مكشوف إلى كود آلة مترجم
(.pyd على ويندوز / .so على لينكس) بـ Cython، ثم يحذف ملفات .py الأصلية من نسخة البناء — فلا يبقى بالمثبّت كود
يمكن فكّه وقراءته وتعديله بسهولة. يُشغَّل على نسخة البناء فقط (CI)، لا على المستودع.

الاستعمال: python tools/cybuild.py <مجلد البرنامج> [--keep-py]
ويكتب ملف deps_hidden.py فيه كل الاستيرادات الخارجية (ليجمعها PyInstaller لأنه لا يقرأ داخل الملفات المترجمة)."""
import ast
import os
import shutil
import sys

PACKAGES = ("zkdesk", "zkapp")
SKIP = {"__init__.py"}


def sources(root):
    out = []
    for pkg in PACKAGES:
        for d, _dirs, files in os.walk(os.path.join(root, pkg)):
            if "__pycache__" in d:
                continue
            out += [os.path.join(d, f) for f in sorted(files) if f.endswith(".py") and f not in SKIP]
    return out


def imports(paths):
    """كل الوحدات الخارجية (غير zkdesk/zkapp) المستوردة بأي مكان بالكود، حتى داخل الدوال."""
    mods = set()
    for p in paths:
        try:
            tree = ast.parse(open(p, encoding="utf-8").read())
        except SyntaxError:
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods.update(a.name for a in n.names)
            elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
                mods.add(n.module)
                for a in n.names:                       # from PySide6 import QtPrintSupport → وحدة فرعية
                    mods.add("%s.%s" % (n.module, a.name))
    return sorted(m for m in mods if m.split(".")[0] not in PACKAGES)


def write_deps(root, paths):
    mods = imports(paths)
    body = ["# توليد تلقائي (tools/cybuild.py): يجعل PyInstaller يجمع كل ما تستورده الوحدات المترجمة", "def _all():"]
    for m in mods:
        body.append("    try:\n        import %s  # noqa\n    except Exception:\n        pass" % m)
    open(os.path.join(root, "deps_hidden.py"), "w", encoding="utf-8").write("\n".join(body) + "\n")
    return mods


def compile_all(root, keep_py=False):
    from Cython.Build import cythonize
    from setuptools import Distribution, Extension
    from setuptools.command.build_ext import build_ext
    paths = sources(root)
    write_deps(root, paths)
    exts = [Extension(os.path.relpath(p, root)[:-3].replace(os.sep, "."), [os.path.relpath(p, root)]) for p in paths]
    cwd = os.getcwd(); os.chdir(root)
    try:
        mods = cythonize(exts, compiler_directives={"language_level": "3", "binding": True, "embedsignature": False,
                                                    "always_allow_keywords": True}, quiet=True, nthreads=os.cpu_count() or 2)
        dist = Distribution({"ext_modules": mods}); cmd = build_ext(dist); cmd.inplace = True
        cmd.parallel = os.cpu_count() or 2                  # 101.0.1: ترجمة C على كل أنوية الجهاز (كانت ملفاً ملفاً: 18 دقيقة)
        cmd.ensure_finalized(); cmd.run()
    finally:
        os.chdir(cwd)
    names = sorted(os.path.relpath(p, root)[:-3].replace(os.sep, ".") for p in paths)
    open(os.path.join(root, "hidden_mods.txt"), "w", encoding="utf-8").write("\n".join(names) + "\n")
    for p in paths:                                     # تنظيف: لا .py ولا .c ولا pyc للوحدات المترجمة
        for x in (p[:-3] + ".c",) + (() if keep_py else (p,)):
            if os.path.exists(x):
                os.remove(x)
    for pkg in PACKAGES:
        for d, dirs, _ in os.walk(os.path.join(root, pkg)):
            for dd in list(dirs):
                if dd == "__pycache__":
                    shutil.rmtree(os.path.join(d, dd), ignore_errors=True)
    shutil.rmtree(os.path.join(root, "build"), ignore_errors=True)
    return len(paths)


if __name__ == "__main__":
    root = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
    n = compile_all(root, "--keep-py" in sys.argv)
    print("compiled %d modules" % n)
