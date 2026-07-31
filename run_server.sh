#!/bin/bash

echo "============================================"
echo "  🔴 REDLINE SERVER — ЗАПУСК"
echo "============================================"
echo ""

# Проверка Python
if ! command -v python3 &> /dev/null; then
    echo "❌ Python3 не установлен!"
    echo "Установи: sudo apt install python3 python3-pip"
    exit 1
fi

# Проверка зависимостей
if [ ! -f "requirements.txt" ]; then
    echo "❌ Файл requirements.txt не найден!"
    exit 1
fi

# Установка зависимостей
echo "📦 Установка зависимостей..."
pip3 install -r requirements.txt

# Проверка наличия БД
if [ ! -f "redline.db" ]; then
    echo "📁 Создание базы данных..."
    python3 -c "from database import Database; Database()"
fi

# Запуск сервера
echo "🚀 Запуск сервера..."
echo "📍 Сервер запущен на http://0.0.0.0:5000"
echo ""
echo "Нажми Ctrl+C для остановки"
echo "============================================"

python3 server.py
