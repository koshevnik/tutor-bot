import telebot
from telebot import types
from datetime import datetime, timedelta
import sqlite3
import threading
import schedule
import time
import os

TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', '8677327099:AAGULqK7FVBnyvm-SBbos0wxsTgXS8Dx10Y')
ADMIN_ID = 965552377
bot = telebot.TeleBot(TOKEN)

DB_NAME = 'tutor_bot.db'
user_states = {}
user_appointment_data = {}

def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            last_name TEXT,
            role TEXT DEFAULT 'student'
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER,
            date TEXT,
            time TEXT,
            subject TEXT,
            notes TEXT,
            status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES users (user_id)
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_user_id INTEGER,
            to_user_id INTEGER,
            message_text TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS materials (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            description TEXT,
            file_id TEXT,
            subject TEXT,
            added_by INTEGER,
            added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS time_slots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            time TEXT UNIQUE,
            is_active BOOLEAN DEFAULT 1
        )
    ''')
    conn.commit()

    cursor.execute('SELECT COUNT(*) FROM time_slots')
    if cursor.fetchone()[0] == 0:
        default_times = ["10:00", "12:00", "14:00", "16:00", "18:00"]
        for t in default_times:
            cursor.execute('INSERT INTO time_slots (time) VALUES (?)', (t,))
    conn.commit()
    conn.close()

def register_user(user_id, username, first_name, last_name):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute('SELECT user_id FROM users WHERE user_id = ?', (user_id,))
    exists = cursor.fetchone()

    if exists:
        cursor.execute('''
            UPDATE users
            SET username = ?, first_name = ?, last_name = ?
            WHERE user_id = ?
        ''', (username, first_name, last_name, user_id))
    else:
        role = 'admin' if user_id == ADMIN_ID else 'student'
        cursor.execute('''
            INSERT INTO users (user_id, username, first_name, last_name, role)
            VALUES (?, ?, ?, ?, ?)
        ''', (user_id, username, first_name, last_name, role))

    conn.commit()
    conn.close()

@bot.message_handler(commands=['start'])
def handle_start(message):
    user_id = message.from_user.id
    username = message.from_user.username or "Нет username"
    first_name = message.from_user.first_name or "Нет имени"
    last_name = message.from_user.last_name or ""

    register_user(user_id, username, first_name, last_name)

    if user_id == ADMIN_ID:
        show_admin_menu(message.chat.id)
    else:
        show_student_menu(message.chat.id)

def show_admin_menu(chat_id):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    btn1 = types.KeyboardButton("📋 Заявки на занятия")
    btn2 = types.KeyboardButton("📅 Расписание")
    btn3 = types.KeyboardButton("👥 Мои ученики")
    btn4 = types.KeyboardButton("📚 Учебные материалы")
    btn5 = types.KeyboardButton("💬 Сообщения от учеников")
    btn6 = types.KeyboardButton("⚙️ Настройки")
    markup.add(btn1, btn2, btn3, btn4, btn5, btn6)

    welcome_text = (
        "👨‍🏫 *Панель репетитора*\n\n"
        "Добро пожаловать в систему управления занятиями!\n\n"
        "Здесь вы можете:\n"
        "• Просматривать и подтверждать заявки\n"
        "• Управлять расписанием\n"
        "• Общаться с учениками\n"
        "• Делиться материалами"
    )
    bot.send_message(chat_id, welcome_text, parse_mode='Markdown', reply_markup=markup)

def show_student_menu(chat_id):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    btn1 = types.KeyboardButton("📝 Записаться на занятие")
    btn2 = types.KeyboardButton("📅 Мои записи")
    btn3 = types.KeyboardButton("📚 Материалы")
    btn4 = types.KeyboardButton("💬 Связаться с репетитором")
    btn5 = types.KeyboardButton("❓ Помощь")
    markup.add(btn1, btn2, btn3, btn4, btn5)

    welcome_text = (
        "🎓 *Образовательная платформа*\n\n"
        "Добро пожаловать! Здесь вы можете записаться на занятие, "
        "получить материалы и связаться с репетитором.\n\n"
        "Выберите действие в меню ниже:"
    )
    bot.send_message(chat_id, welcome_text, parse_mode='Markdown', reply_markup=markup)

@bot.message_handler(func=lambda message: message.text == "📝 Записаться на занятие")
def book_appointment_start(message):
    user_id = message.from_user.id
    user_states[user_id] = 'booking_subject'
    user_appointment_data[user_id] = {}

    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    btn1 = types.KeyboardButton("Математика")
    btn2 = types.KeyboardButton("Физика")
    btn3 = types.KeyboardButton("Информатика")
    btn4 = types.KeyboardButton("Программирование")
    btn5 = types.KeyboardButton("❌ Отмена")
    markup.add(btn1, btn2, btn3, btn4, btn5)

    bot.send_message(
        message.chat.id,
        "📚 Выберите предмет занятия:",
        reply_markup=markup
    )

@bot.message_handler(func=lambda message: user_states.get(message.from_user.id) == 'booking_subject')
def booking_subject(message):
    user_id = message.from_user.id

    if message.text == "❌ Отмена":
        cancel_booking(message)
        return

    if message.text in ["Математика", "Физика", "Информатика", "Программирование"]:
        user_appointment_data[user_id]['subject'] = message.text
        user_states[user_id] = 'booking_date'
        show_date_selection(message.chat.id)
    else:
        bot.send_message(message.chat.id, "Пожалуйста, выберите предмет из предложенных вариантов или нажмите '❌ Отмена'.")

def show_date_selection(chat_id):
    markup = types.InlineKeyboardMarkup(row_width=3)
    today = datetime.now()
    dates = []

    for i in range(7):
        date = today + timedelta(days=i)
        if date.weekday() < 5:
            date_str = date.strftime("%d.%m.%Y")
            day_name = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"][date.weekday()]
            dates.append(types.InlineKeyboardButton(
                f"{day_name} {date_str}",
                callback_data=f"date_{date.strftime('%Y-%m-%d')}"
            ))

    for i in range(0, len(dates), 3):
        row = dates[i:i+3]
        if row:
            markup.row(*row)

    markup.add(types.InlineKeyboardButton("❌ Отменить запись", callback_data="cancel_booking"))

    bot.send_message(
        chat_id,
        "📅 Выберите дату занятия или нажмите 'Отменить запись' для отмены:",
        reply_markup=markup
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith('date_'))
def select_date(call):
    user_id = call.from_user.id
    date_str = call.data[5:]

    if user_id not in user_appointment_data:
        bot.answer_callback_query(call.id, "Произошла ошибка. Начните запись заново.")
        show_student_menu(call.message.chat.id)
        return

    user_appointment_data[user_id]['date'] = date_str
    user_states[user_id] = 'booking_time'

    bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
    show_time_selection(call.message)
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data == "cancel_booking")
def cancel_booking_via_callback(call):
    user_id = call.from_user.id

    if user_id in user_states:
        del user_states[user_id]
    if user_id in user_appointment_data:
        del user_appointment_data[user_id]

    try:
        bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
    except:
        pass

    show_student_menu(call.message.chat.id)
    bot.answer_callback_query(call.id, "Запись отменена")
    bot.send_message(call.message.chat.id, "❌ Запись на занятие отменена. Вы вернулись в главное меню.")

def show_time_selection(message):
    user_id = message.chat.id
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    date_str = user_appointment_data.get(user_id, {}).get('date', datetime.now().strftime("%Y-%m-%d"))

    cursor.execute('SELECT time FROM time_slots WHERE is_active = 1 ORDER BY time')
    available = cursor.fetchall()
    available_times = [row[0] for row in available]

    cursor.execute('''
        SELECT time FROM appointments
        WHERE date = ? AND status IN ('pending', 'confirmed')
    ''', (date_str,))
    booked_times = set(row[0] for row in cursor.fetchall())
    conn.close()

    markup = types.InlineKeyboardMarkup(row_width=3)

    has_available = False
    for time_slot in available_times:
        if time_slot in booked_times:
            btn = types.InlineKeyboardButton(
                f"🕐 {time_slot} (занято)",
                callback_data="time_booked"
            )
        else:
            has_available = True
            btn = types.InlineKeyboardButton(
                f"🕐 {time_slot}",
                callback_data=f"time_{time_slot}"
            )
        markup.add(btn)

    if not has_available:
        markup.add(types.InlineKeyboardButton("🔙 Назад к датам", callback_data="back_to_dates"))

    markup.add(types.InlineKeyboardButton("❌ Отменить запись", callback_data="cancel_booking"))

    bot.send_message(
        message.chat.id,
        "⏰ Выберите время занятия или нажмите 'Отменить запись' для отмены:",
        reply_markup=markup
    )

@bot.callback_query_handler(func=lambda call: call.data == "time_booked")
def handle_booked_time(call):
    bot.answer_callback_query(call.id, "Это время уже занято. Выберите другое время или другую дату.")

@bot.callback_query_handler(func=lambda call: call.data == "back_to_dates")
def handle_back_to_dates(call):
    show_date_selection(call.message.chat.id)
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data.startswith('time_'))
def select_time(call):
    user_id = call.from_user.id
    time_str = call.data[5:]

    if user_id not in user_appointment_data:
        bot.answer_callback_query(call.id, "Произошла ошибка. Начните запись заново.")
        show_student_menu(call.message.chat.id)
        return

    user_appointment_data[user_id]['time'] = time_str
    user_states[user_id] = 'booking_notes'

    bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)

    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add(types.KeyboardButton("Пропустить"), types.KeyboardButton("❌ Отмена"))

    bot.send_message(
        call.message.chat.id,
        "📝 Напишите тему или примечания к занятию (или нажмите 'Пропустить'/'Отмена'):",
        reply_markup=markup
    )
    bot.answer_callback_query(call.id)

@bot.message_handler(func=lambda message: user_states.get(message.from_user.id) == 'booking_notes')
def booking_notes(message):
    user_id = message.from_user.id

    if message.text == "❌ Отмена":
        cancel_booking(message)
        return

    if message.text == "Пропустить":
        notes = ""
    else:
        notes = message.text

    user_appointment_data[user_id]['notes'] = notes

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO appointments (student_id, date, time, subject, notes)
        VALUES (?, ?, ?, ?, ?)
    ''', (
        user_id,
        user_appointment_data[user_id]['date'],
        user_appointment_data[user_id]['time'],
        user_appointment_data[user_id]['subject'],
        notes
    ))
    conn.commit()
    conn.close()

    formatted_date = datetime.strptime(
        user_appointment_data[user_id]['date'], "%Y-%m-%d"
    ).strftime("%d.%m.%Y")

    confirmation = (
        f"✅ *Заявка отправлена!*\n\n"
        f"📚 Предмет: {user_appointment_data[user_id]['subject']}\n"
        f"📅 Дата: {formatted_date}\n"
        f"⏰ Время: {user_appointment_data[user_id]['time']}\n"
        f"📝 Примечания: {notes if notes else 'Нет'}\n\n"
        f"⏳ Ожидайте подтверждения от репетитора.\n"
        f"ℹ️ Если вы хотите отменить запись, обратитесь к репетитору."
    )

    notify_admin_new_booking(user_id, user_appointment_data[user_id])

    del user_states[user_id]
    del user_appointment_data[user_id]

    show_student_menu(message.chat.id)
    bot.send_message(message.chat.id, confirmation, parse_mode='Markdown')

