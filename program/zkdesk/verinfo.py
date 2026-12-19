# -*- coding: utf-8 -*-
"""5.0 (101.0.0): الإصدار التجاري الظاهر للزبون ورقم البناء الداخلي.

رقم البناء (101.x.y) هو اللي بيقارنه selfupdate.is_newer، فلازم يضل أكبر من كل نسخة نزلت قبل (100.x).
الزبون بيشوف الإصدار التجاري: 101.0.0 ← «5.0»، و101.2.0 ← «5.2»، و101.2.1 ← «5.2.1»، و102.0.0 ← «6.0»."""

PRODUCT = "AUREX HR PRO"
BASE = 96                      # 101 - 96 = 5


def display(v):
    """رقم البناء ← الإصدار التجاري. النسخ القديمة (100.x وما قبل) تبقى كما هي."""
    try:
        parts = [int(x) for x in str(v or "").split(".")[:3]]
    except ValueError:
        return str(v or "")
    if len(parts) < 2 or parts[0] <= 100:
        return str(v or "")
    out = "%d.%d" % (parts[0] - BASE, parts[1])
    if len(parts) > 2 and parts[2]:
        out += ".%d" % parts[2]
    return out


def full(v):
    """«AUREX HR PRO 5.0»"""
    return "%s %s" % (PRODUCT, display(v))


def with_build(v):
    """«5.0 (بناء 101.0.0)» لشاشات الدعم الفني."""
    d = display(v)
    return d if d == str(v) else "%s (%s)" % (d, v)
