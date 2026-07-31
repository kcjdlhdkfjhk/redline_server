import sqlite3
import json
from datetime import datetime

class Database:
    def __init__(self, db_path='redline.db'):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.cursor = self.conn.cursor()
        self.init_tables()
    
    def init_tables(self):
        # Пользователи
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE,
                password_hash TEXT,
                salt TEXT,
                display_name TEXT,
                avatar TEXT,
                status TEXT DEFAULT 'online',
                public_key TEXT,
                created_at TEXT,
                last_seen TEXT,
                is_active INTEGER DEFAULT 1
            )
        ''')
        
        # Чаты
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS chats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT DEFAULT 'private',  -- private, group, channel
                title TEXT,
                avatar TEXT,
                created_at TEXT,
                created_by INTEGER
            )
        ''')
        
        # Участники чатов
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS chat_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER,
                user_id INTEGER,
                role TEXT DEFAULT 'member',  -- owner, admin, member
                joined_at TEXT,
                UNIQUE(chat_id, user_id)
            )
        ''')
        
        # Сообщения
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER,
                sender_id INTEGER,
                message TEXT,
                encrypted INTEGER DEFAULT 1,
                timestamp TEXT,
                edited_at TEXT,
                reply_to INTEGER,
                is_deleted INTEGER DEFAULT 0
            )
        ''')
        
        # Сессии
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                token TEXT UNIQUE,
                device_name TEXT,
                ip TEXT,
                created_at TEXT,
                expires_at TEXT,
                is_active INTEGER DEFAULT 1
            )
        ''')
        
        self.conn.commit()
    
    # ==================== ПОЛЬЗОВАТЕЛИ ====================
    
    def create_user(self, username, password_hash, salt, display_name, public_key):
        self.cursor.execute('''
            INSERT INTO users (username, password_hash, salt, display_name, public_key, created_at, last_seen)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (username, password_hash, salt, display_name, public_key, datetime.now().isoformat(), datetime.now().isoformat()))
        self.conn.commit()
        return self.cursor.lastrowid
    
    def get_user(self, username):
        self.cursor.execute('SELECT * FROM users WHERE username = ? AND is_active = 1', (username,))
        return self.cursor.fetchone()
    
    def get_user_by_id(self, user_id):
        self.cursor.execute('SELECT * FROM users WHERE id = ? AND is_active = 1', (user_id,))
        return self.cursor.fetchone()
    
    def update_user_status(self, user_id, status):
        self.cursor.execute('UPDATE users SET status = ?, last_seen = ? WHERE id = ?', 
                           (status, datetime.now().isoformat(), user_id))
        self.conn.commit()
    
    def get_contacts(self, user_id):
        # Получаем контакты из чатов
        self.cursor.execute('''
            SELECT DISTINCT u.id, u.username, u.display_name, u.status
            FROM users u
            JOIN chat_members cm ON cm.user_id = u.id
            JOIN chat_members cm2 ON cm2.chat_id = cm.chat_id
            WHERE cm2.user_id = ? AND u.id != ?
        ''', (user_id, user_id))
        return self.cursor.fetchall()
    
    # ==================== ЧАТЫ ====================
    
    def create_chat(self, chat_type, title, created_by):
        self.cursor.execute('''
            INSERT INTO chats (type, title, created_at, created_by)
            VALUES (?, ?, ?, ?)
        ''', (chat_type, title, datetime.now().isoformat(), created_by))
        chat_id = self.cursor.lastrowid
        self.conn.commit()
        
        # Добавляем создателя как владельца
        self.add_member(chat_id, created_by, 'owner')
        return chat_id
    
    def add_member(self, chat_id, user_id, role='member'):
        self.cursor.execute('''
            INSERT OR IGNORE INTO chat_members (chat_id, user_id, role, joined_at)
            VALUES (?, ?, ?, ?)
        ''', (chat_id, user_id, role, datetime.now().isoformat()))
        self.conn.commit()
    
    def get_user_chats(self, user_id):
        self.cursor.execute('''
            SELECT c.id, c.type, c.title, cm.role
            FROM chats c
            JOIN chat_members cm ON cm.chat_id = c.id
            WHERE cm.user_id = ?
        ''', (user_id,))
        return self.cursor.fetchall()
    
    def get_chat_members(self, chat_id):
        self.cursor.execute('''
            SELECT u.id, u.username, u.display_name, u.status, cm.role
            FROM users u
            JOIN chat_members cm ON cm.user_id = u.id
            WHERE cm.chat_id = ?
        ''', (chat_id,))
        return self.cursor.fetchall()
    
    # ==================== СООБЩЕНИЯ ====================
    
    def save_message(self, chat_id, sender_id, message, encrypted=1, reply_to=None):
        self.cursor.execute('''
            INSERT INTO messages (chat_id, sender_id, message, encrypted, timestamp, reply_to)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (chat_id, sender_id, message, encrypted, datetime.now().isoformat(), reply_to))
        self.conn.commit()
        return self.cursor.lastrowid
    
    def get_chat_messages(self, chat_id, limit=50, offset=0):
        self.cursor.execute('''
            SELECT m.id, m.sender_id, u.username, u.display_name, m.message, m.timestamp, m.reply_to
            FROM messages m
            JOIN users u ON u.id = m.sender_id
            WHERE m.chat_id = ? AND m.is_deleted = 0
            ORDER BY m.id DESC LIMIT ? OFFSET ?
        ''', (chat_id, limit, offset))
        return self.cursor.fetchall()
    
    def delete_message(self, message_id, user_id):
        self.cursor.execute('''
            UPDATE messages SET is_deleted = 1
            WHERE id = ? AND sender_id = ?
        ''', (message_id, user_id))
        self.conn.commit()
    
    # ==================== СЕССИИ ====================
    
    def create_session(self, user_id, token, device_name, ip):
        self.cursor.execute('''
            INSERT INTO sessions (user_id, token, device_name, ip, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (user_id, token, device_name, ip, datetime.now().isoformat(), 
              datetime.now().timestamp() + 86400 * 7))  # 7 дней
        self.conn.commit()
    
    def get_session(self, token):
        self.cursor.execute('SELECT * FROM sessions WHERE token = ? AND is_active = 1', (token,))
        return self.cursor.fetchone()
    
    def close(self):
        self.conn.close()