def notify_admin_new_booking(student_id, appointment_data):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('SELECT first_name, username FROM users WHERE user_id = ?', (student_id,))
    student = cursor.fetchone()
    conn.close()

    if student is None:
        student_name = f"ID: {student_id}"
        student_username = "Нет username"
    else:
        student_name = student[0] if student[0] else f"ID: {student_id}"
        student_username = f"@{student[1]}" if student[1] else "Нет username"

    formatted_date = datetime.strptime(appointment_data['date'], "%Y-%m-%d").strftime("%d.%m.%Y")

    notification = (
        f"🔔 *Новая заявка на занятие*\n\n"
        f"👤 Ученик: {student_name} ({student_username})\n"
        f"📚 Предмет: {appointment_data['subject']}\n"
        f"📅 Дата: {formatted_date}\n"
        f"⏰ Время: {appointment_data['time']}\n"
        f"📝 Примечания: {appointment_data.get('notes', 'Нет')}"
    )

    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("✅ Подтвердить", callback_data=f"confirm_{student_id}_{appointment_data['date']}_{appointment_data['time']}"),
        types.InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_{student_id}_{appointment_data['date']}_{appointment_data['time']}")
    )

    bot.send_message(ADMIN_ID, notification, parse_mode='Markdown', reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('confirm_') or call.data.startswith('reject_'))
