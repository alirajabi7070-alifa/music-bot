import os
import logging
import tempfile
import re
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters,
    ConversationHandler
)
from pydub import AudioSegment
import librosa
import numpy as np

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ─── تنظیمات محیطی ───────────────────────────────────────────
BOT_TOKEN    = os.environ.get("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
CHANNEL_ID   = os.environ.get("CHANNEL_ID", "@your_channel")      # مثال: -1001234567890
CHANNEL_LINK = os.environ.get("CHANNEL_LINK", "https://t.me/your_channel")
CHANNEL_NAME = os.environ.get("CHANNEL_NAME", "کانال ما")

# ─── مراحل ConversationHandler ───────────────────────────────
WAITING_FOR_RANGE = 1

# ─── ذخیره موزیک در انتظار هر کاربر ─────────────────────────
# { user_id: {"file_path": str, "tmpdir": obj, "duration": float, "file_name": str} }
pending_audio: dict = {}


# ══════════════════════════════════════════════════════════════
#  ابزارهای تحلیل موزیک
# ══════════════════════════════════════════════════════════════

def detect_key(y, sr) -> str:
    chromagram  = librosa.feature.chroma_cqt(y=y, sr=sr)
    chroma_mean = np.mean(chromagram, axis=1)

    major_profile = np.array([6.35,2.23,3.48,2.33,4.38,4.09,
                               2.52,5.19,2.39,3.66,2.29,2.88])
    minor_profile = np.array([6.33,2.68,3.52,5.38,2.60,3.53,
                               2.54,4.75,3.98,2.69,3.34,3.17])
    notes = ['C','C#','D','D#','E','F','F#','G','G#','A','A#','B']

    best_corr, best_key = -np.inf, "C Major"
    for i in range(12):
        rotated = np.roll(chroma_mean, -i)
        for profile, suffix in [(major_profile,"Major"),(minor_profile,"Minor")]:
            corr = np.corrcoef(rotated, profile)[0,1]
            if corr > best_corr:
                best_corr, best_key = corr, f"{notes[i]} {suffix}"
    return best_key


def analyze_music(file_path: str) -> dict:
    y, sr    = librosa.load(file_path, sr=None, mono=True)
    duration = librosa.get_duration(y=y, sr=sr)
    tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
    bpm      = round(float(tempo), 1)
    key      = detect_key(y, sr)
    return {"bpm": bpm, "key": key, "duration": round(duration, 1)}


def cut_audio(file_path: str, start_sec: float, end_sec: float) -> str:
    audio    = AudioSegment.from_file(file_path)
    total_ms = len(audio)
    start_ms = max(0, int(start_sec * 1000))
    end_ms   = min(total_ms, int(end_sec * 1000))
    segment  = audio[start_ms:end_ms]
    out_path = file_path.rsplit(".", 1)[0] + "_cut.ogg"
    segment.export(out_path, format="ogg", codec="libopus")
    return out_path


def format_key_persian(key: str) -> tuple[str, str]:
    """گام رو به فارسی برگردون + ایموجی"""
    if "Major" in key:
        return key.replace("Major", "ماژور"), "😊"
    else:
        return key.replace("Minor", "مینور"), "🎭"


def parse_range(text: str, total_duration: float) -> tuple[float, float] | None:
    """
    ورودی‌های معتبر:
      30 60        →  از ثانیه ۳۰ تا ۶۰
      30-60        →  همون
      30 تا 60     →  همون
      0:30 1:00    →  از 0:30 تا 1:00
    """
    text = text.strip().replace("تا", " ").replace("-", " ").replace(":", " ")
    parts = text.split()

    # تبدیل mm:ss به ثانیه (اگه سه‌تایی بود یعنی دو عدد mm ss بود)
    # پارس عادی دو عدد
    nums = []
    i = 0
    while i < len(parts):
        try:
            nums.append(float(parts[i]))
        except ValueError:
            pass
        i += 1

    if len(nums) < 2:
        return None

    start, end = nums[0], nums[1]
    if start < 0 or end <= start or end > total_duration + 1:
        return None
    end = min(end, total_duration)
    return start, end


# ══════════════════════════════════════════════════════════════
#  هندلرهای ربات
# ══════════════════════════════════════════════════════════════

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🎛 *ربات DJ AliFa — آنالیز موزیک*\n\n"
        "یه فایل موزیک بفرست تا:\n"
        "• بازه زمانی دلخواهت رو ازت بپرسم\n"
        "• اون بخش رو به صورت ویس توی کانال پست کنم\n"
        "• سرعت (BPM) و گام رو زیرش بنویسم\n\n"
        "فرمت‌های پشتیبانی‌شده: MP3 · WAV · OGG · FLAC · M4A\n\n"
        f"📢 کانال: {CHANNEL_LINK}",
        parse_mode="Markdown"
    )


