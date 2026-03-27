#!/usr/bin/env python3

import os
import sqlite3
import json
import time
import random
import requests
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters

TOKEN = "8230846422:AAGsQ7XuIhHxfWBgRGKJWt6AdSdvESYJFcg"
CRYPTO_BOT_TOKEN = "557740:AAgfnpkZTLPszaKe9qbvkEsO8mO5l8jpHoB"
SUPPORT_LINK = "https://t.me/yswkm"
PHYSICAL_SELLER = "@yswkm"
ADMIN_ID = 5437842780

class EShopBot:
    
    def __init__(self):
        self._init_db()
        self.pending_payments = {}
        
    def _init_db(self):
        conn = sqlite3.connect("eshop.db")
        c = conn.cursor()
        
        c.execute('''CREATE TABLE IF NOT EXISTS users
                     (user_id INTEGER PRIMARY KEY,
                      username TEXT,
                      joined_date TEXT,
                      total_purchases INTEGER DEFAULT 0,
                      balance INTEGER DEFAULT 0)''')
        
        c.execute('''CREATE TABLE IF NOT EXISTS purchases
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      user_id INTEGER,
                      phone_type TEXT,
                      country_code TEXT,
                      price INTEGER,
                      status TEXT,
                      purchase_date TEXT)''')
        
        c.execute('''CREATE TABLE IF NOT EXISTS deposits
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      user_id INTEGER,
                      amount INTEGER,
                      invoice_id TEXT,
                      status TEXT,
                      deposit_date TEXT)''')
        
        c.execute('''CREATE TABLE IF NOT EXISTS admins
                     (user_id INTEGER PRIMARY KEY)''')
        
        conn.commit()
        
        c.execute("SELECT * FROM admins WHERE user_id = ?", (ADMIN_ID,))
        if not c.fetchone():
            c.execute("INSERT INTO admins (user_id) VALUES (?)", (ADMIN_ID,))
            conn.commit()
        
        conn.close()
    
    def add_user(self, user_id, username):
        conn = sqlite3.connect("eshop.db")
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        if not c.fetchone():
            c.execute("INSERT INTO users (user_id, username, joined_date, balance) VALUES (?, ?, ?, ?)",
                     (user_id, username, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), 0))
            conn.commit()
        conn.close()
    
    def add_purchase(self, user_id, phone_type, country_code, price):
        conn = sqlite3.connect("eshop.db")
        c = conn.cursor()
        c.execute("UPDATE users SET total_purchases = total_purchases + 1, balance = balance - ? WHERE user_id = ?", 
                  (price, user_id))
        c.execute("""INSERT INTO purchases 
                     (user_id, phone_type, country_code, price, status, purchase_date) 
                     VALUES (?, ?, ?, ?, ?, ?)""",
                 (user_id, phone_type, country_code, price, "completed", 
                  datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()
        conn.close()
    
    def add_deposit(self, user_id, amount, invoice_id):
        conn = sqlite3.connect("eshop.db")
        c = conn.cursor()
        c.execute("""INSERT INTO deposits 
                     (user_id, amount, invoice_id, status, deposit_date) 
                     VALUES (?, ?, ?, ?, ?)""",
                 (user_id, amount, invoice_id, "waiting", 
                  datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()
        conn.close()
    
    def confirm_deposit(self, invoice_id):
        conn = sqlite3.connect("eshop.db")
        c = conn.cursor()
        c.execute("SELECT user_id, amount FROM deposits WHERE invoice_id = ? AND status = 'waiting'", (invoice_id,))
        result = c.fetchone()
        if result:
            user_id, amount = result
            c.execute("UPDATE deposits SET status = 'completed' WHERE invoice_id = ?", (invoice_id,))
            c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
            conn.commit()
            conn.close()
            return user_id, amount
        conn.close()
        return None, None
    
    def get_user_balance(self, user_id):
        conn = sqlite3.connect("eshop.db")
        c = conn.cursor()
        c.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
        result = c.fetchone()
        conn.close()
        return result[0] if result else 0
    
    def get_user_stats(self, user_id):
        conn = sqlite3.connect("eshop.db")
        c = conn.cursor()
        c.execute("SELECT total_purchases, joined_date, balance FROM users WHERE user_id = ?", (user_id,))
        result = c.fetchone()
        conn.close()
        return result if result else (0, "Неизвестно", 0)
    
    def update_balance(self, user_id, amount):
        conn = sqlite3.connect("eshop.db")
        c = conn.cursor()
        c.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
        conn.commit()
        conn.close()
    
    def get_all_users(self):
        conn = sqlite3.connect("eshop.db")
        c = conn.cursor()
        c.execute("SELECT user_id, username, total_purchases, balance FROM users ORDER BY total_purchases DESC")
        result = c.fetchall()
        conn.close()
        return result
    
    def is_admin(self, user_id):
        conn = sqlite3.connect("eshop.db")
        c = conn.cursor()
        c.execute("SELECT * FROM admins WHERE user_id = ?", (user_id,))
        result = c.fetchone()
        conn.close()
        return result is not None
    
    def create_invoice(self, amount, description):
        url = "https://pay.crypt.bot/api/createInvoice"
        headers = {"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN}
        data = {
            "amount": str(amount),
            "currency_type": "fiat",
            "fiat": "RUB",
            "description": description,
            "expires_in": 3600
        }
        try:
            response = requests.post(url, headers=headers, json=data, timeout=30)
            result = response.json()
            if result.get("ok"):
                return result["result"]["invoice_id"], result["result"]["pay_url"]
            else:
                return None, None
        except:
            return None, None
    
    def check_invoice(self, invoice_id):
        url = "https://pay.crypt.bot/api/getInvoices"
        headers = {"Crypto-Pay-API-Token": CRYPTO_BOT_TOKEN}
        data = {"invoice_ids": invoice_id}
        try:
            response = requests.post(url, headers=headers, json=data, timeout=30)
            result = response.json()
            if result.get("ok") and result["result"]["items"]:
                invoice = result["result"]["items"][0]
                if invoice.get("status") == "paid":
                    return True
            return False
        except:
            return False
    
    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        username = update.effective_user.username or update.effective_user.first_name
        self.add_user(user_id, username)
        
        keyboard = [
            [InlineKeyboardButton("💰 Пополнить Баланс", callback_data="deposit")],
            [InlineKeyboardButton("📱 Купить Номер", callback_data="buy")],
            [InlineKeyboardButton("🆘 Поддержка", callback_data="support")],
            [InlineKeyboardButton("👤 Профиль", callback_data="profile")]
        ]
        
        if self.is_admin(user_id):
            keyboard.append([InlineKeyboardButton("⚙️ Админ Панель", callback_data="admin")])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if os.path.exists("eshop.jpg"):
            await update.message.reply_photo(
                photo=open("eshop.jpg", "rb"),
                caption="Добро Пожаловать В E Shop\n\n💰 Сначала Пополните Баланс\n📱 Затем Покупайте Номера",
                reply_markup=reply_markup
            )
        else:
            await update.message.reply_text(
                "Добро Пожаловать В E Shop\n\n💰 Сначала Пополните Баланс\n📱 Затем Покупайте Номера",
                reply_markup=reply_markup
            )
    
    async def button_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()
        user_id = update.effective_user.id
        
        if query.data == "admin":
            if not self.is_admin(user_id):
                await query.edit_message_caption("❌ Нет Доступа")
                return
            
            keyboard = [
                [InlineKeyboardButton("📊 Статистика", callback_data="admin_stats")],
                [InlineKeyboardButton("💰 Выдать Баланс", callback_data="admin_add_balance")],
                [InlineKeyboardButton("👥 Список Пользователей", callback_data="admin_users")],
                [InlineKeyboardButton("📝 История Покупок", callback_data="admin_history")],
                [InlineKeyboardButton("💸 История Пополнений", callback_data="admin_deposits")],
                [InlineKeyboardButton("🔙 Назад", callback_data="back")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_caption(
                caption="⚙️ Админ Панель\n\nВыберите Действие:",
                reply_markup=reply_markup
            )
            
        elif query.data == "admin_stats":
            if not self.is_admin(user_id):
                return
            
            users = self.get_all_users()
            total_users = len(users)
            total_purchases = sum(u[2] for u in users)
            
            conn = sqlite3.connect("eshop.db")
            c = conn.cursor()
            c.execute("SELECT SUM(price) FROM purchases WHERE status = 'completed'")
            row = c.fetchone()
            total_revenue = row[0] if row[0] else 0
            c.execute("SELECT SUM(amount) FROM deposits WHERE status = 'completed'")
            row2 = c.fetchone()
            total_deposits = row2[0] if row2[0] else 0
            conn.close()
            
            keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data="admin")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_caption(
                caption=f"📊 Статистика\n\n"
                       f"👥 Всего Пользователей: {total_users}\n"
                       f"🛒 Всего Покупок: {total_purchases}\n"
                       f"💰 Общая Выручка: {total_revenue}₽\n"
                       f"💸 Всего Пополнений: {total_deposits}₽",
                reply_markup=reply_markup
            )
            
        elif query.data == "admin_users":
            if not self.is_admin(user_id):
                return
            
            users = self.get_all_users()[:10]
            text = "👥 Последние Пользователи:\n\n"
            for u in users:
                text += f"🆔 {u[0]} | {u[1]} | Покупок: {u[2]} | Баланс: {u[3]}₽\n"
            
            keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data="admin")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_caption(
                caption=text,
                reply_markup=reply_markup
            )
            
        elif query.data == "admin_add_balance":
            if not self.is_admin(user_id):
                return
            
            context.user_data["admin_action"] = "add_balance"
            keyboard = [[InlineKeyboardButton("🔙 Отмена", callback_data="admin")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_caption(
                caption="💰 Введите Айди Пользователя И Сумму\n\nФормат: `123456789 100`",
                reply_markup=reply_markup,
                parse_mode="Markdown"
            )
            
        elif query.data == "admin_history":
            if not self.is_admin(user_id):
                return
            
            conn = sqlite3.connect("eshop.db")
            c = conn.cursor()
            c.execute("SELECT user_id, phone_type, price, status, purchase_date FROM purchases ORDER BY id DESC LIMIT 20")
            purchases = c.fetchall()
            conn.close()
            
            text = "📝 Последние Покупки:\n\n"
            for p in purchases:
                text += f"👤 {p[0]} | {p[1]} | {p[2]}₽ | {p[3]} | {p[4][:16]}\n"
            
            keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data="admin")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_caption(
                caption=text[:1000],
                reply_markup=reply_markup
            )
            
        elif query.data == "admin_deposits":
            if not self.is_admin(user_id):
                return
            
            conn = sqlite3.connect("eshop.db")
            c = conn.cursor()
            c.execute("SELECT user_id, amount, status, deposit_date FROM deposits ORDER BY id DESC LIMIT 20")
            deposits = c.fetchall()
            conn.close()
            
            text = "💸 Последние Пополнения:\n\n"
            for d in deposits:
                text += f"👤 {d[0]} | {d[1]}₽ | {d[2]} | {d[3][:16]}\n"
            
            keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data="admin")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_caption(
                caption=text[:1000],
                reply_markup=reply_markup
            )
            
        elif query.data == "deposit":
            keyboard = [
                [InlineKeyboardButton("100₽", callback_data="deposit_100"),
                 InlineKeyboardButton("200₽", callback_data="deposit_200"),
                 InlineKeyboardButton("500₽", callback_data="deposit_500")],
                [InlineKeyboardButton("1000₽", callback_data="deposit_1000"),
                 InlineKeyboardButton("2000₽", callback_data="deposit_2000"),
                 InlineKeyboardButton("5000₽", callback_data="deposit_5000")],
                [InlineKeyboardButton("🔙 Назад", callback_data="back")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_caption(
                caption="💰 Выберите Сумму Пополнения:",
                reply_markup=reply_markup
            )
            
        elif query.data.startswith("deposit_"):
            amount = int(query.data.replace("deposit_", ""))
            
            invoice_id, pay_url = self.create_invoice(amount, f"Пополнение баланса на {amount}₽")
            
            if invoice_id and pay_url:
                self.add_deposit(user_id, amount, invoice_id)
                self.pending_payments[invoice_id] = {
                    "user_id": user_id,
                    "amount": amount,
                    "type": "deposit"
                }
                
                keyboard = [
                    [InlineKeyboardButton("💳 Перейти К Оплате", url=pay_url)],
                    [InlineKeyboardButton("✅ Проверить Оплату", callback_data=f"check_deposit_{invoice_id}")],
                    [InlineKeyboardButton("🔙 Назад", callback_data="deposit")]
                ]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                await query.edit_message_caption(
                    caption=f"💰 Пополнение Баланса\n\n"
                           f"Сумма: {amount}₽\n\n"
                           f"⚠️ После Оплаты Нажмите «Проверить Оплату»\n\n"
                           f"🆔 Номер Операции: `{invoice_id}`",
                    reply_markup=reply_markup,
                    parse_mode="Markdown"
                )
            else:
                keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data="deposit")]]
                reply_markup = InlineKeyboardMarkup(keyboard)
                await query.edit_message_caption(
                    caption="❌ Ошибка Создания Счета\nПопробуйте Позже",
                    reply_markup=reply_markup
                )
            
        elif query.data.startswith("check_deposit_"):
            invoice_id = query.data.replace("check_deposit_", "")
            
            await query.edit_message_caption(
                caption="⏳ Проверка Оплаты...",
                reply_markup=None
            )
            
            is_paid = self.check_invoice(invoice_id)
            
            if is_paid:
                user_id_deposit, amount = self.confirm_deposit(invoice_id)
                
                keyboard = [[InlineKeyboardButton("🏠 Главное Меню", callback_data="back")]]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                await query.edit_message_caption(
                    caption=f"✅ Оплата Подтверждена!\n\n"
                           f"💰 Баланс Пополнен На {amount}₽\n\n"
                           f"Теперь Вы Можете Купить Номер",
                    reply_markup=reply_markup
                )
            else:
                keyboard = [[InlineKeyboardButton("🔄 Проверить Снова", callback_data=f"check_deposit_{invoice_id}")]]
                reply_markup = InlineKeyboardMarkup(keyboard)
                await query.edit_message_caption(
                    caption="❌ Оплата Не Найдена\n\n"
                           "Оплатите Счет И Нажмите Проверить Снова",
                    reply_markup=reply_markup
                )
            
        elif query.data == "buy":
            balance = self.get_user_balance(user_id)
            
            if balance < 90:
                keyboard = [
                    [InlineKeyboardButton("💰 Пополнить Баланс", callback_data="deposit")],
                    [InlineKeyboardButton("🔙 Назад", callback_data="back")]
                ]
                reply_markup = InlineKeyboardMarkup(keyboard)
                await query.edit_message_caption(
                    caption=f"❌ Недостаточно Средств\n\n"
                           f"💰 Ваш Баланс: {balance}₽\n"
                           f"💰 Минимальная Сумма: 90₽\n\n"
                           f"Пополните Баланс Для Покупки",
                    reply_markup=reply_markup
                )
                return
            
            keyboard = [
                [InlineKeyboardButton("🇮🇳 Индия - 130₽", callback_data="buy_india")],
                [InlineKeyboardButton("🇺🇸 Сша - 150₽", callback_data="buy_usa")],
                [InlineKeyboardButton("🇵🇰 Пакистан - 120₽", callback_data="buy_pakistan")],
                [InlineKeyboardButton("🇵🇸 Палестина - 110₽", callback_data="buy_palestine")],
                [InlineKeyboardButton("🇧🇩 Бангладеш - 100₽", callback_data="buy_bangladesh")],
                [InlineKeyboardButton("🇰🇬 Киргизия - 90₽", callback_data="buy_kyrgyzstan")],
                [InlineKeyboardButton("🇰🇿 Казахстан - 100₽", callback_data="buy_kazakhstan")],
                [InlineKeyboardButton("🇺🇿 Узбекистан - 90₽", callback_data="buy_uzbekistan")],
                [InlineKeyboardButton("🇪🇬 Египет - 120₽", callback_data="buy_egypt")],
                [InlineKeyboardButton("🇮🇷 Иран - 140₽", callback_data="buy_iran")],
                [InlineKeyboardButton("🔙 Назад", callback_data="back")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_caption(
                caption=f"💰 Ваш Баланс: {balance}₽\n\nВыберите Страну:",
                reply_markup=reply_markup
            )
            
        elif query.data == "support":
            keyboard = [[InlineKeyboardButton("📞 Написать Поддержку", url=SUPPORT_LINK)]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_caption(
                caption=f"По Любым Вопросам Пишите:\n{SUPPORT_LINK}",
                reply_markup=reply_markup
            )
            
        elif query.data == "profile":
            total, joined, balance = self.get_user_stats(user_id)
            keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data="back")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_caption(
                caption=f"👤 Профиль\n\n"
                       f"📅 Дата Регистрации: {joined}\n"
                       f"🛒 Куплено Номеров: {total}\n"
                       f"💰 Баланс: {balance}₽",
                reply_markup=reply_markup
            )
            
        elif query.data == "back":
            keyboard = [
                [InlineKeyboardButton("💰 Пополнить Баланс", callback_data="deposit")],
                [InlineKeyboardButton("📱 Купить Номер", callback_data="buy")],
                [InlineKeyboardButton("🆘 Поддержка", callback_data="support")],
                [InlineKeyboardButton("👤 Профиль", callback_data="profile")]
            ]
            if self.is_admin(user_id):
                keyboard.append([InlineKeyboardButton("⚙️ Админ Панель", callback_data="admin")])
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_caption(
                caption="Добро Пожаловать В E Shop\n\n💰 Сначала Пополните Баланс\n📱 Затем Покупайте Номера",
                reply_markup=reply_markup
            )
            
        elif query.data.startswith("buy_"):
            country = query.data.replace("buy_", "")
            
            prices = {
                "india": 130, "usa": 150, "pakistan": 120, "palestine": 110,
                "bangladesh": 100, "kyrgyzstan": 90, "kazakhstan": 100,
                "uzbekistan": 90, "egypt": 120, "iran": 140
            }
            names = {
                "india": "Индия", "usa": "Сша", "pakistan": "Пакистан",
                "palestine": "Палестина", "bangladesh": "Бангладеш",
                "kyrgyzstan": "Киргизия", "kazakhstan": "Казахстан",
                "uzbekistan": "Узбекистан", "egypt": "Египет", "iran": "Иран"
            }
            country_codes = {
                "india": "+91", "usa": "+1", "pakistan": "+92", "palestine": "+970",
                "bangladesh": "+880", "kyrgyzstan": "+996", "kazakhstan": "+7",
                "uzbekistan": "+998", "egypt": "+20", "iran": "+98"
            }
            
            price = prices.get(country, 100)
            name = names.get(country, country)
            country_code = country_codes.get(country, "+1")
            balance = self.get_user_balance(user_id)
            
            if balance < price:
                keyboard = [[InlineKeyboardButton("💰 Пополнить Баланс", callback_data="deposit")]]
                reply_markup = InlineKeyboardMarkup(keyboard)
                await query.edit_message_caption(
                    caption=f"❌ Недостаточно Средств\n\n"
                           f"💰 Ваш Баланс: {balance}₽\n"
                           f"💰 Нужно: {price}₽\n\n"
                           f"Пополните Баланс Для Покупки",
                    reply_markup=reply_markup
                )
                return
            
            self.add_purchase(user_id, name, country_code, price)
            
            keyboard = [[InlineKeyboardButton("📞 Получить Номер", callback_data=f"get_{country}_{country_code}")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_caption(
                caption=f"✅ Покупка Подтверждена!\n\n"
                       f"📱 Страна: {name}\n"
                       f"🇮🇳 Код: {country_code}\n"
                       f"💰 Сумма: {price}₽\n"
                       f"💳 Списано С Баланса\n\n"
                       f"📞 Для Получения Физического Номера Обратитесь:\n"
                       f"{PHYSICAL_SELLER}\n\n"
                       f"✏️ При Обращении Укажите:\n"
                       f"🌍 Страна: {name}",
                reply_markup=reply_markup
            )
            
        elif query.data.startswith("get_"):
            parts = query.data.replace("get_", "").split("_")
            country = parts[0]
            country_code = parts[1] if len(parts) > 1 else "+?"
            
            keyboard = [[InlineKeyboardButton("📞 Связаться С Продавцом", url=SUPPORT_LINK)]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_caption(
                caption=f"✅ Для Получения Номера:\n\n"
                       f"📞 Напишите {PHYSICAL_SELLER}\n"
                       f"🌍 Укажите Страну: {country}\n"
                       f"🇮🇳 Код: {country_code}\n\n"
                       f"После Обращения Вам Выдадут Номер",
                reply_markup=reply_markup
            )
    
    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        
        if not self.is_admin(user_id):
            return
        
        if context.user_data.get("admin_action") == "add_balance":
            text = update.message.text.strip()
            parts = text.split()
            
            if len(parts) == 2:
                try:
                    target_id = int(parts[0])
                    amount = int(parts[1])
                    self.update_balance(target_id, amount)
                    await update.message.reply_text(f"✅ Выдано {amount}₽ Пользователю {target_id}")
                except:
                    await update.message.reply_text("❌ Неверный Формат\n\nФормат: 123456789 100")
            else:
                await update.message.reply_text("❌ Неверный Формат\n\nФормат: 123456789 100")
            
            context.user_data["admin_action"] = None
    
    def run(self):
        print("🤖 Бот Запущен")
        
        try:
            application = Application.builder().token(TOKEN).build()
            
            application.add_handler(CommandHandler("start", self.start))
            application.add_handler(CallbackQueryHandler(self.button_handler))
            application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))
            
            application.run_polling()
        except Exception as e:
            print(f"Ошибка: {e}")

if __name__ == "__main__":
    bot = EShopBot()
    bot.run()