def handle_appointment_response(call):
    action, student_id, date_str, time_str = call.data.split('_')

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    if action == 'confirm':
        cursor.execute('''
            UPDATE appointments
            SET status = 'confirmed'
            WHERE student_id = ? AND date = ? AND time = ?
        ''', (student_id, date_str, time_str))

        formatted_date = datetime.strptime(date_str, "%Y-%m-%d").strftime("%d.%m.%Y")

        bot.send_message(
            int(student_id),
            f"✅ *Занятие подтверждено!*\n\n"
            f"📅 {formatted_date} в {time_str}\n\n"
            f"Жду вас на занятии!",
            parse_mode='Markdown'
        )

        updated_text = f"{call.message.text}\n\n✅ *Подтверждено*"

    elif action == 'reject':
        cursor.execute('''
            UPDATE appointments
            SET status = 'rejected'
            WHERE student_id = ? AND date = ? AND time = ?
        ''', (student_id, date_str, time_str))

        bot.send_message(
            int(student_id),
            "❌ К сожалению, заявка отклонена. Выберите другое время или свяжитесь с репетитором.",
            parse_mode='Markdown'
        )

        updated_text = f"{call.message.text}\n\n❌ *Отклонено*"

    conn.commit()
    conn.close()

    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("✅ Подтверждено" if action == 'confirm' else "✅ Подтвердить",
                                   callback_data="already_processed"),
        types.InlineKeyboardButton("❌ Отклонено" if action == 'reject' else "❌ Отклонить",
                                   callback_data="already_processed")
    )

    try:
        bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text=updated_text,
            parse_mode='Markdown',
            reply_markup=markup
        )
    except Exception as e:
        print(f"Ошибка при редактировании: {e}")

    bot.answer_callback_query(call.id, "Готово!")

