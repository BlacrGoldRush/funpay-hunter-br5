import os
import logging
import requests
import re
from flask import Flask
from bs4 import BeautifulSoup
from datetime import datetime
import threading
import time
from telegram import Bot
from telegram.error import TelegramError

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Конфигурация (НЕ ЗАБУДЬТЕ добавить в Render!)
TELEGRAM_BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', '').strip()
TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID', '').strip()

# Глобальные переменные
found_items = {}
monitoring_active = False
monitoring_thread = None

def send_telegram_message(message, parse_mode='HTML'):
    """Отправка сообщения в Telegram с обработкой ошибок"""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        logger.warning("⚠️ Telegram не настроен")
        return False
    
    try:
        bot = Bot(token=TELEGRAM_BOT_TOKEN)
        bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=message, parse_mode=parse_mode)
        logger.info(f"📨 Отправлено в Telegram")
        return True
    except TelegramError as e:
        logger.error(f"❌ Ошибка Telegram: {e}")
        return False
    except Exception as e:
        logger.error(f"❌ Общая ошибка при отправке в Telegram: {e}")
        return False

def fast_parse_funpay():
    """БЫСТРЫЙ парсинг (оптимизированный для Render)"""
    try:
        url = "https://funpay.com/chips/186/"
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        }
        
        logger.info("⚡ Быстрый парсинг...")
        
        # Быстрый запрос с таймаутом 10 сек
        response = requests.get(url, headers=headers, timeout=10)
        
        if response.status_code != 200:
            logger.error(f"❌ HTTP {response.status_code}")
            return []
        
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Ищем только онлайн карточки
        cards = soup.find_all('a', class_='tc-item', attrs={'data-online': '1'})
        logger.info(f"📦 Найдено онлайн карточек: {len(cards)}")
        
        items = []
        
        # Быстрая обработка только первых 10 карточек
        for card in cards[:10]:
            try:
                # 1. Извлекаем сервер
                server_elem = card.find('div', class_='tc-server')
                server = server_elem.get_text(strip=True) if server_elem else "Неизвестен"
                
                # 2. Извлекаем продавца
                seller_elem = card.find('div', class_='media-user-name')
                seller = seller_elem.get_text(strip=True) if seller_elem else "Неизвестен"
                
                # 3. Извлекаем цену
                price_elem = card.find('div', class_='tc-price')
                if not price_elem:
                    continue
                
                price_text = price_elem.get_text(strip=True)
                price_match = re.search(r'([\d,.]+)', price_text.replace(' ', ''))
                if not price_match:
                    continue
                
                price_str = price_match.group(1).replace(',', '.')
                try:
                    price = float(price_str)
                except:
                    continue
                
                # Фильтр цены
                if price < 10 or price > 50000:
                    continue
                
                # 4. Извлекаем ссылку
                href = card.get('href', '')
                link = f"https://funpay.com{href}" if href.startswith('/') else href
                
                # 5. Создаем ID
                item_id = f"{server}_{seller}_{price}"
                
                items.append({
                    'id': item_id,
                    'title': f"Black Russia | {server} | {seller}",
                    'price': price,
                    'link': link,
                    'server': server,
                    'seller': seller
                })
                
            except Exception:
                continue
        
        logger.info(f"✅ Найдено товаров: {len(items)}")
        return items
        
    except requests.exceptions.Timeout:
        logger.error("⏱️ Таймаут запроса")
        return []
    except Exception as e:
        logger.error(f"💥 Ошибка: {e}")
        return []

def check_new_items():
    """Проверка новых товаров"""
    global found_items
    
    if not monitoring_active:
        return
    
    logger.info("🔍 Проверка...")
    
    items = fast_parse_funpay()
    
    for item in items:
        item_id = item['id']
        if item_id not in found_items:
            found_items[item_id] = item
            
            # Отправляем в Telegram
            message = (
                f"🎮 <b>НОВОЕ ПРЕДЛОЖЕНИЕ BLACK RUSSIA</b>\n\n"
                f"📦 <b>Сервер:</b> {item['server']}\n"
                f"👤 <b>Продавец:</b> {item['seller']}\n"
                f"💰 <b>Цена:</b> {item['price']} руб.\n"
                f"🟢 <b>Статус:</b> Продавец онлайн\n"
                f"🔗 <a href='{item['link']}'>Купить на FunPay</a>\n\n"
                f"⏰ {datetime.now().strftime('%H:%M:%S')}"
            )
            send_telegram_message(message)
    
    logger.info(f"📊 Всего товаров: {len(found_items)}")

def monitoring_loop():
    """Цикл мониторинга"""
    global monitoring_active
    
    logger.info("🔄 Мониторинг запущен")
    
    while monitoring_active:
        try:
            check_new_items()
            # Ждем 60 секунд (Render убивает частые запросы)
            for i in range(60):
                if not monitoring_active:
                    break
                time.sleep(1)
        except Exception as e:
            logger.error(f"❌ Ошибка мониторинга: {e}")
            time.sleep(30)

