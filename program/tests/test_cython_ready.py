"""حارس البناء: كل ملفات البرنامج لازم تنترجم بـ Cython بنفس إعدادات tools/cybuild.py — وإلا بيفشل بناء الإصدار
بعد 20 دقيقة اختبارات (مثل analytics.py في 100.39.1: اسم T كان متغيّر ودالة ترجمة بنفس الدالة).
هيك الغلط بيبيّن بالاختبارات قبل البناء. بيتخطى لحاله إذا Cython مش مثبتة."""
import os
import pytest

Cython = pytest.importorskip("Cython")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _sources():
    import sys
    sys.path.insert(0, os.path.join(HERE, "tools"))
    import cybuild
    return cybuild.sources(HERE)


def test_all_sources_compile_with_cython(tmp_path):
    from Cython.Compiler import Errors
    from Cython.Compiler.Main import CompilationOptions, compile_single, default_options
    bad = []
    for p in _sources():
        opts = CompilationOptions(default_options, output_file=str(tmp_path / "x.c"), language_level=3,
                                  compiler_directives={"binding": True, "embedsignature": False, "always_allow_keywords": True})
        Errors.init_thread()
        try:
            mod = os.path.relpath(p, HERE)[:-3].replace(os.sep, ".")
            r = compile_single(p, opts, mod)
            if r.num_errors:
                bad.append(os.path.relpath(p, HERE))
        except Exception as e:
            bad.append("%s: %s" % (os.path.relpath(p, HERE), e))
    assert not bad, "ملفات ما بتنترجم بـ Cython (البناء رح يفشل): %s" % bad