@bot.callback_query_handler(func=lambda call: call.data == "already_processed")
def handle_processed_callback(call):
    bot.answer_callback_query(call.id, "Эта заявка уже обработана")

def cancel_booking(message):
    user_id = message.from_user.id

    if user_id in user_states:
        del user_states[user_id]
    if user_id in user_appointment_data:
        del user_appointment_data[user_id]

    show_student_menu(message.chat.id)
    bot.send_message(message.chat.id, "❌ Запись на занятие отменена. Вы вернулись в главное меню.")

@bot.message_handler(commands=['cancel'])
def cmd_cancel(message):
    if message.from_user.id in user_states:
        cancel_booking(message)
    else:
        bot.send_message(message.chat.id, "Нет активных действий для отмены.")
        if message.from_user.id == ADMIN_ID:
            show_admin_menu(message.chat.id)
        else:
            show_student_menu(message.chat.id)

@bot.message_handler(func=lambda message: message.text == "💬 Связаться с репетитором")
def contact_tutor(message):
    user_id = message.from_user.id
    user_states[user_id] = 'messaging'

    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add(types.KeyboardButton("❌ Отмена"))

    bot.send_message(
        message.chat.id,
        "💬 Напишите ваше сообщение для репетитора:",
        reply_markup=markup
    )

@bot.message_handler(func=lambda message: user_states.get(message.from_user.id) == 'messaging')
def handle_message_to_tutor(message):
    user_id = message.from_user.id

    if message.text == "❌ Отмена":
        del user_states[user_id]
        show_student_menu(message.chat.id)
        bot.send_message(message.chat.id, "Отправка сообщения отменена.")
        return

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO messages (from_user_id, to_user_id, message_text)
        VALUES (?, ?, ?)
    ''', (user_id, ADMIN_ID, message.text))
    conn.commit()
    conn.close()

    student_info = f"👤 От: {message.from_user.first_name}"
    if message.from_user.username:
        student_info += f" (@{message.from_user.username})"

    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("✏️ Ответить", callback_data=f"reply_{user_id}"))

    bot.send_message(
        ADMIN_ID,
        f"📨 *Новое сообщение*\n{student_info}\n\n💬 {message.text}",
        parse_mode='Markdown',
        reply_markup=markup
    )

    del user_states[user_id]
    show_student_menu(message.chat.id)
    bot.send_message(message.chat.id, "✅ Сообщение отправлено! Репетитор скоро ответит.")

@bot.callback_query_handler(func=lambda call: call.data.startswith('reply_'))
def reply_to_student(call):
    student_id = int(call.data[6:])
    user_states[call.from_user.id] = f'replying_{student_id}'

    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add(types.KeyboardButton("❌ Отмена"))

    bot.send_message(
        call.message.chat.id,
        f"✏️ Напишите ответ ученику (ID: {student_id}):",
        reply_markup=markup
    )
    bot.answer_callback_query(call.id)

@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and
                                          user_states.get(message.from_user.id, '').startswith('replying_'))
def handle_reply_to_student(message):
    student_id = int(user_states[message.from_user.id].split('_')[1])

    if message.text == "❌ Отмена":
        del user_states[message.from_user.id]
        show_admin_menu(message.chat.id)
        bot.send_message(message.chat.id, "Ответ отменен.")
        return

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO messages (from_user_id, to_user_id, message_text)
        VALUES (?, ?, ?)
    ''', (ADMIN_ID, student_id, message.text))
    conn.commit()
    conn.close()

    try:
        bot.send_message(
            student_id,
            f"📨 *Сообщение от репетитора:*\n\n💬 {message.text}",
            parse_mode='Markdown'
        )
        bot.send_message(message.chat.id, "✅ Ответ отправлен!")
    except:
        bot.send_message(message.chat.id, "❌ Не удалось отправить сообщение ученику.")

    del user_states[message.from_user.id]
    show_admin_menu(message.chat.id)

