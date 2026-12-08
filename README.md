# AUREX HR PRO
نظام الموارد البشرية والحضور والرواتب.

- `program/` : برنامج ويندوز
- `manager/` : مدير التراخيص (للمالك فقط)
- `android/` : تطبيقا المدير وتسجيل الحضور

## قبل أول بناء لتطبيقي أندرويد
1. أنشئ مفتاح توقيع جديداً على جهازك، باسم مستعار `ozhr`، ولا ترفعه إلى GitHub أبداً.
2. أضف السرّين `OZ_KEYSTORE_B64` (الملف بترميز base64) و`OZ_STORE_PASS` في إعدادات المستودع.
3. ضع بصمة SHA-256 للشهادة الجديدة مكان الأصفار الـ64 في: `program/zkdesk/mobile.py`
   و`android/app/build.gradle.kts` (إن وُجدت) و`android/checkin/build.gradle.kts` و`.github/workflows/android.yml`.
   إلى أن تفعل ذلك يبقى ربط الجوال مرفوضاً عمداً.

## التحديث التلقائي
مفعّل من هذا المستودع. لإصدار تحديث:

1. ارفع رقم النسخة في `program/zkdesk/gui/app.py` و`program/installer_desktop.iss`.
2. اكتب ملاحظات الإصدار في `program/RELEASE_NOTES.txt`.
3. ادفع إلى `main`: يبني GitHub المثبّت وينشره مع `latest.json` في فرع `builds-desktop`.

من يملك صلاحية الدفع إلى المستودع يملك نشر تحديث، ففعّل التحقق بخطوتين على الحساب.

لا ترفع المفتاح الخاص ولا كلمات السر.