async def handle_audio(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_id = update.effective_user.id

    # پاک‌کردن session قبلی اگه وجود داشت
    if user_id in pending_audio:
        try:
            pending_audio[user_id]["tmpdir"].cleanup()
        except Exception:
            pass
        del pending_audio[user_id]

    audio = update.message.audio or update.message.voice or update.message.document
    if not audio:
        await update.message.reply_text("❌ فایل صوتی معتبر نیست.")
        return ConversationHandler.END

    if audio.file_size and audio.file_size > 50 * 1024 * 1024:
        await update.message.reply_text("❌ فایل خیلی بزرگه! حداکثر ۵۰ مگابایت.")
        return ConversationHandler.END

    msg = await update.message.reply_text("⏳ در حال دریافت و آنالیز موزیک...")

    tmpdir = tempfile.TemporaryDirectory()
    try:
        file      = await audio.get_file()
        file_name = getattr(audio, "file_name", None) or "audio.mp3"
        local_path = os.path.join(tmpdir.name, file_name)
        await file.download_to_drive(local_path)

        await msg.edit_text("🎵 آنالیز BPM و گام...")
        analysis = analyze_music(local_path)

        pending_audio[user_id] = {
            "file_path": local_path,
            "tmpdir":    tmpdir,
            "analysis":  analysis,
            "file_name": file_name,
        }

        dur = analysis["duration"]
        m, s = divmod(int(dur), 60)

        await msg.edit_text(
            f"✅ موزیک دریافت شد!\n\n"
            f"⏱ مدت کل: *{m}:{s:02d}* ({dur} ثانیه)\n"
            f"⚡️ BPM: *{analysis['bpm']}*\n"
            f"🎼 گام: *{analysis['key']}*\n\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"از چه ثانیه‌ای تا چه ثانیه‌ای پخش بشه؟\n\n"
            f"*مثال:*  `30 90`  یا  `0 60`  یا  `45 تا 120`",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("0 تا 30s",  callback_data="range_0_30"),
                    InlineKeyboardButton("0 تا 60s",  callback_data="range_0_60"),
                    InlineKeyboardButton("میانه 30s",  callback_data=f"range_mid30_{dur}"),
                ],
                [
                    InlineKeyboardButton("میانه 60s",  callback_data=f"range_mid60_{dur}"),
                    InlineKeyboardButton("کل موزیک 🎵", callback_data=f"range_full_{dur}"),
                ],
                [InlineKeyboardButton("❌ لغو", callback_data="cancel")]
            ])
        )
        return WAITING_FOR_RANGE

    except Exception as e:
        logger.error(f"handle_audio error: {e}")
        tmpdir.cleanup()
        await msg.edit_text("❌ خطا در پردازش فایل! فرمت رو چک کن.")
        return ConversationHandler.END


async def quick_range_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query   = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    data    = query.data

    if data == "cancel":
        if user_id in pending_audio:
            pending_audio[user_id]["tmpdir"].cleanup()
            del pending_audio[user_id]
        await query.edit_message_text("❌ لغو شد.")
        return ConversationHandler.END

    if user_id not in pending_audio:
        await query.edit_message_text("❌ موزیکی در انتظار نیست. دوباره فایل بفرست.")
        return ConversationHandler.END

    analysis = pending_audio[user_id]["analysis"]
    total    = analysis["duration"]

    # پارس range از callback_data
    if data.startswith("range_0_"):
        end_sec   = float(data.split("_")[2])
        start_sec = 0.0
    elif data.startswith("range_mid30_"):
        mid       = total / 2
        start_sec = max(0, mid - 15)
        end_sec   = min(total, mid + 15)
    elif data.startswith("range_mid60_"):
        mid       = total / 2
        start_sec = max(0, mid - 30)
        end_sec   = min(total, mid + 30)
    elif data.startswith("range_full_"):
        start_sec = 0.0
        end_sec   = total
    else:
        await query.edit_message_text("❌ گزینه نامعتبر.")
        return ConversationHandler.END

    await query.edit_message_text("⏳ در حال آماده‌سازی و ارسال به کانال...")
    await process_and_post(query.message, user_id, start_sec, end_sec, context)
    return ConversationHandler.END