@bot.message_handler(func=lambda message: message.text == "📋 Заявки на занятия" and message.from_user.id == ADMIN_ID)
def show_pending_appointments(message):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute('''
        SELECT a.id, a.student_id, a.date, a.time, a.subject, a.notes, a.status, u.first_name, u.username
        FROM appointments a
        JOIN users u ON a.student_id = u.user_id
        WHERE a.status = 'pending'
        ORDER BY a.date, a.time
    ''')

    appointments = cursor.fetchall()

    cursor.execute('''
        SELECT a.id, a.student_id, a.date, a.time, a.subject, a.notes, a.status, u.first_name, u.username
        FROM appointments a
        JOIN users u ON a.student_id = u.user_id
        WHERE a.status = 'confirmed'
        ORDER BY a.date, a.time
        LIMIT 5
    ''')

    confirmed_appointments = cursor.fetchall()
    conn.close()

    if not appointments and not confirmed_appointments:
        bot.send_message(message.chat.id, "📋 Нет заявок на занятия.")
        return

    if appointments:
        bot.send_message(message.chat.id, "📋 *Ожидающие заявки:*", parse_mode='Markdown')

        for app in appointments:
            formatted_date = datetime.strptime(app[2], "%Y-%m-%d").strftime("%d.%m.%Y")
            student_name = app[7] or "Неизвестный"
            student_username = f"@{app[8]}" if app[8] else "Нет username"

            text = (
                f"📌 *Заявка #{app[0]}*\n"
                f"👤 {student_name} ({student_username})\n"
                f"📚 {app[4]}\n"
                f"📅 {formatted_date} в {app[3]}\n"
                f"📝 {app[5] if app[5] else 'Нет примечаний'}"
            )

            markup = types.InlineKeyboardMarkup(row_width=2)
            markup.add(
                types.InlineKeyboardButton("✅ Подтвердить", callback_data=f"confirm_{app[1]}_{app[2]}_{app[3]}"),
                types.InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_{app[1]}_{app[2]}_{app[3]}")
            )

            bot.send_message(message.chat.id, text, parse_mode='Markdown', reply_markup=markup)

    if confirmed_appointments:
        bot.send_message(message.chat.id, "✅ *Подтвержденные занятия:*", parse_mode='Markdown')

        for app in confirmed_appointments:
            formatted_date = datetime.strptime(app[2], "%Y-%m-%d").strftime("%d.%m.%Y")
            student_name = app[7] or "Неизвестный"

            text = (
                f"✅ {app[4]}\n"
                f"👤 {student_name}\n"
                f"📅 {formatted_date} в {app[3]}"
            )

            bot.send_message(message.chat.id, text, parse_mode='Markdown')

@bot.message_handler(func=lambda message: message.text == "📅 Расписание" and message.from_user.id == ADMIN_ID)
def show_schedule_admin(message):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    today = datetime.now().strftime("%Y-%m-%d")

    cursor.execute('''
        SELECT a.date, a.time, a.subject, a.status, u.first_name, a.student_id
        FROM appointments a
        JOIN users u ON a.student_id = u.user_id
        WHERE a.date >= ? AND a.status = 'confirmed'
        ORDER BY a.date, a.time
    ''', (today,))

    appointments = cursor.fetchall()
    conn.close()

    if not appointments:
        bot.send_message(message.chat.id, "📅 Нет предстоящих подтвержденных занятий.\n\n"
                                         "Проверьте раздел '📋 Заявки на занятия' для подтверждения новых заявок.")
        return

    schedule_text = "📅 *Расписание занятий:*\n\n"
    current_date = ""

    for app in appointments:
        formatted_date = datetime.strptime(app[0], "%Y-%m-%d").strftime("%d.%m.%Y")

        if formatted_date != current_date:
            current_date = formatted_date
            schedule_text += f"\n*{current_date}:*\n"

        schedule_text += f"🕐 {app[1]} - {app[2]} (👤 {app[4]})\n"

    bot.send_message(message.chat.id, schedule_text, parse_mode='Markdown')

