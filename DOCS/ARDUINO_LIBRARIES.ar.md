<div dir="rtl">

# مكتبات Arduino الخاصة بـ ESP32

[English](ARDUINO_LIBRARIES.md)

كل ما تحتاج تثبيته في Arduino IDE قبل رفع الملف `BakeryOvenController.ino`:
**حزمة لوحة واحدة وخمس مكتبات**.

## 1. ثبّت حزمة لوحة ESP32

1. افتح **File → Preferences**.
2. الصق هذا الرابط في **Additional boards manager URLs**:

</div>

```
https://espressif.github.io/arduino-esp32/package_esp32_index.json
```

<div dir="rtl">

3. افتح **Tools → Board → Boards Manager** وابحث عن `esp32`.
4. اختر **esp32 by Espressif Systems**، الإصدار **3.3.13**، واضغط **Install**.

الكود يعمل أيضًا مع مترجم الإصدار 4.0.0، لكنه جديد جدًا (نوفمبر 2026)، لذلك 3.3.13 هو الاختيار الأكثر أمانًا.

لا تثبّت *Arduino ESP32 Boards* من Arduino، فهي للوحة أخرى.

## 2. ثبّت المكتبات الخمس

افتح **Tools → Manage Libraries**، وابحث عن كل اسم، وتأكد من المؤلف، ثم اضغط **Install**.

| الاسم في Library Manager | المؤلف | الإصدار | الملف | الاستخدام |
|---|---|---|---|---|
| **Keypad** | Mark Stanley, Alexander Brevig | 3.1.1 | `Keypad.h` | لوحة المفاتيح 4×4 |
| **OneWire** | Jim Studt, Paul Stoffregen وآخرون | 2.3.8 | `OneWire.h` | خط توصيل الحساسات |
| **DallasTemperature** | Miles Burton وآخرون | 4.1.0 | `DallasTemperature.h` | قراءة حساسات DS18B20 |
| **LiquidCrystal I2C** | Frank de Brabander | 1.1.2 | `LiquidCrystal_I2C.h` | شاشة LCD مقاس 16×2 |
| **ESP32Servo** | Kevin Harrington, John K. Bennett | 6.0.0 | `ESP32Servo.h` | سيرفو قفل الباب |

- إذا طلب البرنامج تثبيت مكتبات أخرى تعتمد عليها إحدى هذه المكتبات، اختر **Install all**.
- توجد مكتبات LCD كثيرة بأسماء متشابهة. تأكد من المؤلف: **Frank de Brabander**.
- استخدم **ESP32Servo** وليس **Servo**. مكتبة Servo العادية لا تدعم ESP32.

## 3. لا تثبّت هذه

هذه الملفات تأتي مع حزمة اللوحة أو مع المترجم.

| الملف | الاستخدام |
|---|---|
| `WiFi.h`, `WiFiUdp.h` | الواي فاي وإرسال الرسائل إلى لوحة المتابعة |
| `Wire.h` | اتصال I²C الخاص بالشاشة |
| `math.h`, `stdlib.h`, `string.h`, `stdio.h` | دوال لغة C القياسية |

مكتبة **WiFi** المنفصلة في Library Manager خاصة بلوحات Arduino القديمة. إذا ثبّتها، فاحذفها.

## 4. افتح الكود وافحصه وارفعه

1. افتح `CODE/BakeryOvenController.ino`. سيقول البرنامج إن الملف يجب أن يكون داخل مجلد بنفس الاسم. اضغط **OK**. لوحة المتابعة ستجده أيضًا.
2. اختر **Tools → Board → esp32 → ESP32 Dev Module**.
3. عدّل هذه الأسطر في أول الكود (`supervisorIp` هو عنوان الجهاز الذي يشغّل لوحة المتابعة):

</div>

```cpp
const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
IPAddress supervisorIp(192, 168, 1, 100);
```

<div dir="rtl">

شريحة ESP32 تعمل على واي فاي **2.4 GHz** فقط. لا ترفع كلمة السر الحقيقية على GitHub.

4. اضغط **Verify** (✓).
5. وصّل كابل USB، واختر المنفذ من **Tools → Port**، ثم اضغط **Upload** (→).

## 5. أخطاء شائعة

| الرسالة | الحل |
|---|---|
| `Keypad.h: No such file or directory` (أو أي ملف آخر) | المكتبة غير مثبتة. راجع جدول الخطوة 2 |
| `WiFi.h: No such file or directory` | اللوحة المختارة خطأ. اختر **ESP32 Dev Module** |
| `redefinition of enumerator 'IDLE'` | لديك الكود القديم. مكتبة Keypad تستخدم الاسم `IDLE`. استخدم الملف الحالي في `CODE/` |
| `no member named 'init'` أو `'class LiquidCrystal_I2C' has no member` | مكتبة LCD خطأ. احذفها وثبّت مكتبة Frank de Brabander |
| `LiquidCrystal I2C claims to run on avr architecture(s)` | مجرد تحذير. تجاهله |
| `Multiple libraries were found for "…"` | مجرد تحذير. إذا ظهر معه خطأ، احذف النسخة التي لا تحتاجها |
| `Failed to connect to ESP32` | اضغط زر **BOOT** على اللوحة باستمرار عند ظهور `Connecting…` |
| لا يوجد منفذ في **Tools → Port** | جرّب كابل USB ينقل البيانات. إذا لم ينجح، ثبّت تعريف شريحة USB الموجودة على لوحتك (CP210x أو CH340) |
| الشاشة تضيء ولا يظهر نص | لفّ برغي التباين خلف الشاشة. إذا بقيت فارغة، غيّر `0x27` إلى `0x3F` في الكود |

## كيف تم الفحص

يترجم GitHub الكود بمترجم ESP32 الحقيقي بعد كل push، بإصدارات المكتبات أعلاه
ومع حزمة ESP32 بالإصدارين 3.3.13 و4.0.0. راجع [صفحة Actions](https://github.com/movdy2/Bakery-Oven-Temperature-Controller/actions).
لم يُجرَّب الكود على لوحة حقيقية بعد.

</div>
