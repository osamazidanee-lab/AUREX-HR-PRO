"""100.39.1: البناء بيحوّل الكود لـ Cython. اسم محلي «T» بدالة بتستعمل الترجمة T() كان يوقّف البناء،
وبالبرنامج العادي كان الرسم البياني بلا بيانات يوقع (UnboundLocalError)."""
import ast, glob, os

ROOT = os.path.join(os.path.dirname(__file__), "..", "zkdesk")


def test_no_function_shadows_translator():
    bad = []
    for f in glob.glob(os.path.join(ROOT, "**", "*.py"), recursive=True):
        tree = ast.parse(open(f, encoding="utf-8").read())
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            stored = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            stored |= {a.arg for a in fn.args.args + fn.args.kwonlyargs}
            called = {n.func.id for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
            if {"T", "get_lang"} & stored & called:
                bad.append("%s:%d %s" % (os.path.basename(f), fn.lineno, fn.name))
    assert not bad, bad


def test_empty_charts_paint():
    from PySide6.QtWidgets import QApplication, QWidget
    from zkdesk.gui import analytics
    qa = QApplication.instance() or QApplication([])
    n = 0
    for name in dir(analytics):
        cls = getattr(analytics, name)
        if isinstance(cls, type) and issubclass(cls, QWidget) and cls.__module__ == analytics.__name__ and "paintEvent" in cls.__dict__:
            try:
                w = cls()
            except TypeError:
                continue
            w.resize(300, 200); w.grab(); n += 1
    assert n >= 1