@bot.message_handler(func=lambda message: message.text == "📅 Мои записи")
def show_my_appointments(message):
    user_id = message.from_user.id
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute('''
        SELECT id, date, time, subject, status, notes
        FROM appointments
        WHERE student_id = ?
        ORDER BY date DESC, time DESC
        LIMIT 10
    ''', (user_id,))

    appointments = cursor.fetchall()
    conn.close()

    if not appointments:
        bot.send_message(message.chat.id, "📅 У вас пока нет записей на занятия.")
        return

    response = "📅 *Ваши записи:*\n\n"
    status_map = {
        'pending': '⏳ Ожидает',
        'confirmed': '✅ Подтверждено',
        'rejected': '❌ Отклонено'
    }

    for app in appointments:
        formatted_date = datetime.strptime(app[1], "%Y-%m-%d").strftime("%d.%m.%Y")
        response += (
            f"📚 {app[3]}\n"
            f"📅 {formatted_date} в {app[2]}\n"
            f"📊 Статус: {status_map.get(app[4], app[4])}\n"
            f"{'📝 ' + app[5] if app[5] else ''}\n"
            f"➖➖➖➖➖➖\n"
        )

    bot.send_message(message.chat.id, response, parse_mode='Markdown')

@bot.message_handler(func=lambda message: message.text == "📚 Материалы")
def show_materials(message):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('SELECT title, description, subject FROM materials ORDER BY added_at DESC LIMIT 20')
    materials = cursor.fetchall()
    conn.close()

    if not materials:
        bot.send_message(message.chat.id, "📚 Пока нет учебных материалов.")
        return

    response = "📚 *Учебные материалы:*\n\n"
    for mat in materials:
        response += f"📖 *{mat[0]}*\n"
        response += f"📂 {mat[2]}\n"
        response += f"📝 {mat[1]}\n"
        response += "➖➖➖➖➖➖\n"

    bot.send_message(message.chat.id, response, parse_mode='Markdown')

@bot.message_handler(content_types=['document', 'photo', 'video'], func=lambda message: message.from_user.id == ADMIN_ID)
def handle_material_upload(message):
    subject = message.caption.split('\n')[0] if message.caption else "Общий"
    title = message.caption.split('\n')[1] if message.caption and '\n' in message.caption else "Без названия"
    description = message.caption.split('\n')[2] if message.caption and message.caption.count('\n') >= 2 else ""

    file_id = None
    if message.document:
        file_id = message.document.file_id
    elif message.photo:
        file_id = message.photo[-1].file_id
    elif message.video:
        file_id = message.video.file_id

    if file_id:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO materials (title, description, file_id, subject, added_by)
            VALUES (?, ?, ?, ?, ?)
        ''', (title, description, file_id, subject, ADMIN_ID))
        conn.commit()
        conn.close()

        bot.send_message(message.chat.id, f"✅ Материал '{title}' добавлен!")
    else:
        bot.send_message(message.chat.id, "❌ Не удалось сохранить файл.")

@bot.message_handler(func=lambda message: message.text == "💬 Сообщения от учеников" and message.from_user.id == ADMIN_ID)
def show_student_messages(message):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT m.from_user_id, m.message_text, m.timestamp, u.first_name, u.username
        FROM messages m
        JOIN users u ON m.from_user_id = u.user_id
        WHERE m.to_user_id = ?
        ORDER BY m.timestamp DESC
        LIMIT 10
    ''', (ADMIN_ID,))

    messages = cursor.fetchall()
    conn.close()

    if not messages:
        bot.send_message(message.chat.id, "💬 Нет новых сообщений.")
        return

    for msg in messages:
        student_name = msg[3] or "Неизвестный"
        student_username = f"@{msg[4]}" if msg[4] else ""
        timestamp = msg[2] if msg[2] else ""

        text = (
            f"👤 {student_name} {student_username}\n"
            f"🕐 {timestamp}\n"
            f"💬 {msg[1]}"
        )

        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("✏️ Ответить", callback_data=f"reply_{msg[0]}"))

        bot.send_message(message.chat.id, text, reply_markup=markup)

