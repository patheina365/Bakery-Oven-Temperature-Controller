"""Every sentence on the page, in English and Arabic. The LCD itself stays in
English, because a 16x2 LCD has no Arabic letters."""

LANGUAGES = {"en": "English", "ar": "العربية"}

TEXTS = {
    # Page
    "title": ("Bakery oven", "فرن المخبز"),
    "virtual_oven": ("Virtual oven", "فرن افتراضي"),
    "real_oven": ("Real oven", "الفرن الحقيقي"),
    "source": ("Data source", "مصدر البيانات"),
    "dark": ("Dark", "داكن"),
    "light": ("Light", "فاتح"),
    "dark_theme": ("Use the dark theme", "استخدم المظهر الداكن"),
    "light_theme": ("Use the light theme", "استخدم المظهر الفاتح"),
    "controller": ("Controller", "وحدة التحكم"),
    "keypad": ("Keypad", "لوحة المفاتيح"),
    "help_a": ("Temperature, {min}–{max} °C", "الحرارة، من {min} إلى {max}°م"),
    "help_b": ("Minutes, 1–{max}", "الدقائق، من 1 إلى {max}"),
    "help_star": ("Clear", "مسح"),
    "help_hash": ("Start or confirm", "بدء أو تأكيد"),
    "help_d": ("Stop the cycle", "إيقاف الدورة"),
    "real_keypad": ("Use the keypad on the oven. The board does not accept remote keys.",
                    "استخدم لوحة المفاتيح على الفرن. اللوحة لا تقبل أوامر عن بُعد."),
    "open_door": ("Open door", "افتح الباب"),
    "close_door": ("Close door", "أغلق الباب"),
    "add_heat": ("Add 15 °C", "زد 15°م"),
    "restart": ("Restart board", "أعد تشغيل اللوحة"),
    "unplug": ("Unplug or reconnect probe", "افصل أو صِل الحساس"),
    "speed": ("Speed", "السرعة"),
    "temperature": ("Temperature", "الحرارة"),
    "inlet": ("Inlet", "المدخل"),
    "center": ("Center", "الوسط"),
    "upper": ("Upper", "الأعلى"),
    "target": ("Target", "المطلوب"),
    "download": ("Download data", "نزّل البيانات"),
    "chart": ("Temperature over time", "الحرارة مع الوقت"),
    "oven_status": ("Oven status", "حالة الفرن"),
    "oven_drawing": ("Oven drawing", "رسم الفرن"),

    # States
    "IDLE": ("Ready", "جاهز"),
    "PREHEAT": ("Preheat", "تسخين"),
    "BAKE": ("Bake", "خَبز"),
    "RECOVERY": ("Cooling", "تبريد"),
    "VENT": ("Vent", "تهوية"),
    "COMPLETE": ("Done", "انتهى"),
    "FAULT": ("Fault", "عُطل"),

    # What is happening now
    "starting": ("Starting. A closed door stays locked until the first temperature reading.",
                 "جارٍ التشغيل. الباب المغلق يبقى مقفولًا حتى أول قراءة للحرارة."),
    "ready": ("Press A and type a temperature, press B and type the minutes, then press # to start.",
              "اضغط A واكتب الحرارة، ثم B واكتب الدقائق، ثم # للبدء."),
    "preheat": ("Heating to {target} °C. The timer starts when the average reaches {start} °C.",
                "التسخين إلى {target}°م. يبدأ العدّاد عندما يصل المتوسط إلى {start}°م."),
    "bake": ("Holding about {target} °C while the timer runs.",
             "الحفاظ على حوالي {target}°م أثناء عمل العدّاد."),
    "recovery": ("Too hot. Heaters are off, the fan is in reverse and the timer is paused.",
                 "الحرارة زائدة. السخانات مطفأة، والمروحة تعمل عكسيًا، والعدّاد متوقف مؤقتًا."),
    "vent": ("Pulling hot air out for at least {seconds} seconds. The door unlocks when every probe is at {safe} °C or less.",
             "سحب الهواء الساخن لمدة {seconds} ثانية على الأقل. يُفتح القفل عندما تصل كل الحساسات إلى {safe}°م أو أقل."),
    "complete": ("The door is unlocked. Press # to confirm.", "الباب غير مقفول. اضغط # للتأكيد."),
    "time_left": ("{time} left", "باقي {time}"),

    # Faults
    "DS18B20 error": ("A temperature probe stopped answering.", "أحد حساسات الحرارة لا يستجيب."),
    "Over temperature": ("A probe reached the {limit} °C safety limit.", "وصل أحد الحساسات إلى حد الأمان {limit}°م."),
    "Door interlock!": ("The door opened during a cycle.", "فُتح الباب أثناء الدورة."),
    "Preheat too slow": ("The oven did not get hot enough within {slow} minutes.",
                         "لم يسخن الفرن بما يكفي خلال {slow} دقيقة."),
    "door_is_open": ("The door is open.", "الباب مفتوح."),
    "no_reason": ("The board does not send the reason.", "اللوحة لا ترسل السبب."),
    "fault": ("{why} Heaters are off. To reset: {steps}.", "{why} السخانات مطفأة. لإعادة الضبط: {steps}."),
    "do_close": ("close the door", "أغلق الباب"),
    "do_probe": ("reconnect the probe", "أعد توصيل الحساس"),
    "do_wait": ("wait until every probe is below {safe} °C", "انتظر حتى تنزل كل الحساسات عن {safe}°م"),
    "do_then": ("then press #", "ثم اضغط #"),
    "do_press": ("press #", "اضغط #"),
    "comma": (", ", "، "),

    # Real oven connection
    "waiting": ("Waiting for the oven", "في انتظار الفرن"),
    "waiting_text": ("Nothing received yet. In the sketch, set supervisorIp to this computer's address: {ip}.",
                     "لم يصل شيء بعد. اكتب عنوان هذا الجهاز في supervisorIp داخل الكود: \u2066{ip}\u2069."),
    "lost": ("Connection lost", "انقطع الاتصال"),
    "lost_text": ("Last message at {at}, during {state}. The values below are old.",
                  "آخر رسالة الساعة {at}، أثناء: {state}. القيم أدناه قديمة."),
    "receiving": ("Receiving from {ip}.", "الاستقبال من \u2066{ip}\u2069."),

    # Readouts
    "average": ("Average", "المتوسط"),
    "heaters": ("Heaters", "السخانات"),
    "fan": ("Fan", "المروحة"),
    "door": ("Door", "الباب"),
    "buzzer": ("Buzzer", "الصافرة"),
    "degrees": ("{t} °C", "{t}°م"),
    "of_3": ("{n} of 3", "{n} من 3"),
    "forward": ("Forward", "أمامي"),
    "reverse": ("Reverse", "عكسي"),
    "on": ("On", "تعمل"),
    "off": ("Off", "متوقفة"),
    "closed": ("Closed", "مغلق"),
    "locked": ("Closed, locked", "مغلق ومقفول"),
    "open": ("Open", "مفتوح"),
    "no_reading": ("no reading", "لا قراءة"),

    # Under the LCD
    "typing_temperature": ("Set to {temp} °C, {minutes} min. Typing temperature",
                           "الضبط: {temp}°م، {minutes} دقيقة. تكتب الحرارة"),
    "typing_minutes": ("Set to {temp} °C, {minutes} min. Typing minutes",
                       "الضبط: {temp}°م، {minutes} دقيقة. تكتب الدقائق"),
    "lcd_live": ("Live copy of the oven's LCD.", "نسخة مباشرة من شاشة الفرن."),
    "lcd_redrawn": ("Old sketch: it does not send its LCD text, so this may show a different page.",
                    "كود قديم لا يرسل نص الشاشة، لذلك قد تظهر صفحة مختلفة."),

    # Why a key does nothing
    "key_fault": ("Only # works during a fault.", "أثناء العطل يعمل # فقط."),
    "key_unsafe": ("It is not safe to reset yet.", "إعادة الضبط غير آمنة الآن."),
    "key_confirm": ("Press # to confirm.", "اضغط # للتأكيد."),
    "key_vent": ("Keys are ignored until the oven is cool.", "المفاتيح لا تعمل حتى يبرد الفرن."),
    "key_running": ("Only D (stop) works while a cycle runs.", "أثناء الدورة يعمل D (إيقاف) فقط."),
    "key_c": ("C has no job in the sketch.", "المفتاح C ليس له وظيفة في الكود."),
    "key_nothing": ("Nothing to stop. No cycle is running.", "لا توجد دورة لإيقافها."),

    # Chart
    "now": ("now", "الآن"),
    "minutes_ago": ("-{m} min", "قبل {m} د"),
    "latest": ("Latest: {a}, {b} and {c} °C", "آخر قراءة: {a} و{b} و{c}°م"),
}


def translator(lang):
    column = list(LANGUAGES).index(lang)

    def t(key, **values):
        return TEXTS[key][column].format(**values)
    return t