async def receive_range_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_id = update.effective_user.id

    if user_id not in pending_audio:
        await update.message.reply_text("❌ موزیکی در انتظار نیست. دوباره فایل بفرست.")
        return ConversationHandler.END

    analysis = pending_audio[user_id]["analysis"]
    result   = parse_range(update.message.text, analysis["duration"])

    if result is None:
        await update.message.reply_text(
            "❌ فرمت اشتباهه!\n\n"
            "مثال درست:\n"
            "`30 90`  ← از ثانیه ۳۰ تا ۹۰\n"
            "`0 60`   ← از اول تا دقیقه ۱\n"
            "`45 تا 120`",
            parse_mode="Markdown"
        )
        return WAITING_FOR_RANGE

    start_sec, end_sec = result
    msg = await update.message.reply_text("⏳ در حال آماده‌سازی و ارسال به کانال...")
    await process_and_post(msg, user_id, start_sec, end_sec, context)
    return ConversationHandler.END


async def process_and_post(
    msg,
    user_id: int,
    start_sec: float,
    end_sec: float,
    context: ContextTypes.DEFAULT_TYPE
):
    """برش موزیک و پست در کانال"""
    data = pending_audio.get(user_id)
    if not data:
        return

    try:
        analysis  = data["analysis"]
        file_path = data["file_path"]

        # برش
        cut_path = cut_audio(file_path, start_sec, end_sec)

        # فرمت گام فارسی
        key_fa, mood = format_key_persian(analysis["key"])

        # برچسب بازه
        def fmt(s):
            m, sec = divmod(int(s), 60)
            return f"{m}:{sec:02d}" if m > 0 else f"{int(s)}s"

        range_label = f"{fmt(start_sec)} ← {fmt(end_sec)}"
        clip_dur    = round(end_sec - start_sec, 1)

        # کپشن پیام کانال
        caption = (
            f"🎵 *{range_label}* ({clip_dur}s)\n"
            f"━━━━━━━━━━━━━━━━\n"
            f"⚡️ BPM:  `{analysis['bpm']}`\n"
            f"🎼 گام:  `{key_fa}` {mood}\n"
            f"⏱ مدت کل:  `{analysis['duration']}s`\n"
            f"━━━━━━━━━━━━━━━━\n"
            f"📢 {CHANNEL_LINK}"
        )

        # ارسال ویس به کانال
        with open(cut_path, "rb") as voice_file:
            await context.bot.send_voice(
                chat_id=CHANNEL_ID,
                voice=voice_file,
                caption=caption,
                parse_mode="Markdown"
            )

        # تایید به کاربر
        await msg.edit_text(
            f"✅ *با موفقیت در کانال پست شد!*\n\n"
            f"📍 بازه: {range_label}\n"
            f"⚡️ BPM: {analysis['bpm']}\n"
            f"🎼 گام: {key_fa} {mood}\n\n"
            f"🔗 {CHANNEL_LINK}",
            parse_mode="Markdown"
        )

    except Exception as e:
        logger.error(f"process_and_post error: {e}")
        await msg.edit_text(
            "❌ خطا در ارسال به کانال!\n"
            "مطمئن شو ربات ادمین کانال باشه."
        )
    finally:
        try:
            data["tmpdir"].cleanup()
        except Exception:
            pass
        if user_id in pending_audio:
            del pending_audio[user_id]


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_id = update.effective_user.id
    if user_id in pending_audio:
        pending_audio[user_id]["tmpdir"].cleanup()
        del pending_audio[user_id]
    await update.message.reply_text("❌ عملیات لغو شد.")
    return ConversationHandler.END


# ══════════════════════════════════════════════════════════════
#  اجرای ربات
# ══════════════════════════════════════════════════════════════

def main():
    app = Application.builder().token(BOT_TOKEN).build()

    conv = ConversationHandler(
        entry_points=[
            MessageHandler(
                filters.AUDIO | filters.VOICE | filters.Document.AUDIO,
                handle_audio
            )
        ],
        states={
            WAITING_FOR_RANGE: [
                CallbackQueryHandler(quick_range_callback),
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_range_text),
            ]
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        per_user=True,
        per_chat=True,
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(conv)

    logger.info("🤖 Bot is running...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
