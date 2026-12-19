"""دليل الاستخدام داخل البرنامج (100.53.0): مواضيع مرتبة حسب قوائم البرنامج، بالعربية والإنجليزية."""
from ..i18n import get_lang

TOPICS = [
 ("ما الجديد في الإصدار 5.0", """<h2>AUREX HR PRO 5.0</h2><ul>
<li><b>الأبواب والتحكم بالدخول:</b> صفحة جديدة في «الأجهزة ‹ الأبواب والتحكم بالدخول». لكل باب بطاقة بصورة تبيّن حالته: مغلق، مفتوح، مفتوح دائماً، يوجد خلل في الباب، غير متصل. وزر «فتح الباب» يفتحه مباشرة. تعمل مع أجهزة Hikvision وDahua وZKTeco.</li>
<li><b>فتح الأبواب من الجوال:</b> من تطبيق المدير على الآيفون: أيقونة «الأبواب» في الرئيسية أو «المزيد ‹ الأبواب»، ثم «فتح الباب». تحتاج صلاحية «فتح الأبواب». وتصل إلى تطبيق الأندرويد مع تحديثه القادم.</li>
<li><b>لغة أوضح في كل البرنامج:</b> نصوص عربية فصحى بسيطة، ورسائل الخطأ تذكر السبب وما يجب فعله، ورسائل التأكيد تذكر ما سيحدث بالضبط.</li>
<li><b>جداول أوضح:</b> عندما لا توجد بيانات يظهر سطر يشرح ذلك بدل مساحة فارغة، ومربعات البحث كلها بأيقونة العدسة.</li>
<li><b>شرح الحقول:</b> مرّر الماوس على اسم الحقول الصعبة مثل «سماح التأخير» ليظهر شرح قصير.</li>
<li><b>جولة تعريفية:</b> تظهر مرة واحدة لكل مستخدم بعد التحديث، من خمس خطوات.</li>
<li><b>رقم الإصدار:</b> يظهر للزبون «AUREX HR PRO 5.0»، ورقم البناء الداخلي 101.0.0 للدعم الفني.</li></ul>
<h2>الشاشة الرئيسية</h2>@IMG:home@<h2>صفحة الأبواب</h2>@IMG:doors@"""),
 ("ما الجديد في 100.53", """<h2>ما الجديد في الإصدار 100.53</h2><ul>
<li><b>ترتيب جديد للقوائم:</b> كل قسم في البرنامج يحمل صفحاته وإعداداته: الموظفون، الحضور، الرواتب، الأجهزة، النظام. ولا توجد صفحة مكررة في مكانين.</li>
<li><b>إعدادات كل قسم داخل قسمه:</b> «الحضور ‹ إعدادات الحضور»، «الرواتب ‹ إعدادات الرواتب»، «الأجهزة ‹ إعدادات الأجهزة». أما «الإعدادات» في الأعلى فتضم إعدادات البرنامج العامة فقط.</li>
<li><b>صفحات مجمّعة بتبويبات:</b> مثل «النظام ‹ النسخ وقاعدة البيانات» (النسخ الاحتياطي، إعدادات القاعدة، SQL Server) و«النظام ‹ المساعدة والدعم».</li>
<li><b>زر أداء الجهاز:</b> أيقونة صغيرة في الشريط العلوي تعرض الذاكرة والمعالج وسرعة البرنامج والشبكة عند الضغط عليها.</li>
<li><b>المداومون الآن:</b> الأسماء واضحة في كل طرق العرض، وشريط تمرير ذهبي ظاهر يمكن سحبه بالماوس.</li>
<li><b>بصمة واحدة في يوم الراحة:</b> لا تُحسب يوم عمل، وتظهر في التقرير «يوم راحة: بصمة واحدة».</li></ul>"""),
 ("البداية السريعة", """<h2>البداية السريعة</h2><ol>
<li><b>أول تشغيل:</b> اختر كلمة سر قاعدة البيانات واحفظها في مكان آمن؛ تُطلب عند كل فتح ولا يمكن استرجاعها إن نُسيت.</li>
<li><b>التفعيل:</b> انسخ رقم الجهاز وأرسله للمالك، ثم الصق كود التفعيل واضغط «تفعيل». الكود يعمل مرة واحدة.</li>
<li><b>حساب المدير:</b> أنشئ حساب المدير ثم كلمة سر النسخ الاحتياطي.</li>
<li><b>البيانات الأساسية:</b> «الموظفون ‹ الأقسام»، ثم «الحضور ‹ الورديات والتناوب»، ثم «الموظفون ‹ الموظفون».</li>
<li><b>جهاز البصمة:</b> «الأجهزة ‹ أجهزة البصمة»: أضف الجهاز واسحب منه الموظفين والبصمات.</li>
<li><b>المراجعة:</b> «الحضور ‹ الحضور والتقارير» ثم «الرواتب ‹ كشف الرواتب».</li></ol>"""),
 ("الشاشة الرئيسية والقوائم", """<h2>القوائم</h2><p>الشريط الكحلي في الأعلى فيه أقسام البرنامج. اضغط أي قسم لتظهر صفحاته، أو اكتب في مربع البحث داخل القائمة للوصول لأي صفحة. وداخل القائمة ينقلك الاختصار Alt مع رقم القسم إلى قسم آخر.</p>
<h2>الشريط العلوي</h2><p>البحث (أو Ctrl+K)، الإشعارات، فحص النظام، أداء الجهاز، الشبكة، النسخ الاحتياطي، الوضع الليلي، تبديل اللغة، الإعدادات، قفل الشاشة (Ctrl+L)، وإغلاق البرنامج.</p>
<h2>المداومون الآن</h2><ul>
<li><b>حسب الأقسام:</b> كل الأقسام ظاهرة؛ مرّر بعجلة الماوس أو اسحب الشريط الذهبي على الطرف. زر «كل الأقسام» ينقلك لقسم معيّن.</li>
<li><b>كل الموظفين:</b> بطاقات تتقلّب تلقائياً. الأزرار في الأسفل: السابق، إيقاف مؤقت، التالي، وبطاقات صغيرة أو كبيرة.</li>
<li><b>الحالات:</b> الموجودون الآن، غادروا، تأخروا، لم يبصموا، إجازة.</li>
<li>اضغط أي موظف لفتح بطاقته. طريقة العرض (الأقسام، الصفوف، المربعات، الجدول، الوجوه) تُختار من «الإعدادات ‹ الشاشة الرئيسية».</li></ul>"""),
 ("الموظفون", """<h2>الموظفون</h2><ul>
<li><b>الموظفون:</b> ملف لكل موظف: البيانات الشخصية، القسم، الوردية أو نظام التناوب، أيام الراحة، الراتب والبدلات.</li>
<li><b>رقم الموظف</b> يجب أن يطابق رقمه في جهاز البصمة. يمكن سحب الموظفين من الجهاز بدل إدخالهم يدوياً.</li>
<li><b>الأقسام، ملفات الموظفين، العقود والتوقيع الإلكتروني، الخطابات، الإنذارات، العُهد، تقييم الأداء</b> كلها ضمن قائمة «الموظفون».</li>
<li><b>لوحة الدوام المباشرة:</b> شاشة كاملة لمتابعة الحضور لحظة بلحظة، تصلح للعرض على شاشة كبيرة.</li>
<li>الأجور مشفّرة داخل قاعدة البيانات، ولا تظهر إلا لمن لديه صلاحية «الأجور».</li></ul>"""),
 ("الحضور والورديات", """<h2>الورديات</h2><p>من «الحضور ‹ الورديات والتناوب»: وقت البداية والنهاية، دقائق السماح، الاستراحة، معامل الإضافي، وأيام العطلة الأسبوعية لكل وردية. الوردية الليلية التي تعبر منتصف الليل مدعومة.</p>
<p><b>نظام التناوب:</b> أيام متتالية من الورديات والراحة (مثل 6 أيام عمل ثم يوم راحة) يرتبط بها الموظف مع تاريخ بدء الدورة.</p>
<h2>أيام الراحة</h2><p>يوم راحة الموظف يُؤخذ من ورديته، أو من ملفه إن حُدّدت له أيام راحة خاصة، أو من نظام التناوب. البصمة الواحدة في يوم الراحة لا تُحسب يوم عمل؛ أما الدخول والخروج معاً فيُحسبان عملاً في يوم راحة.</p>
<h2>التقارير</h2><ul><li><b>الحضور والتقارير:</b> ملخص شهري لكل الموظفين أو تفصيل يومي لموظف، مع الطباعة والتصدير، وإضافة بصمة يدوية.</li>
<li><b>فهرس الحضور</b> (تبويب في نفس الصفحة): بحث بنطاق تواريخ لموظف أو مجموعة، بأنواع: ملخص، يوم بيوم، مصفوفة الساعات، سجل البصمات.</li>
<li>التلوين: أخضر دخول وخروج يدويان، أصفر خروج يدوي، أحمر بصمة يدوية وحيدة.</li></ul>
<h2>إعدادات الحضور</h2><p>«الحضور ‹ إعدادات الحضور»: رصيد الإجازة السنوية وطريقة احتسابها (أيام عمل أو أيام تقويم).</p>"""),
 ("الإجازات والإضافي والانضباط", """<h2>الإجازات</h2><p>من «الحضور ‹ الإجازات»: طلبات الإجازة واعتمادها والأرصدة. الطلبات من تطبيق الجوال تظهر هنا للموافقة.</p>
<h2>اعتماد الإضافي</h2><p>ساعات الإضافي المحسوبة من البصمات تُعتمد أو تُرفض قبل دخولها في الراتب.</p>
<h2>الانضباط ومتابعة الموظفين</h2><p>«الانضباط الشهري» يلخّص التأخير والغياب لكل موظف، و«متابعة الموظفين» يعرض من يحتاج متابعة، و«كشف التلاعب» ينبّه للبصمات المشبوهة.</p>"""),
 ("الرواتب", """<h2>كشف الرواتب</h2><ul>
<li>اختر الشهر فيُحسب الأساسي والإضافي والبدلات والمكافآت والخصومات وأقساط السلف والتأمين والضريبة.</li>
<li>الطباعة وPDF وExcel، والقسيمة الشهرية لموظف أو للجميع.</li>
<li>اضغط اسم الموظف لفتح تقريره من تاريخ إلى تاريخ.</li></ul>
<h2>صفحات الرواتب</h2><p>إقفال رواتب الشهر، كشف حساب الموظفين، الزيادات والترقيات، السلف والقروض، مكافآت وإضافي، المخالصة ونهاية الخدمة، وتكلفة الرواتب.</p>
<h2>إعدادات الرواتب</h2><p>«الرواتب ‹ إعدادات الرواتب»: العملة والتقريب، الضريبة والضمان، سعر الإضافي وخصم التأخير، حدود السلف وحدود الاعتماد. التعديل يحتاج صلاحية «إعدادات الرواتب والإجازات».</p>
<p><b>مهم:</b> راجع الكشف ثم أقفل الشهر من «إقفال رواتب الشهر»؛ الشهر المقفل لا يتغيّر بتعديل لاحق.</p>"""),
 ("الأجهزة والجوال", """<h2>أجهزة البصمة</h2><ol><li>«الأجهزة ‹ أجهزة البصمة»: أضف الجهاز بالاسم وعنوان IP والمنفذ (4370 افتراضياً).</li>
<li>«اختبار الاتصال» للتأكد، ثم «سحب البصمات» (لا تتكرر السجلات) و«سحب المستخدمين».</li>
<li>«ضبط الوقت» يزامن ساعة الجهاز مع الكمبيوتر.</li></ol>
<h2>إعدادات الأجهزة</h2><p>«الأجهزة ‹ إعدادات الأجهزة»: السحب التلقائي وضبط الساعة، تقارير تيليجرام وتنبيهات الانقطاع، وإعدادات تطبيق الموظفين.</p>
<h2>ربط الجوال</h2><p>«الأجهزة ‹ ربط الجوال» فيها ثلاثة تبويبات: «ربط جوال الموظف» (رمز QR وكود لكل موظف، والجوال على شبكة الشركة)، «ربط جوال المدير» (تطبيق الأندرويد)، و«تطبيق الآيفون». من الجوال يُرسل الموظف طلبات الإجازة والسلف فتظهر للموافقة.</p>
<p>«الأبواب والتحكم بالدخول» و«الكاميرات» و«التعاميم والإشعارات» موجودة في نفس القائمة.</p>"""),
 ("الأبواب وفتحها عن بُعد", """<h2>الأبواب والتحكم بالدخول</h2><ul>
<li>من «الأجهزة ‹ الأبواب والتحكم بالدخول»: بطاقة لكل باب تبيّن حالته: مغلق، مفتوح، مفتوح دائماً، يوجد خلل في الباب، غير متصل.</li>
<li>أزرار كل باب: «فتح الباب»، «إبقاء مفتوح»، «قفل»، و«فحص الاتصال» للتأكد من الوصول إلى الجهاز.</li>
<li>لإضافة باب: من «الأجهزة ‹ أجهزة البصمة» أضف الجهاز أو عدّله واختر الغرض «فتح أبواب فقط»، أو اختر الماركة Dahua. تعمل مع أجهزة Hikvision وDahua وZKTeco.</li>
<li>سجل الأبواب المباشر يتحدّث كل 15 ثانية، ويبيّن الدخول والمحاولات المرفوضة والفتح عن بُعد.</li></ul>
<h2>الفتح عن بُعد من الجوال</h2><p>من تطبيق المدير على الآيفون: أيقونة «الأبواب» في الرئيسية أو «المزيد ‹ الأبواب»، ثم «فتح الباب». وتصل إلى تطبيق الأندرويد مع تحديثه القادم.</p>
<p>يحتاج المستخدم صلاحية «فتح الأبواب والتحكم بها عن بُعد»، وكل فتح يُسجَّل باسم من نفّذه.</p>"""),
 ("تطبيق المدير على الآيفون", """<h2>التشغيل أول مرة</h2><ol>
<li>من «الأجهزة ‹ ربط الجوال» افتح تبويب «تطبيق الآيفون».</li>
<li>أنشئ اسماً ثابتاً مجانياً من duckdns.org، واكتب الاسم والرمز، ثم اضغط «حفظ وتشغيل». يفتح البرنامج البورت على الراوتر وفي جدار حماية ويندوز، ويصدر شهادة أمان موثوقة.</li>
<li>اختر الحساب واضغط «إنشاء رمز الربط»، وامسح الرمز بكاميرا الآيفون خلال 15 دقيقة.</li>
<li>اكتب كلمة مرور الحساب مرة واحدة، ثم فعّل الدخول بالوجه أو البصمة، ومن زر المشاركة في Safari اختر «إضافة إلى الشاشة الرئيسية». يحتاج iOS 16.4 أو أحدث.</li></ol>
<h2>فحص الاتصال</h2><p>إذا لم يفتح التطبيق من خارج الشركة اضغط «فحص الاتصال» في نفس التبويب. يفحص البرنامج كل خطوة بين الآيفون والسيرفر (الاسم الثابت، البورت، جدار الحماية، شهادة الأمان) ويكتب نتيجة كل خطوة: سليم، انتبه، مشكلة. أصلح المشاكل بالترتيب من الأعلى، ثم جرّب الرابط من آيفون على بيانات الجوال لا على شبكة الشركة.</p>
<h2>جهاز مفقود</h2><p>اختره من «أجهزة الآيفون المربوطة» واضغط «إلغاء الربط».</p>"""),
 ("الطلبات بموافقة المدير", """<h2>الطلبات بموافقة المدير</h2><p>يمكن ضبط بعض عمليات المستخدم لتكون «بموافقة المدير»، مثل إضافة بصمة يدوية أو تعديلها أو حذفها، وتعديل بيانات موظف أو إيقافه.</p><ul>
<li>عندما ينفّذ المستخدم هذه العملية لا تُحفظ مباشرة، بل تُسجَّل طلباً ينتظر موافقة المدير، وتبقى البيانات الحالية كما هي.</li>
<li>يصل الطلب إلى المدير في بطاقة تظهر في زاوية الشاشة وفي تطبيق المدير على الجوال، فيختار: موافقة، أو رفض مع ذكر السبب، أو تأجيل التذكير.</li>
<li>عند الموافقة تُطبَّق العملية باسم صاحب الطلب مع ذكر من وافق عليها، وتُفحص كل الشروط من جديد (مثل الشهر المقفل).</li>
<li>يرى صاحب الطلب نتيجة طلبه: بانتظار موافقة المدير، تمت الموافقة، مرفوض.</li></ul>"""),
 ("صلاحيات الصفحات", """<h2>صلاحيات كل قائمة وصفحة</h2><p>يضبط مدير النظام صلاحيات كل مستخدم من «النظام ‹ المستخدمون»، مرتبة حسب قوائم البرنامج: الموظفون، الحضور، الرواتب، الأجهزة، النظام.</p><ul>
<li><b>الظهور:</b> لكل صفحة: ظاهرة أو مخفية. الصفحة المخفية لا تظهر في قائمة المستخدم.</li>
<li><b>العمليات داخل الصفحة:</b> لكل عملية واحد من ثلاثة: «مباشر» تُحفظ فوراً، «بموافقة المدير» تُرسل طلباً للموافقة، «ممنوع» يظهر زرها معطّلاً.</li>
<li>الحقول الحسّاسة مثل الأجور لها صلاحيات خاصة: مخفي، مقنّع، عرض، تعديل.</li></ul>"""),
 ("النظام والنسخ الاحتياطي", """<h2>المستخدمون والصلاحيات</h2><p>«النظام ‹ المستخدمون»: أدوار جاهزة (مدير، موارد بشرية، محاسب، مشرف، مشاهدة) أو دور مخصّص بصلاحيات مفصّلة. الأزرار غير المسموحة تظهر معطّلة.</p>
<h2>النسخ وقاعدة البيانات</h2><ul><li>«النظام ‹ النسخ وقاعدة البيانات»: نسخة كاملة الآن، استرجاع، ومجلد النسخ. كل النسخ مشفّرة بكلمة سر.</li>
<li>النسخ التلقائي والقفل عند عدم النشاط من «الإعدادات ‹ التشغيل والقفل».</li>
<li>احتفظ بنسخة خارج الجهاز (فلاش أو سحابة).</li></ul>
<h2>السجلات</h2><p>«النظام ‹ السجلات»: سجل التدقيق وسجل التعديلات في صفحة واحدة.</p>
<h2>الشبكة والحماية</h2><p>«النظام ‹ الشبكة والسيرفر» و«النظام ‹ الحماية والبورتات» للتشغيل على أكثر من جهاز.</p>"""),
 ("الإعدادات العامة", """<h2>الإعدادات</h2><p>زر «الإعدادات» في الأعلى يفتح إعدادات البرنامج العامة في صفحة واحدة، مع قائمة جانبية:</p><ul>
<li><b>عام:</b> نظرة عامة، تخصيص الواجهة، الشاشة الرئيسية، المظهر والألوان، اللغة والمنطقة، الإشعارات والأصوات.</li>
<li><b>الشركة والتقارير:</b> الشركة والهوية (الاسم والشعار والعنوان)، الطباعة وشكل التقارير، التقارير.</li>
<li><b>البرنامج:</b> التشغيل والقفل، عن البرنامج.</li></ul>
<p>زر أداء الجهاز يُخفى أو يظهر من «الإعدادات ‹ نظرة عامة». ابحث عن أي إعداد من مربع البحث أعلى الصفحة.</p>"""),
 ("الترخيص والتحديث", """<h2>التفعيل</h2><p>كود التفعيل مرتبط برقم هذا الجهاز ويعمل مرة واحدة. عند إعادة التثبيت يُطلب كود جديد من المالك، وتبقى البيانات محفوظة وتفتح بنفس كلمة سر قاعدة البيانات.</p>
<h2>التحديث</h2><p>يفحص البرنامج وجود نسخة أحدث عند فتحه ثم كل 6 ساعات ما دام مفتوحاً، والفحص يعمل لكل المستخدمين على كل الأجهزة، بالنسخة الكاملة والعادية. عند توفر نسخة أحدث تظهر نافذة: «تحديث البرنامج الآن» أو «لاحقاً»، وعند اختيار «لاحقاً» تظهر النافذة مرة أخرى بعد 6 ساعات. تُؤخذ نسخة احتياطية تلقائياً قبل التحديث. ويمكن الفحص يدوياً من «النظام ‹ التحديث».</p>
<h2>فحص النظام والصيانة</h2><p>«النظام ‹ فحص النظام والصيانة»: حالة قاعدة البيانات والأجهزة والاتصال، والعمليات البطيئة، والأرشفة.</p>"""),
 ("أسئلة شائعة والدعم", """<h2>أسئلة شائعة</h2>
<p><b>نسيت كلمة سر قاعدة البيانات؟</b> لا يمكن فتح البيانات بدونها، لكن يمكن البدء من جديد واسترجاع نسخة احتياطية.</p>
<p><b>كود التفعيل يقول «استُعمل من قبل»؟</b> اطلب كوداً جديداً من المالك.</p>
<p><b>ساعة البرنامج غير صحيحة؟</b> البرنامج يعتمد على ساعة الكمبيوتر في حسابات الحضور، فتأكد من ضبطها.</p>
<p><b>لا أجد صفحة؟</b> اضغط زر البحث في الأعلى واكتب اسمها.</p>
<h2>الدعم</h2><p>من «النظام ‹ المساعدة والدعم»: مركز المساعدة، الدعم الفني، واتصل بنا.</p>"""),
]

