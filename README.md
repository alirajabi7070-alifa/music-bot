# 🎛 DJ AliFa — ربات موزیک تلگرام

## قابلیت‌ها
- دریافت موزیک → پرسیدن بازه زمانی → پست ویس در کانال
- تشخیص BPM و گام موزیک
- لینک کانال زیر هر پست
- دکمه‌های سریع + ورودی دستی بازه

---

## 🚀 راه‌اندازی گام به گام

### ۱. ساخت ربات در BotFather
1. برو به [@BotFather](https://t.me/BotFather)
2. بنویس `/newbot`
3. اسم بده → username بده
4. توکن رو کپی کن: `7412365890:AAFxxx...`

### ۲. ادمین کردن ربات در کانال
1. کانالت → Manage Channel → Administrators
2. Add Administrator → username ربات رو سرچ کن
3. دسترسی‌های لازم:
   - ✅ Post Messages
   - ✅ Edit Messages

### ۳. گرفتن Channel ID
1. یه پیام توی کانال بذار
2. Forward کن به [@userinfobot](https://t.me/userinfobot)
3. عدد منفی که نشون میده = Channel ID
   مثال: `-1001234567890`

### ۴. دیپلوی روی Railway
1. فایل‌ها رو به یه GitHub repo آپلود کن
2. برو [railway.app](https://railway.app) → New Project → از GitHub
3. بعد از build، برو به Variables و اضافه کن:

| کلید | مثال |
|------|------|
| `BOT_TOKEN` | `7412365890:AAFxxx...` |
| `CHANNEL_ID` | `-1001234567890` |
| `CHANNEL_LINK` | `https://t.me/djalifa` |
| `CHANNEL_NAME` | `DJ AliFa` |

---

## 📱 نحوه استفاده

```
تو:     [فایل موزیک MP3]
ربات:   ✅ موزیک دریافت شد!
        ⏱ مدت کل: 3:45
        ⚡️ BPM: 128
        🎼 گام: A Minor
        از چه ثانیه‌ای تا چه ثانیه‌ای پخش بشه؟
        [0 تا 30s] [0 تا 60s] [میانه 30s]
        [میانه 60s] [کل موزیک]

تو:     30 90   ← یا روی دکمه کلیک کن

ربات:   ✅ در کانال پست شد!
کانال:  🎵 0:30 ← 1:30  (60s)
        ⚡️ BPM: 128
        🎼 گام: A مینور 🎭
        📢 https://t.me/djalifa
```

---

## ⚠️ نکات مهم
- حداکثر حجم فایل: **50 مگابایت**
- فرمت‌ها: MP3, WAV, OGG, FLAC, M4A
- ربات باید **ادمین کانال** باشه
- برای لغو عملیات: `/cancel`
