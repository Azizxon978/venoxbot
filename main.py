import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from dotenv import load_dotenv
import os

from database import (
    init_db, add_movie, add_episode,
    get_movie_by_code, get_episodes, get_episode,
    get_all_movies, delete_movie, movie_code_exists
)

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID   = int(os.getenv("ADMIN_ID"))

telebot.apihelper.ENABLE_MIDDLEWARE = False

# Agar Telegram blok bo'lsa, proxy ishlatish
PROXY = os.getenv("PROXY", "")   # .env da PROXY=socks5://user:pass@host:port
if PROXY:
    telebot.apihelper.proxy = {"https": PROXY}

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# ─── Foydalanuvchi holatlari (oddiy dict, FSM o'rniga) ──────────
user_states = {}   # {user_id: {"state": ..., "data": {...}}}

STATE_WAIT_CODE     = "wait_code"
STATE_ADMIN_TITLE   = "admin_title"
STATE_ADMIN_CODE    = "admin_code"
STATE_ADMIN_EPISODES = "admin_episodes"


def set_state(uid, state, data=None):
    user_states[uid] = {"state": state, "data": data or {}}


def get_state(uid):
    return user_states.get(uid, {})


def clear_state(uid):
    user_states.pop(uid, None)


# ─── Yordamchi: qism tugmalarini yaratish ───────────────────────
def parts_keyboard(movie_id: int, total: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup(row_width=5)
    buttons = [
        InlineKeyboardButton(str(i), callback_data=f"part_{movie_id}_{i}")
        for i in range(1, total + 1)
    ]
    kb.add(*buttons)
    return kb


# ═══════════════════════════════════════════════════════════════
#  FOYDALANUVCHI TOMON
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(commands=["start"])
def cmd_start(message):
    clear_state(message.from_user.id)
    name = message.from_user.first_name or "Foydalanuvchi"
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("🎬 Kino kodini kiriting", callback_data="enter_code"))
    bot.send_message(
        message.chat.id,
        f"👋 Salom, <b>{name}</b>!\n\n"
        "🎥 <b>Kino Botimizga Xush Kelibsiz!</b>\n\n"
        "Kinoni tomosha qilish uchun quyidagi tugmani bosing 👇",
        reply_markup=kb,
    )


@bot.callback_query_handler(func=lambda c: c.data == "enter_code")
def cb_enter_code(call):
    uid = call.from_user.id
    set_state(uid, STATE_WAIT_CODE)
    bot.answer_callback_query(call.id)
    bot.send_message(
        call.message.chat.id,
        "🔑 Kino <b>kodini</b> yuboring:\n\n📌 Misol: <code>AVATAR1</code>",
    )


# ─── Qism tugmasi bosilganda ─────────────────────────────────────
@bot.callback_query_handler(func=lambda c: c.data.startswith("part_"))
def cb_send_part(call):
    _, movie_id_str, part_str = call.data.split("_")
    movie_id = int(movie_id_str)
    part_num = int(part_str)

    episode  = get_episode(movie_id, part_num)
    if not episode:
        bot.answer_callback_query(call.id, "⚠️ Bu qism topilmadi!", show_alert=True)
        return

    episodes = get_episodes(movie_id)
    total    = len(episodes)

    all_movies  = get_all_movies()
    movie_title = next((m["title"] for m in all_movies if m["id"] == movie_id), "Kino")

    bot.answer_callback_query(call.id)
    bot.send_video(
        call.message.chat.id,
        episode["file_id"],
        caption=(
            f"🎬 <b>{movie_title}</b>\n"
            f"▶️ <b>{part_num}-qism</b> / {total} qism"
        ),
        reply_markup=parts_keyboard(movie_id, total),
    )


# ═══════════════════════════════════════════════════════════════
#  ADMIN TOMON
# ═══════════════════════════════════════════════════════════════

def admin_panel_kb():
    kb = InlineKeyboardMarkup()
    kb.add(
        InlineKeyboardButton("🎬 Kino qo'shish",    callback_data="admin_add"),
        InlineKeyboardButton("📋 Kinolar ro'yxati", callback_data="admin_list"),
    )
    return kb


