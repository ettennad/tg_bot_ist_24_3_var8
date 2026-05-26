import logging
import re
import asyncio
import requests
from bs4 import BeautifulSoup
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Резервная база
FALLBACK_CODES = {
    "52": "Нижегородская область", "152": "Нижегородская область", "252": "Нижегородская область",
    "77": "Москва", "97": "Москва", "99": "Москва", "177": "Москва", "197": "Москва", "199": "Москва",
    "277": "Москва", "299": "Москва", "777": "Москва", "797": "Москва", "799": "Москва", "977": "Москва",
    "78": "Санкт-Петербург", "98": "Санкт-Петербург", "178": "Санкт-Петербург", "198": "Санкт-Петербург", "778": "Санкт-Петербург",
    "23": "Краснодарский край", "93": "Краснодарский край", "123": "Краснодарский край", "193": "Краснодарский край",
    "16": "Республика Татарстан", "116": "Республика Татарстан", "716": "Республика Татарстан",
}

REGION_CODES = {}

def fetch_codes_from_quto() -> dict[str, str]:
    """Парсит quto.ru — получает коды и регионы"""
    url = "https://quto.ru/journal/praktika/avtomobilnye-kody-regionov.htm"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    try:
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        
        parsed = {}
        tables = soup.find_all("table")
        
        for table in tables:
            rows = table.find_all("tr")
            for row in rows:
                cells = row.find_all("td")
                if len(cells) >= 2:
                    codes_cell = cells[0].get_text(strip=True)
                    region = cells[1].get_text(strip=True)
                    region = re.sub(r"\s*\([^)]*\)", "", region).strip()
                    region = re.sub(r"\s+", " ", region)
                    
                    for code in re.findall(r"\b\d{2,3}\b", codes_cell):
                        if code not in parsed:
                            parsed[code] = region
        
        logger.info("✅ Спарсено %d кодов с quto.ru", len(parsed))
        return parsed if len(parsed) > 50 else FALLBACK_CODES
        
    except Exception as e:
        logger.error("Ошибка парсинга quto.ru: %s", e)
        return FALLBACK_CODES

