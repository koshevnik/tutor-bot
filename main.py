import telebot, sqlite3
from telebot import types

TOKEN = '8677327099:AAGULqK7FVBnyvm-SBbos0wxsTgXS8Dx10Y'
bot = telebot.TeleBot(TOKEN)
URL = "https://koshevnik.github.io/tutor-app/"

def db_query(sql, params=()):
    with sqlite3.connect('tutor_system.db') as conn:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        conn.commit() # Критически важно для сохранения на диске
        return cursor.fetchall()

@bot.message_handler(commands=['start'])
def start(message):
    m = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
    m.add("Я Репетитор", "Я Студент")
    bot.send_message(message.chat.id, "Выберите роль:", reply_markup=m)

@bot.message_handler(func=lambda m: m.text in ["Я Репетитор", "Я Студент"])
def handle_role(message):
    user_id = message.from_user.id
    name = message.from_user.first_name
    role = 'tutor' if "репетитор" in message.text.lower() else 'student'
    
    db_query('REPLACE INTO users VALUES (?,?,?)', (user_id, role, name))
    
    if role == 'tutor':
        # Получаем список уже отмеченных рабочих часов
        res = db_query('SELECT hour FROM schedule WHERE tutor_id=?', (user_id,))
        busy = ",".join([str(r[0]) for r in res])
        
        link = f"{URL}?role=tutor&busy={busy}"
        btn = types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("Настроить график", web_app=types.WebAppInfo(link)))
        bot.send_message(message.chat.id, "Отметьте часы, в которые вы НЕ работаете (они станут серыми):", reply_markup=btn)
    else:
        tutors = db_query('SELECT user_id, username FROM users WHERE role="tutor"')
        if not tutors: return bot.send_message(message.chat.id, "Репетиторов пока нет.")
        
        markup = types.InlineKeyboardMarkup()
        for t_id, t_name in tutors:
            res = db_query('SELECT hour FROM schedule WHERE tutor_id=?', (t_id,))
            busy = ",".join([str(r[0]) for r in res])
            # Студент получает ссылку с графиком конкретного репетитора
            markup.add(types.InlineKeyboardButton(f"👨‍🏫 {t_name}", web_app=types.WebAppInfo(f"{URL}?role=student&busy={busy}")))
        bot.send_message(message.chat.id, "Выберите репетитора:", reply_markup=markup)

@bot.message_handler(content_types=['web_app_data'])
def handle_data(message):
    # Принимаем данные: час и статус (busy/free)
    _, hr, stat = message.web_app_data.data.split(':')
    if stat == 'busy':
        db_query('INSERT OR IGNORE INTO schedule VALUES (?,?)', (message.from_user.id, hr))
    else:
        db_query('DELETE FROM schedule WHERE tutor_id=? AND hour=?', (message.from_user.id, hr))
    bot.send_message(message.chat.id, "✅ Изменения сохранены! Чтобы увидеть их, переоткройте календарь.")

# Инициализация БД
db_query('CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, role TEXT, username TEXT)')
db_query('CREATE TABLE IF NOT EXISTS schedule (tutor_id INTEGER, hour INTEGER, UNIQUE(tutor_id, hour))')

bot.polling(none_stop=True)