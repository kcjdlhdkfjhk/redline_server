import os

class Config:
    SECRET_KEY = 'redline_zero_secret_2025'
    DATABASE = 'redline.db'
    HOST = '0.0.0.0'
    PORT = 5000
    
    # Для HTTPS (опционально)
    SSL_CERT = None
    SSL_KEY = None