TOPICS_EN = [
 ("What's new in 5.0", """<h2>AUREX HR PRO 5.0</h2><ul>
<li><b>Doors and access control:</b> a new page in Devices › Doors and access control. Each door has a card with a picture of its state: closed, open, always open, door fault, offline. The Open door button opens it directly. Works with Hikvision, Dahua and ZKTeco devices.</li>
<li><b>Open doors from the phone:</b> in the iPhone manager app: the Doors icon on the home screen or More › Doors, then Open door. Needs the «Open doors» permission. It reaches the Android app with its next update.</li>
<li><b>Clearer language everywhere:</b> error messages state the cause and what to do, and confirmations say exactly what will happen.</li>
<li><b>Clearer tables:</b> an empty table shows a line explaining why, and every search box carries the magnifier icon.</li>
<li><b>Field help:</b> hover over hard fields such as «Late grace» to see a short explanation.</li>
<li><b>Quick tour:</b> shown once per user after the update, five steps.</li>
<li><b>Version number:</b> customers see «AUREX HR PRO 5.0»; the internal build number 101.0.0 is for support.</li></ul>
<h2>Home screen</h2>@IMG:home@<h2>Doors page</h2>@IMG:doors@"""),
 ("What's new in 100.53", """<h2>What's new in version 100.53</h2><ul>
<li><b>New menu layout:</b> each module holds its own pages and settings: Employees, Attendance, Payroll, Devices, System. No page appears in two places.</li>
<li><b>Module settings inside each module:</b> «Attendance › Attendance settings», «Payroll › Payroll settings», «Devices › Device settings». The «Settings» button at the top holds general program settings only.</li>
<li><b>Related pages grouped with tabs:</b> for example «System › Backup &amp; database» (backup, database settings, SQL Server) and «System › Help &amp; support».</li>
<li><b>Device performance button:</b> a small icon in the top bar that shows memory, CPU, program speed and network when clicked.</li>
<li><b>On duty now:</b> names are readable in every view mode, with a visible gold scrollbar you can drag.</li>
<li><b>Single punch on a rest day:</b> not counted as a work day; the report shows «Rest day: single punch».</li></ul>"""),
 ("Quick start", """<h2>Quick start</h2><ol>
<li><b>First run:</b> choose a database password and keep it safe; it is asked at every start and cannot be recovered.</li>
<li><b>Activation:</b> copy the device ID and send it to the owner, then paste the activation code and press «Activate». The code works once.</li>
<li><b>Admin account:</b> create the admin account, then the backup password.</li>
<li><b>Basic data:</b> «Employees › Departments», then «Attendance › Shifts &amp; rotation», then «Employees › Employees».</li>
<li><b>Fingerprint device:</b> «Devices › Fingerprint devices»: add the device and pull employees and punches.</li>
<li><b>Review:</b> «Attendance › Attendance &amp; reports», then «Payroll › Payroll».</li></ol>"""),
 ("Home screen and menus", """<h2>Menus</h2><p>The navy bar at the top lists the program modules. Click a module to see its pages, or type in the search box inside the menu. Inside the menu, Alt with a module number moves to that module.</p>
<h2>Top bar</h2><p>Search (or Ctrl+K), notifications, system check, device performance, network, backup, dark mode, language, settings, screen lock (Ctrl+L), and close the program.</p>
<h2>On duty now</h2><ul>
<li><b>By department:</b> all departments are shown; scroll with the mouse wheel or drag the gold scrollbar. «All departments» jumps to a department.</li>
<li><b>All employees:</b> cards that flip automatically. Bottom buttons: previous, pause, next, and small or large cards.</li>
<li><b>States:</b> present now, left, late, not punched, on leave.</li>
<li>Click an employee to open their card. The view mode is chosen from «Settings › Home screen».</li></ul>"""),
 ("Employees", """<h2>Employees</h2><ul>
<li><b>Employees:</b> one file per employee: personal data, department, shift or rotation, rest days, salary and allowances.</li>
<li>The <b>employee number</b> must match the number on the fingerprint device. Employees can be pulled from the device.</li>
<li><b>Departments, employee files, contracts &amp; e-signature, letters, warnings, custody, reviews</b> are all in the «Employees» menu.</li>
<li><b>Live attendance board:</b> a full-screen live view for a large display.</li>
<li>Wages are encrypted in the database and shown only to users with the wages permission.</li></ul>"""),
 ("Attendance and shifts", """<h2>Shifts</h2><p>In «Attendance › Shifts &amp; rotation»: start and end time, grace minutes, break, overtime factor, and weekly days off for each shift. Night shifts across midnight are supported.</p>
<p><b>Rotation:</b> a sequence of shift and rest days (for example 6 work days then 1 rest day) linked to the employee with a cycle start date.</p>
<h2>Rest days</h2><p>An employee's rest day comes from the shift, from the employee file if special rest days are set, or from the rotation. A single punch on a rest day is not counted as a work day; an in and out punch counts as work on a rest day.</p>
<h2>Reports</h2><ul><li><b>Attendance &amp; reports:</b> monthly summary for all employees or a daily detail for one, with print and export, and manual punch entry.</li>
<li><b>Attendance index</b> (a tab on the same page): search by date range for one employee or a group: summary, day by day, hours matrix, punch log.</li>
<li>Colors: green manual in and out, yellow manual out, red single manual punch.</li></ul>
<h2>Attendance settings</h2><p>«Attendance › Attendance settings»: annual leave balance and how it is counted (work days or calendar days).</p>"""),
 ("Leave, overtime and discipline", """<h2>Leaves</h2><p>«Attendance › Leaves»: leave requests, approval and balances. Requests from the mobile app appear here for approval.</p>
<h2>Overtime approval</h2><p>Overtime hours calculated from punches are approved or rejected before they enter payroll.</p>
<h2>Discipline and follow-up</h2><p>«Monthly discipline» summarizes lateness and absence per employee, «Employee follow-up» shows who needs attention, and «Tamper detection» flags suspicious punches.</p>"""),
 ("Payroll", """<h2>Payroll</h2><ul>
<li>Choose the month to calculate base pay, overtime, allowances, bonuses, deductions, loan installments, insurance and tax.</li>
<li>Print, PDF and Excel, and the monthly payslip for one employee or all.</li>
<li>Click an employee name to open their report for any date range.</li></ul>
<h2>Payroll pages</h2><p>Close the month's payroll, employee statements, raises and promotions, loans &amp; advances, bonuses &amp; overtime, final settlement &amp; end of service, and payroll cost.</p>
<h2>Payroll settings</h2><p>«Payroll › Payroll settings»: currency and rounding, tax and social security, overtime rate and late deduction, loan limits and approval limits. Editing needs the «Payroll &amp; leave settings» permission.</p>
<p><b>Important:</b> review the payroll, then close the month from «Close the month's payroll»; a closed month does not change with later edits.</p>"""),
 ("Devices and mobile", """<h2>Fingerprint devices</h2><ol><li>«Devices › Fingerprint devices»: add the device with name, IP address and port (4370 by default).</li>
<li>«Test connection», then «Pull punches» (no duplicates) and «Pull users».</li>
<li>«Set time» syncs the device clock with the computer.</li></ol>
<h2>Device settings</h2><p>«Devices › Device settings»: automatic pull and clock sync, Telegram reports and outage alerts, and employee app settings.</p>
<h2>Mobile link</h2><p>«Devices › Mobile link» has three tabs: «Employee phone link» (a QR code and code for each employee, with the phone on the company network), «Manager phone link» (the Android app), and «iPhone app». Employees send leave and loan requests from the phone for approval.</p>
<p>«Doors &amp; access control», «Cameras» and «Notices &amp; notifications» are in the same menu.</p>"""),
 ("Doors and remote opening", """<h2>Doors and access control</h2><ul>
<li>In «Devices › Doors &amp; access control» each door has a card showing its state: closed, open, always open, door fault, offline.</li>
<li>Each door has the buttons «Open door», «Keep open», «Lock», and «Test connection» to make sure the device can be reached.</li>
<li>To add a door: in «Devices › Fingerprint devices» add or edit the device and set its purpose to doors only, or choose the Dahua brand. Works with Hikvision, Dahua and ZKTeco devices.</li>
<li>The live door log refreshes every 15 seconds and shows entries, denied attempts and remote openings.</li></ul>
<h2>Remote opening from the phone</h2><p>In the iPhone manager app: the Doors icon on the home screen or More › Doors, then Open door. It reaches the Android app with its next update.</p>
<p>The user needs the «Open and control doors remotely» permission, and every opening is logged with the name of the user who did it.</p>"""),
 ("iPhone manager app", """<h2>First setup</h2><ol>
<li>In «Devices › Mobile link» open the «iPhone app» tab.</li>
<li>Create a free fixed name at duckdns.org, enter the name and token, then press «Save and start». The program opens the port on the router and in Windows Firewall and issues a trusted security certificate.</li>
<li>Choose the account and press «Create link code», then scan the code with the iPhone camera within 15 minutes.</li>
<li>Enter the account password once, turn on Face ID or Touch ID sign-in, then from the Safari share button choose «Add to Home Screen». Requires iOS 16.4 or later.</li></ol>
<h2>Connection check</h2><p>If the app does not open from outside the company, press «Check connection» in the same tab. The program checks every step between the iPhone and the server (fixed name, port, firewall, security certificate) and shows the result of each step: OK, Note, Problem. Fix the problems in order from the top, then try the link from an iPhone on mobile data, not on the company network.</p>
<h2>Lost phone</h2><p>Select it under «Linked iPhones» and press «Unlink».</p>"""),
 ("Requests with manager approval", """<h2>Requests with manager approval</h2><p>Some of a user's operations can be set to «Manager approval», such as adding, editing or deleting a manual punch, and editing or deactivating an employee.</p><ul>
<li>When the user performs such an operation it is not saved directly. It is recorded as a request that waits for the manager, and the current data stays unchanged.</li>
<li>The request reaches the manager in a card in the corner of the screen and in the manager phone app. The manager chooses: approve, reject with a reason, or postpone the reminder.</li>
<li>On approval the operation is applied in the requester's name together with the approver's name, and every rule (such as a closed month) is checked again.</li>
<li>The requester sees the result: waiting for manager approval, approved, or rejected.</li></ul>"""),
 ("Page permissions", """<h2>Permissions for each menu and page</h2><p>The system admin sets each user's permissions from «System › Users», ordered by the program menus: Employees, Attendance, Payroll, Devices, System.</p><ul>
<li><b>Visibility:</b> each page is visible or hidden. A hidden page does not appear in the user's menu.</li>
<li><b>Operations inside the page:</b> each operation is one of three: «Direct» saves at once, «Manager approval» sends a request for approval, «Forbidden» shows its button disabled.</li>
<li>Sensitive fields such as wages have their own permissions: hidden, masked, view, edit.</li></ul>"""),
 ("System and backup", """<h2>Users and permissions</h2><p>«System › Users»: ready roles (admin, HR, accountant, supervisor, viewer) or a custom role with detailed permissions. Buttons without permission appear disabled.</p>
<h2>Backup and database</h2><ul><li>«System › Backup &amp; database»: full backup now, restore, and the backup folder. All backups are password encrypted.</li>
<li>Automatic backup and idle lock are in «Settings › Startup &amp; lock».</li>
<li>Keep a copy outside the computer (USB drive or cloud).</li></ul>
<h2>Logs</h2><p>«System › Logs»: the audit log and the change log on one page.</p>
<h2>Network and protection</h2><p>«System › Network &amp; server» and «System › Protection &amp; ports» for running on more than one computer.</p>"""),
 ("General settings", """<h2>Settings</h2><p>The «Settings» button at the top opens the general program settings on one page, with a side list:</p><ul>
<li><b>General:</b> overview, customize interface, home screen, appearance and colors, language and region, notifications and sounds.</li>
<li><b>Company and reports:</b> company &amp; identity (name, logo, address), printing &amp; report design, reports.</li>
<li><b>Program:</b> startup &amp; lock, about.</li></ul>
<p>The device performance button is shown or hidden from «Settings › Overview». Search for any setting from the box at the top of the page.</p>"""),
 ("License and updates", """<h2>Activation</h2><p>The activation code is tied to this computer's device ID and works once. After reinstalling, a new code is needed from the owner; your data stays and opens with the same database password.</p>
<h2>Updates</h2><p>The program checks for a newer version when it starts and then every 6 hours while it stays open. The check runs for every user on every computer, in the full and the standard edition. When a newer version is available a window appears: «Update the app now» or «Later»; after «Later» the window appears again 6 hours later. A backup is taken automatically before updating. You can also check manually from «System › Update».</p>
<h2>System check and maintenance</h2><p>«System › System check &amp; maintenance»: database, device and connection status, slow operations, and archiving.</p>"""),
 ("FAQ and support", """<h2>Frequently asked questions</h2>
<p><b>Forgot the database password?</b> The data cannot be opened without it, but you can start again and restore a backup.</p>
<p><b>Activation code says «already used»?</b> Ask the owner for a new code.</p>
<p><b>Wrong time in the program?</b> Attendance uses the computer clock, so make sure it is correct.</p>
<p><b>Can't find a page?</b> Press the search button at the top and type its name.</p>
<h2>Support</h2><p>From «System › Help &amp; support»: help center, technical support, and contact us.</p>"""),
]


def img_dir():
    import os, sys
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "zkdesk", "assets", "guide")


def _imgs(html, lang):
    """101.0.0: صور حقيقية من البرنامج داخل الدليل: @IMG:name@ ← صورة الشاشة بلغة الواجهة (إن وُجدت)."""
    import os, re
    from PySide6.QtCore import QUrl

    def one(m):
        d = img_dir()
        for nm in ("%s_%s.png" % (m.group(1), lang), "%s_ar.png" % m.group(1)):
            p = os.path.join(d, nm)
            if os.path.exists(p):
                return '<p align="center"><img src="%s" width="520"></p>' % QUrl.fromLocalFile(p).toString()
        return ""
    return re.sub(r"@IMG:(\w+)@", one, html)


def topics():
    """المواضيع بلغة الواجهة الحالية."""
    lang = "en" if get_lang() == "en" else "ar"
    return [(t, _imgs(h, lang)) for t, h in (TOPICS_EN if lang == "en" else TOPICS)]