@bot.message_handler(commands=["admin"])
def cmd_admin(message):
    if message.from_user.id != ADMIN_ID:
        bot.send_message(message.chat.id, "⛔ Siz admin emassiz!")
        return
    clear_state(message.from_user.id)
    bot.send_message(
        message.chat.id,
        "👨‍💼 <b>Admin panel</b>\n\nNimani qilmoqchisiz?",
        reply_markup=admin_panel_kb(),
    )


@bot.callback_query_handler(func=lambda c: c.data == "admin_add")
def cb_admin_add(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "⛔ Ruxsat yo'q!", show_alert=True)
        return
    set_state(call.from_user.id, STATE_ADMIN_TITLE)
    bot.answer_callback_query(call.id)
    bot.edit_message_text(
        "🎬 <b>Yangi kino qo'shish</b>\n\nKino <b>nomini</b> yuboring:",
        call.message.chat.id,
        call.message.message_id,
    )


@bot.callback_query_handler(func=lambda c: c.data == "admin_list")
def cb_admin_list(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "⛔ Ruxsat yo'q!", show_alert=True)
        return
    bot.answer_callback_query(call.id)
    _show_movie_list(call.message.chat.id, call.message.message_id)


def _show_movie_list(chat_id, msg_id=None):
    movies = get_all_movies()
    if not movies:
        text = "📭 Hozircha kinolar yo'q."
        kb   = InlineKeyboardMarkup()
        kb.add(InlineKeyboardButton("🔙 Orqaga", callback_data="admin_back"))
    else:
        text = "📋 <b>Kinolar ro'yxati:</b>\n\n"
        kb   = InlineKeyboardMarkup()
        for m in movies:
            text += (
                f"🎬 <b>{m['title']}</b> | "
                f"Kod: <code>{m['code']}</code> | "
                f"{m['episode_count']} qism\n"
            )
            kb.add(InlineKeyboardButton(
                f"🗑 {m['title']} o'chirish",
                callback_data=f"admin_del_{m['id']}",
            ))
        kb.add(InlineKeyboardButton("🔙 Orqaga", callback_data="admin_back"))

    if msg_id:
        bot.edit_message_text(text, chat_id, msg_id, reply_markup=kb)
    else:
        bot.send_message(chat_id, text, reply_markup=kb)


@bot.callback_query_handler(func=lambda c: c.data.startswith("admin_del_"))
def cb_admin_del(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "⛔ Ruxsat yo'q!", show_alert=True)
        return
    movie_id = int(call.data.split("_")[2])
    delete_movie(movie_id)
    bot.answer_callback_query(call.id, "✅ Kino o'chirildi!", show_alert=True)
    _show_movie_list(call.message.chat.id, call.message.message_id)


@bot.callback_query_handler(func=lambda c: c.data == "admin_back")
def cb_admin_back(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id)
        return
    clear_state(call.from_user.id)
    bot.answer_callback_query(call.id)
    bot.edit_message_text(
        "👨‍💼 <b>Admin panel</b>\n\nNimani qilmoqchisiz?",
        call.message.chat.id,
        call.message.message_id,
        reply_markup=admin_panel_kb(),
    )


