"""بوابة نتيجة الاختبارات على CI: تنجح فقط إن وُجد تقرير junit فيه اختبارات، وبلا أي فشل أو خطأ.
تُستعمل بدل رمز خروج pytest لأن مفسّر Python قد ينهار بعد انتهاء كل الاختبارات أثناء تنظيف Qt (ويندوز)."""
import sys
import xml.etree.ElementTree as ET


def verdict(path):
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as e:
        return False, "لا يوجد تقرير اختبارات صالح: %s" % e
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    tests = sum(int(s.get("tests", 0)) for s in suites)
    bad = sum(int(s.get("failures", 0)) + int(s.get("errors", 0)) for s in suites)
    if tests <= 0:
        return False, "التقرير بلا اختبارات"
    if bad:
        return False, "%d اختبار فشل من %d" % (bad, tests)
    return True, "%d اختبار نجحت" % tests


if __name__ == "__main__":
    ok, why = verdict(sys.argv[1] if len(sys.argv) > 1 else "junit.xml")
    print(why)
    sys.exit(0 if ok else 1)
