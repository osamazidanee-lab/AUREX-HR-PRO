#!/usr/bin/env bash
# يفحص التثبيت والتحديث وكل الشاشات على الجوال الافتراضي. النتيجة والصور في e2e-out/
set -u
OUT=$PWD/e2e-out; mkdir -p "$OUT"; LOG="$OUT/log.txt"; FAIL=0
say() { echo "$*" | tee -a "$LOG"; }
python3 android/e2e/server.py /tmp/cfg > /tmp/server.log 2>&1 &
for i in $(seq 30); do grep -q ready /tmp/server.log && break; sleep 1; done
grep -q ready /tmp/server.log || { say "FAIL server"; tail -20 /tmp/server.log >> "$LOG"; exit 1; }

install() { # $1 = label, rest = adb install args
  local label=$1; shift
  if r=$(adb install "$@" 2>&1) && echo "$r" | grep -q Success; then say "PASS $label"; else say "FAIL $label: $r"; FAIL=1; fi
}
M=com.ozhr.mobile.preview; E=com.ozhr.checkin.preview
# تثبيت النسخة السابقة المنشورة ثم الجديدة فوقها
for pair in "Manager:manager" "Employee:employee"; do
  n=${pair%:*}
  if [ -f "/tmp/old/AUREX-HR-$n-test.apk" ]; then install "old $n" "/tmp/old/AUREX-HR-$n-test.apk"; fi
done
update() { # $1 = label, $2 = apk, $3 = package
  if r=$(adb install -r "$2" 2>&1) && echo "$r" | grep -q Success; then say "PASS update $1"
  elif echo "$r" | grep -q INSTALL_FAILED_UPDATE_INCOMPATIBLE; then
    say "NOTE $1: previous build used another key, it must be uninstalled once"
    adb uninstall "$3" > /dev/null; install "fresh $1" "$2"
  else say "FAIL update $1: $r"; FAIL=1; fi
}
update Manager apks/AUREX-HR-Manager-test.apk com.ozhr.mobile.preview
update Employee apks/AUREX-HR-Employee-test.apk com.ozhr.checkin.preview
install "test Manager" -r -t apks/test-manager.apk
install "test Employee" -r -t apks/test-employee.apk
adb logcat -c

run() { # $1 = package, $2 = class#method, $3 = cfg file
  out=$(adb shell am instrument -w -e class "$2" -e cfg "$(cat $3)" "$1.test/androidx.test.runner.AndroidJUnitRunner" 2>&1)
  if echo "$out" | grep -q '^OK ('; then say "PASS $2"; else say "FAIL $2"; echo "$out" | head -40 >> "$LOG"; FAIL=1; fi
  for f in $(adb shell run-as $1 ls files 2>/dev/null | grep png); do adb exec-out run-as $1 cat "files/$f" > "$OUT/$f"; done
}
run $E com.ozhr.checkin.E2E#a_checkinAndAskErrand /tmp/cfg.emp
run $M com.ozhr.mobile.E2E#b_allScreensAndApprove /tmp/cfg.mgr
run $E com.ozhr.checkin.E2E#c_errandAndCheckout /tmp/cfg.emp

crash=$(adb logcat -d -b crash | head -60)
if [ -n "$crash" ]; then say "FAIL crash"; echo "$crash" >> "$LOG"; FAIL=1; else say "PASS no crashes"; fi
[ $FAIL = 0 ] && say "ALL PASS"
exit $FAIL