# ═══════════════════════════════════════════════════════════════
#  MATN XABARLARI — holat bo'yicha yo'naltirish
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(content_types=["text", "video"])
def handle_message(message):
    uid   = message.from_user.id
    state = get_state(uid).get("state")
    data  = get_state(uid).get("data", {})

    # ── Admin holatlari ─────────────────────────────────────────
    if uid == ADMIN_ID:

        if message.content_type == "text" and message.text == "/done":
            if state == STATE_ADMIN_EPISODES:
                episodes = data.get("episodes", [])
                if not episodes:
                    bot.send_message(uid, "⚠️ Hech qanday qism yuklanmadi.")
                    return
                movie_id = add_movie(data["code"], data["title"])
                for i, fid in enumerate(episodes, start=1):
                    add_episode(movie_id, i, fid)
                clear_state(uid)
                bot.send_message(
                    message.chat.id,
                    f"🎉 <b>«{data['title']}»</b> kinosi qo'shildi!\n"
                    f"🔑 Kod: <code>{data['code']}</code>\n"
                    f"🎬 Qismlar: <b>{len(episodes)} ta</b>",
                )
                return

        if state == STATE_ADMIN_TITLE and message.content_type == "text":
            title = message.text.strip()
            set_state(uid, STATE_ADMIN_CODE, {"title": title})
            bot.send_message(
                message.chat.id,
                f"✅ Kino nomi: <b>{title}</b>\n\n"
                "Endi kino uchun <b>maxsus kod</b> yuboring.\n"
                "📌 Misol: <code>AVATAR1</code>",
            )
            return

        if state == STATE_ADMIN_CODE and message.content_type == "text":
            code = message.text.strip().upper()
            if movie_code_exists(code):
                bot.send_message(
                    message.chat.id,
                    f"⚠️ <b>{code}</b> kodi allaqachon mavjud! Boshqa kod kiriting:",
                )
                return
            set_state(uid, STATE_ADMIN_EPISODES, {**data, "code": code, "episodes": []})
            bot.send_message(
                message.chat.id,
                f"✅ Kod: <code>{code}</code>\n\n"
                f"🎥 Endi <b>«{data['title']}»</b> kinoning qismlarini yuboring.\n"
                "📌 Har bir video navbati bilan yuboring.\n"
                "✔️ Hammasi yuborilgach /done yozing.",
            )
            return

        if state == STATE_ADMIN_EPISODES:
            if message.content_type == "video":
                episodes = data.get("episodes", [])
                episodes.append(message.video.file_id)
                set_state(uid, STATE_ADMIN_EPISODES, {**data, "episodes": episodes})
                bot.send_message(
                    message.chat.id,
                    f"✅ {len(episodes)}-qism qabul qilindi.\n"
                    f"Jami: <b>{len(episodes)} ta qism</b>\n\n"
                    "Keyingi qismni yuboring yoki /done yozing.",
                )
                return
            else:
                bot.send_message(message.chat.id, "⚠️ Faqat <b>video</b> yuboring yoki /done yozing.")
                return

    # ── Foydalanuvchi holatlari ──────────────────────────────────
    if state == STATE_WAIT_CODE and message.content_type == "text":
        code  = message.text.strip().upper()
        movie = get_movie_by_code(code)
        clear_state(uid)

        if not movie:
            kb = InlineKeyboardMarkup()
            kb.add(InlineKeyboardButton("🔄 Qaytadan urinish", callback_data="enter_code"))
            bot.send_message(
                message.chat.id,
                "❌ <b>Bunday kino mavjud emas!</b>\n\nKodni tekshirib qaytadan urinib ko'ring 👇",
                reply_markup=kb,
            )
            return

        episodes = get_episodes(movie["id"])
        if not episodes:
            bot.send_message(message.chat.id, "⚠️ Bu kinoning qismlari hali yuklanmagan.")
            return

        total = len(episodes)
        bot.send_video(
            message.chat.id,
            episodes[0]["file_id"],
            caption=(
                f"🎬 <b>{movie['title']}</b>\n"
                f"▶️ <b>1-qism</b> / {total} qism"
            ),
            reply_markup=parts_keyboard(movie["id"], total),
        )
        return

    # ── Hech qanday holat yo'q ───────────────────────────────────
    if message.content_type == "text" and not message.text.startswith("/"):
        kb = InlineKeyboardMarkup()
        kb.add(InlineKeyboardButton("🎬 Kino kodini kiriting", callback_data="enter_code"))
        bot.send_message(
            message.chat.id,
            "ℹ️ Kino kodini kiritish uchun quyidagi tugmani bosing:",
            reply_markup=kb,
        )


# ═══════════════════════════════════════════════════════════════
#  ISHGA TUSHIRISH
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    init_db()
    print("✅ Ma'lumotlar bazasi tayyor.")
    print("🚀 Bot ishga tushmoqda...")
    bot.infinity_polling(skip_pending=True)