# ==================== FLASK ROUTES ====================

@app.route('/')
def index():
    return '''
    <!DOCTYPE html>
    <html>
    <head>
        <title>FunPay Hunter</title>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
            body { font-family: Arial; margin: 40px; }
            .btn { display: inline-block; padding: 10px 20px; margin: 5px; color: white; text-decoration: none; border-radius: 5px; }
            .btn-green { background: #28a745; }
            .btn-blue { background: #007bff; }
            .btn-red { background: #dc3545; }
        </style>
    </head>
    <body>
        <h1>🚀 FunPay Hunter для Black Russia</h1>
        
        <p><strong>Статус:</strong> ✅ Сервер работает</p>
        <p><strong>Время:</strong> ''' + datetime.now().strftime("%H:%M:%S") + '''</p>
        
        <div>
            <a href="/test" class="btn btn-blue">🔍 Тест парсинга</a>
            <a href="/start_monitor" class="btn btn-green">▶️ Запустить мониторинг</a>
            <a href="/stop_monitor" class="btn btn-red">⏹️ Остановить мониторинг</a>
        </div>
        
        <div style="margin-top: 30px;">
            <h3>📋 Если Telegram не работает:</h3>
            <ol>
                <li>Проверьте TELEGRAM_BOT_TOKEN в Render</li>
                <li>Проверьте TELEGRAM_CHAT_ID в Render</li>
                <li>Убедитесь, что бот добавлен в чат</li>
                <li>Отправьте боту команду /start</li>
            </ol>
        </div>
    </body>
    </html>
    '''

@app.route('/test')
def test():
    """Тест парсинга"""
    items = fast_parse_funpay()
    
    if items:
        result = f"<h2>✅ Найдено {len(items)} товаров:</h2>"
        for item in items:
            result += f'''
            <div style="border:1px solid #ddd; padding:15px; margin:10px; border-radius:5px;">
                <h4>{item['title']}</h4>
                <p><strong>Цена:</strong> {item['price']} руб.</p>
                <p><strong>Сервер:</strong> {item['server']}</p>
                <p><strong>Продавец:</strong> {item['seller']}</p>
                <p><a href="{item['link']}" target="_blank">Открыть на FunPay</a></p>
            </div>
            '''
    else:
        result = '''
        <div style="background:#f8d7da; padding:20px; border-radius:5px;">
            <h2>❌ Товары не найдены</h2>
            <p>Попробуйте позже или проверьте подключение к FunPay.</p>
        </div>
        '''
    
    return f'''
    <!DOCTYPE html>
    <html>
    <head><title>Тест парсинга</title></head>
    <body style="font-family:Arial; margin:20px;">
        <a href="/">← Назад</a>
        {result}
    </body>
    </html>
    '''

@app.route('/start_monitor')
def start_monitor():
    """Запуск мониторинга"""
    global monitoring_active, monitoring_thread
    
    if not monitoring_active:
        monitoring_active = True
        monitoring_thread = threading.Thread(target=monitoring_loop)
        monitoring_thread.daemon = True
        monitoring_thread.start()
        
        # Проверяем Telegram перед отправкой
        if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID:
            send_telegram_message("✅ <b>Мониторинг запущен!</b>\nБот начал отслеживать Black Russia.")
        
        return '''
        <!DOCTYPE html>
        <html>
        <body style="font-family:Arial; margin:20px;">
            <a href="/">← Назад</a>
            <h2>✅ Мониторинг запущен</h2>
            <p>Бот начал проверять новые предложения.</p>
            <p>Проверка каждые 60 секунд.</p>
        </body>
        </html>
        '''
    else:
        return '''
        <!DOCTYPE html>
        <html>
        <body style="font-family:Arial; margin:20px;">
            <a href="/">← Назад</a>
            <h2>⚠️ Мониторинг уже запущен</h2>
        </body>
        </html>
        '''

@app.route('/stop_monitor')
def stop_monitor():
    """Остановка мониторинга"""
    global monitoring_active
    monitoring_active = False
    
    if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID:
        send_telegram_message("⏸️ <b>Мониторинг остановлен</b>")
    
    return '''
    <!DOCTYPE html>
    <html>
    <body style="font-family:Arial; margin:20px;">
        <a href="/">← Назад</a>
        <h2>⏸️ Мониторинг остановлен</h2>
        <p>Бот больше не проверяет новые предложения.</p>
    </body>
    </html>
    '''

@app.route('/health')
def health():
    """Health check для Render"""
    return "OK", 200

# Запуск приложения
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 10000))
    app.run(host='0.0.0.0', port=port, debug=False, threaded=True)