@bot.message_handler(func=lambda message: message.text == "👥 Мои ученики" and message.from_user.id == ADMIN_ID)
def show_students_list(message):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute('''
        SELECT DISTINCT u.user_id, u.first_name, u.last_name, u.username,
               COUNT(a.id) as total_appointments,
               SUM(CASE WHEN a.status = 'confirmed' THEN 1 ELSE 0 END) as confirmed_appointments,
               SUM(CASE WHEN a.status = 'pending' THEN 1 ELSE 0 END) as pending_appointments
        FROM users u
        LEFT JOIN appointments a ON u.user_id = a.student_id
        WHERE u.user_id != ?
        GROUP BY u.user_id
        ORDER BY total_appointments DESC
    ''', (ADMIN_ID,))

    students = cursor.fetchall()
    conn.close()

    if not students:
        bot.send_message(message.chat.id, "👥 Пока нет учеников.\n\n"
                                         "Ученики появятся здесь после того, как запишутся на занятия через бота.")
        return

    response = "👥 *Мои ученики:*\n\n"
    for student in students:
        student_name = student[1] or "Неизвестный"
        last_name = f" {student[2]}" if student[2] else ""
        username = f" (@{student[3]})" if student[3] else ""

        response += (
            f"👤 *{student_name}{last_name}*{username}\n"
            f"📊 Всего записей: {student[4] or 0}\n"
            f"✅ Подтверждено: {student[5] or 0}\n"
            f"⏳ Ожидает: {student[6] or 0}\n"
            f"➖➖➖➖➖➖➖➖➖➖\n"
        )

    bot.send_message(message.chat.id, response, parse_mode='Markdown')

@bot.message_handler(func=lambda message: message.text == "❓ Помощь")
def show_help(message):
    help_text = (
        "🎓 *Помощь по использованию бота*\n\n"
        "*Запись на занятие:*\n"
        "1. Нажмите '📝 Записаться на занятие'\n"
        "2. Выберите предмет\n"
        "3. Выберите удобную дату и время\n"
        "4. Оставьте примечания\n"
        "5. Ожидайте подтверждения\n\n"
        "*Отмена записи:*\n"
        "Нажмите кнопку 'Отмена' на любом этапе или используйте команду /cancel\n\n"
        "*Связь с репетитором:*\n"
        "Используйте кнопку '💬 Связаться с репетитором'\n\n"
        "*Мои записи:*\n"
        "Просмотр статуса ваших записей\n\n"
        "По вопросам обращайтесь к администратору."
    )

    bot.send_message(message.chat.id, help_text, parse_mode='Markdown')

@bot.message_handler(func=lambda message: message.text == "⚙️ Настройки" and message.from_user.id == ADMIN_ID)
def show_settings(message):
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("📊 Статистика", callback_data="admin_stats"),
        types.InlineKeyboardButton("📝 Добавить время", callback_data="admin_add_time"),
        
    )

    bot.send_message(
        message.chat.id,
        "⚙️ *Настройки администратора*",
        parse_mode='Markdown',
        reply_markup=markup
    )

@bot.callback_query_handler(func=lambda call: call.data == "admin_stats")
def show_admin_stats(call):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM users WHERE role = 'student'")
    total_students = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM appointments WHERE status = 'confirmed'")
    confirmed_appointments = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM appointments WHERE status = 'pending'")
    pending_appointments = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM materials")
    total_materials = cursor.fetchone()[0]

    conn.close()

    stats = (
        "📊 *Статистика:*\n\n"
        f"👥 Учеников: {total_students}\n"
        f"✅ Подтвержденных занятий: {confirmed_appointments}\n"
        f"⏳ Ожидающих заявок: {pending_appointments}\n"
        f"📚 Материалов: {total_materials}"
    )

    bot.send_message(call.message.chat.id, stats, parse_mode='Markdown')
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data == "admin_add_time")
def admin_add_time_callback(call):
    bot.send_message(call.message.chat.id, "Введите новое время для записи в формате ЧЧ:ММ (например, 15:30):")
    user_states[call.from_user.id] = 'adding_time_slot'
    bot.answer_callback_query(call.id)

