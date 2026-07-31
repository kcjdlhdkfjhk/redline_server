import os
import sys
import json
import hashlib
import secrets
from datetime import datetime
from flask import Flask, request, jsonify, session
from flask_socketio import SocketIO, emit, join_room, leave_room
from flask_cors import CORS
from database import Database
from crypto import RedLineCrypto
from config import Config

app = Flask(__name__)
app.config['SECRET_KEY'] = Config.SECRET_KEY
CORS(app)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='eventlet')

db = Database(Config.DATABASE)

# ==================== REST API ====================

@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    username = data.get('username', '').strip()
    password = data.get('password', '').strip()
    display_name = data.get('display_name', '').strip()
    public_key = data.get('public_key', '')
    
    if not username or not password:
        return jsonify({'error': 'Логин и пароль обязательны'}), 400
    
    if len(password) < 8:
        return jsonify({'error': 'Пароль минимум 8 символов'}), 400
    
    # Проверка существования
    if db.get_user(username):
        return jsonify({'error': 'Пользователь уже существует'}), 400
    
    # Хеширование
    password_hash, salt = RedLineCrypto.hash_password(password)
    user_id = db.create_user(username, password_hash, salt, display_name or username, public_key)
    
    # Создаём личный чат "Saved Messages"
    chat_id = db.create_chat('private', 'Сохранённые', user_id)
    db.add_member(chat_id, user_id, 'owner')
    
    return jsonify({
        'status': 'ok',
        'user_id': user_id,
        'username': username
    }), 201

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    username = data.get('username', '').strip()
    password = data.get('password', '').strip()
    device_name = data.get('device', 'Unknown')
    ip = request.remote_addr
    
    if not username or not password:
        return jsonify({'error': 'Логин и пароль обязательны'}), 400
    
    user = db.get_user(username)
    if not user:
        return jsonify({'error': 'Пользователь не найден'}), 404
    
    # Проверка пароля
    if not RedLineCrypto.verify_password(password, user[2], user[3]):
        return jsonify({'error': 'Неверный пароль'}), 401
    
    # Генерация токена
    token = secrets.token_hex(32)
    db.create_session(user[0], token, device_name, ip)
    
    # Обновляем статус
    db.update_user_status(user[0], 'online')
    
    return jsonify({
        'status': 'ok',
        'token': token,
        'user': {
            'id': user[0],
            'username': user[1],
            'display_name': user[4],
            'status': user[6],
            'public_key': user[7]
        }
    }), 200

@app.route('/api/chats', methods=['GET'])
def get_chats():
    token = request.headers.get('Authorization', '').replace('Bearer ', '')
    session_data = db.get_session(token)
    if not session_data:
        return jsonify({'error': 'Не авторизован'}), 401
    
    user_id = session_data[1]
    chats = db.get_user_chats(user_id)
    
    result = []
    for chat in chats:
        chat_id = chat[0]
        members = db.get_chat_members(chat_id)
        result.append({
            'id': chat_id,
            'type': chat[1],
            'title': chat[2] or self.get_chat_title(chat_id, members),
            'members': [{'id': m[0], 'name': m[2], 'status': m[3]} for m in members],
            'unread': 0  # TODO: реализовать непрочитанные
        })
    
    return jsonify(result), 200

@app.route('/api/messages/<int:chat_id>', methods=['GET'])
def get_messages(chat_id):
    token = request.headers.get('Authorization', '').replace('Bearer ', '')
    session_data = db.get_session(token)
    if not session_data:
        return jsonify({'error': 'Не авторизован'}), 401
    
    limit = int(request.args.get('limit', 50))
    offset = int(request.args.get('offset', 0))
    
    messages = db.get_chat_messages(chat_id, limit, offset)
    
    result = []
    for msg in messages:
        result.append({
            'id': msg[0],
            'sender_id': msg[1],
            'username': msg[2],
            'display_name': msg[3],
            'message': msg[4],
            'timestamp': msg[5],
            'reply_to': msg[6]
        })
    
    return jsonify(result), 200

@app.route('/api/send', methods=['POST'])
def send_message():
    token = request.headers.get('Authorization', '').replace('Bearer ', '')
    session_data = db.get_session(token)
    if not session_data:
        return jsonify({'error': 'Не авторизован'}), 401
    
    data = request.json
    chat_id = data.get('chat_id')
    message = data.get('message')
    reply_to = data.get('reply_to')
    
    user_id = session_data[1]
    
    msg_id = db.save_message(chat_id, user_id, message, 1, reply_to)
    
    # Отправляем через Socket.IO
    socketio.emit('new_message', {
        'id': msg_id,
        'chat_id': chat_id,
        'sender_id': user_id,
        'message': message,
        'timestamp': datetime.now().isoformat()
    }, room=f'chat_{chat_id}')
    
    return jsonify({'status': 'ok', 'message_id': msg_id}), 200

# ==================== SOCKET.IO ====================

@socketio.on('connect')
def handle_connect():
    print(f'🔌 Клиент подключён: {request.sid}')

@socketio.on('disconnect')
def handle_disconnect():
    print(f'⛔ Клиент отключён: {request.sid}')

@socketio.on('join_chat')
def handle_join_chat(data):
    chat_id = data.get('chat_id')
    token = data.get('token')
    
    session_data = db.get_session(token)
    if not session_data:
        return
    
    user_id = session_data[1]
    user = db.get_user_by_id(user_id)
    
    room = f'chat_{chat_id}'
    join_room(room)
    
    # Уведомляем других
    emit('user_joined', {
        'user_id': user_id,
        'username': user[1],
        'display_name': user[4]
    }, room=room, include_self=False)

@socketio.on('leave_chat')
def handle_leave_chat(data):
    chat_id = data.get('chat_id')
    token = data.get('token')
    
    session_data = db.get_session(token)
    if not session_data:
        return
    
    user_id = session_data[1]
    room = f'chat_{chat_id}'
    leave_room(room)
    
    emit('user_left', {'user_id': user_id}, room=room)

@socketio.on('typing')
def handle_typing(data):
    chat_id = data.get('chat_id')
    token = data.get('token')
    
    session_data = db.get_session(token)
    if not session_data:
        return
    
    user_id = session_data[1]
    user = db.get_user_by_id(user_id)
    
    emit('user_typing', {
        'user_id': user_id,
        'username': user[1],
        'display_name': user[4]
    }, room=f'chat_{chat_id}', include_self=False)

# ==================== ЗАПУСК ====================

if __name__ == '__main__':
    print("🔴 RedLine Server запускается...")
    print(f"📍 Хост: {Config.HOST}:{Config.PORT}")
    
    if Config.SSL_CERT and Config.SSL_KEY:
        socketio.run(app, host=Config.HOST, port=Config.PORT, 
                    ssl_context=(Config.SSL_CERT, Config.SSL_KEY))
    else:
        socketio.run(app, host=Config.HOST, port=Config.PORT, debug=False)