def get_main_menu_keyboard():
    """Создаёт нижнее меню (поиск по коду, названию и помощь)"""
    keyboard = [
        [KeyboardButton("🚗 Поиск по коду"), KeyboardButton("📍 Поиск по названию")],
        [KeyboardButton("❓ Помощь")],
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

async def send_with_menu(update: Update, text: str, parse_mode: str = "Markdown"):
    """Отправляет сообщение с постоянным меню внизу"""
    await update.message.reply_text(
        text,
        parse_mode=parse_mode,
        reply_markup=get_main_menu_keyboard()
    )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /start — приветствие с меню"""
    user = update.effective_user
    first_name = user.first_name or "пользователь"
    
    await send_with_menu(
        update,
        f"👋 Привет, {first_name}!\n\n"
        f"🚗 *Автомобильные коды регионов РФ*\n"
        f"📊 Данные с quto.ru | Кодов в базе: {len(REGION_CODES)}\n\n"
        f"🔢 *Что я умею:*\n"
        f"• По коду → регион (52 → Нижегородская обл.)\n"
        f"• По названию → код (Москва → 77, 97, 99...)\n\n"
        f"👇 *Используй кнопки внизу экрана*"
    )

async def search_by_code_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Запрашивает ввод кода"""
    await send_with_menu(
        update,
        "🔢 *Введите код региона* цифрами (2 или 3 цифры)\n\n"
        "📌 Примеры: `52`, `152`, `77`, `777`\n\n"
        "💡 Можно ввести несколько кодов через пробел: `52 77 152`"
    )

async def search_by_region_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Запрашивает ввод названия региона"""
    await send_with_menu(
        update,
        "📍 *Введите название региона*\n\n"
        "📌 Примеры: `Москва`, `Нижегородская область`, `Татарстан`\n\n"
        "💡 Можно ввести часть названия"
    )

async def handle_code_search(update: Update, context: ContextTypes.DEFAULT_TYPE, code: str):
    """Обработка поиска по коду"""
    region = REGION_CODES.get(code, None)
    if region:
        all_codes = [c for c, r in REGION_CODES.items() if r == region]
        if len(all_codes) > 1:
            codes_str = ", ".join(sorted(all_codes, key=lambda x: int(x))[:15])
            await send_with_menu(
                update,
                f"✅ *Результат:*\n\n"
                f"🔢 Код: `{code}`\n"
                f"📍 Регион: {region}\n\n"
                f"📌 Другие коды этого региона: {codes_str}"
            )
        else:
            await send_with_menu(
                update,
                f"✅ *Результат:*\n\n🔢 Код: `{code}`\n📍 Регион: {region}"
            )
    else:
        await send_with_menu(
            update,
            f"❌ Код `{code}` не найден в базе.\n\n"
            f"📌 Попробуй: 52, 77, 152, 777 или введи название региона"
        )

async def handle_region_search(update: Update, context: ContextTypes.DEFAULT_TYPE, query: str):
    """Обработка поиска по названию региона"""
    found_regions = {}
    for code, region in REGION_CODES.items():
        if query.lower() in region.lower():
            if region not in found_regions:
                found_regions[region] = []
            found_regions[region].append(code)
    
    if found_regions:
        best_region = None
        for region in found_regions.keys():
            if best_region is None or len(region) < len(best_region):
                best_region = region
        
        codes = sorted(set(found_regions[best_region]), key=lambda x: int(x))[:15]
        codes_str = ", ".join(codes)
        await send_with_menu(
            update,
            f"✅ *Результат:*\n\n"
            f"📍 Регион: {best_region}\n"
            f"🔢 Коды: {codes_str}\n\n"
            f"📌 Всего кодов: {len(codes)}"
        )
    else:
        await send_with_menu(
            update,
            f"❌ Регион `{query}` не найден.\n\n"
            f"📌 Попробуй: Москва, Нижегородская, Татарстан\n"
            f"💡 Или введи код региона (52, 77)"
        )

async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка текстовых сообщений"""
    text = update.message.text.strip()
    
    # Обработка команд из нижнего меню
    if text == "🚗 Поиск по коду":
        await search_by_code_prompt(update, context)
    elif text == "📍 Поиск по названию":
        await search_by_region_prompt(update, context)
    elif text == "❓ Помощь":
        await help_command(update, context)
    # Если введены цифры — ищем по коду
    elif text.isdigit():
        await handle_code_search(update, context, text)
    # Если введены несколько кодов через пробел
    elif re.match(r"^[\d\s]+$", text):
        codes = re.findall(r"\d{2,3}", text)
        if codes:
            results = []
            for code in codes[:5]:
                region = REGION_CODES.get(code, "❌ Не найден")
                results.append(f"`{code}` → {region}")
            await send_with_menu(update, "✅ *Результаты:*\n\n" + "\n".join(results))
    else:
        await handle_region_search(update, context, text)

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /help и кнопка Помощь"""
    await send_with_menu(
        update,
        "📖 *Помощь*\n\n"
        "🔹 *Поиск по коду:*\n"
        "   Введи 2-3 цифры (52, 152, 77)\n"
        "   Или нажми кнопку '🚗 Поиск по коду'\n\n"
        "🔹 *Поиск по названию:*\n"
        "   Введи название региона (Москва, Нижегородская)\n"
        "   Или нажми кнопку '📍 Поиск по названию'\n\n"
        "📌 *Примеры:*\n"
        "   `52` → Нижегородская область\n"
        "   `77` → Москва\n"
        "   `Москва` → 77, 97, 99, 177...\n"
        "   `52 77 152` → несколько кодов сразу\n\n"
        "🔧 *Команды:*\n"
        "   /start — главное меню\n"
        "   /help — эта справка"
    )

async def main_async():
    """Асинхронный запуск бота"""
    global REGION_CODES
    print("🔄 Парсинг сайта quto.ru...")
    REGION_CODES = fetch_codes_from_quto()
    print(f"✅ Загружено {len(REGION_CODES)} кодов регионов")
    
    # ВСТАВЬ СВОЙ НОВЫЙ ТОКЕН
    TOKEN = "8737277856:AAHP5H0eYUIDKul2QoD158c_Y_L44VxAV6g"
    
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    
    print("✅ Бот ist_24_3_var8_bot запущен!")
    print("📱 Telegram: @ist_24_3_var8_bot")
    
    await app.initialize()
    await app.start()
    await app.updater.start_polling()
    
    try:
        while True:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        print("\n🛑 Остановка бота...")
        await app.updater.stop()
        await app.stop()
        await app.shutdown()

def main():
    asyncio.run(main_async())

if __name__ == "__main__":
    main()