@bot.message_handler(func=lambda message: message.from_user.id == ADMIN_ID and user_states.get(message.from_user.id) == 'adding_time_slot')
def process_add_time(message):
    time_str = message.text.strip()
    try:
        datetime.strptime(time_str, "%H:%M")
    except ValueError:
        bot.send_message(message.chat.id, "❌ Неверный формат. Используйте ЧЧ:ММ, например 15:30. Попробуйте снова или /cancel для отмены.")
        return

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    try:
        cursor.execute('INSERT INTO time_slots (time) VALUES (?)', (time_str,))
        conn.commit()
        bot.send_message(message.chat.id, f"✅ Время {time_str} успешно добавлено в доступные слоты.")
    except sqlite3.IntegrityError:
        bot.send_message(message.chat.id, f"⚠️ Время {time_str} уже существует.")
    finally:
        conn.close()

    del user_states[message.from_user.id]
    show_admin_menu(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data == "admin_clear_history")
def admin_clear_history(call):
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("✅ Да, очистить", callback_data="confirm_clear_history"),
        types.InlineKeyboardButton("❌ Нет", callback_data="cancel_clear_history")
    )
    bot.send_message(call.message.chat.id, "⚠️ Вы уверены, что хотите очистить всю историю записей и сообщений? Это действие необратимо.", reply_markup=markup)
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data == "confirm_clear_history")
def confirm_clear_history(call):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM appointments")
    cursor.execute("DELETE FROM messages")
    conn.commit()
    conn.close()
    bot.send_message(call.message.chat.id, "✅ История записей и сообщений очищена.")
    bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
    bot.answer_callback_query(call.id)

@bot.callback_query_handler(func=lambda call: call.data == "cancel_clear_history")
def cancel_clear_history(call):
    bot.send_message(call.message.chat.id, "Очистка отменена.")
    bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
    bot.answer_callback_query(call.id)

@bot.message_handler(commands=['debug'])
def debug_database(message):
    if message.from_user.id != ADMIN_ID:
        return

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users")
    users = cursor.fetchall()

    cursor.execute("SELECT * FROM appointments")
    appointments = cursor.fetchall()

    conn.close()

    debug_text = "📊 *Отладка базы данных:*\n\n"

    debug_text += "*Пользователи:*\n"
    for user in users:
        debug_text += f"ID: {user[0]}, Имя: {user[2]}, Роль: {user[4]}\n"

    debug_text += "\n*Записи:*\n"
    for app in appointments:
        debug_text += f"ID: {app[0]}, Студент: {app[1]}, Дата: {app[2]}, Статус: {app[6]}\n"

    bot.send_message(message.chat.id, debug_text, parse_mode='Markdown')

def run_scheduler():
    while True:
        schedule.run_pending()
        time.sleep(60)

def send_reminders():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")

    cursor.execute('''
        SELECT student_id, time, subject
        FROM appointments
        WHERE date = ? AND status = 'confirmed'
    ''', (tomorrow,))

    appointments = cursor.fetchall()
    conn.close()

    for app in appointments:
        try:
            bot.send_message(
                app[0],
                f"🔔 *Напоминание*\n\n"
                f"Завтра у вас занятие по {app[2]} в {app[1]}\n"
                f"Не забудьте подготовиться!",
                parse_mode='Markdown'
            )
        except:
            pass

schedule.every().day.at("18:00").do(send_reminders)

@bot.message_handler(func=lambda message: message.text == "❌ Отмена" and
                                          message.from_user.id in user_states)
def handle_cancel_any_stage(message):
    cancel_booking(message)

@bot.message_handler(func=lambda message: True)
def handle_unknown(message):
    if message.from_user.id in user_states:
        current_state = user_states[message.from_user.id]
        if current_state.startswith('booking'):
            bot.send_message(
                message.chat.id,
                "Пожалуйста, следуйте инструкциям по записи или нажмите '❌ Отмена' для выхода."
            )
            return

    if message.from_user.id == ADMIN_ID:
        show_admin_menu(message.chat.id)
    else:
        show_student_menu(message.chat.id)

if __name__ == '__main__':
    init_db()
    scheduler_thread = threading.Thread(target=run_scheduler, daemon=True)
    scheduler_thread.start()

    print("Бот запущен и готов к работе!")
    bot.polling(none_stop=True)