"""Translations (DE/EN). The Russian source text is the lookup key."""
import os
import sqlite3
from contextvars import ContextVar

DB_PATH = os.getenv("DB_NAME", "users.db")
_lang: ContextVar[str] = ContextVar("lang", default="en")
_cache: dict = {}

TEXTS = {
    "ID не найден":
        ("ID nicht gefunden", "ID not found"),
    "Неверный формат данных":
        ("Ungültiges Datenformat", "Invalid data format"),
    "ID не удалось подтвердить":
        ("ID konnte nicht bestätigt werden", "ID could not be verified"),
    "Цена изменилась. Откройте каталог заново.":
        ("Der Preis hat sich geändert. Bitte den Katalog neu öffnen.", "The price has changed. Please reopen the catalog."),
    "Товар распродан":
        ("Ausverkauft", "Sold out"),
    "Товар не найден у поставщика":
        ("Artikel beim Lieferanten nicht gefunden", "Item not found at the supplier"),
    "Ошибка проверки: {0}":
        ("Fehler bei der Prüfung: {0}", "Check failed: {0}"),
    "Магазин временно не принимает заказы. Попробуйте позже.":
        ("Der Shop nimmt vorübergehend keine Bestellungen an. Bitte später erneut versuchen.", "The shop is temporarily not accepting orders. Please try again later."),
    "HTTP {0} невалидный JSON":
        ("HTTP {0}, ungültiges JSON", "HTTP {0}, invalid JSON"),
    "⚠️ Заказ отменён. Stars возвращены.":
        ("⚠️ Bestellung storniert. Stars wurden erstattet.", "⚠️ Order cancelled. Stars have been refunded."),
    "⚠️ Заказ не выполнен, возврат оформляется. Поддержка: @{0}":
        ("⚠️ Bestellung nicht ausgeführt, Erstattung läuft. Support: @{0}", "⚠️ Order not completed, refund in progress. Support: @{0}"),
    "⚠️ Не удалось выполнить заказ. Мы свяжемся с вами для возврата средств. Поддержка: @{0}":
        ("⚠️ Die Bestellung konnte nicht ausgeführt werden. Wir melden uns wegen der Erstattung. Support: @{0}", "⚠️ The order could not be completed. We will contact you about a refund. Support: @{0}"),
    "🆘 Поддержка":
        ("🆘 Support", "🆘 Support"),
    "🏠 Меню":
        ("🏠 Menü", "🏠 Menu"),
    "🎮 Пополнение игр":
        ("🎮 Spiele aufladen", "🎮 Game top-ups"),
    "🎁 Гифт-карты":
        ("🎁 Geschenkkarten", "🎁 Gift cards"),
    "🔑 Ключи игр":
        ("🔑 Spielschlüssel", "🔑 Game keys"),
    "⭐ Telegram Stars и Premium":
        ("⭐ Telegram Stars und Premium", "⭐ Telegram Stars and Premium"),
    "🔍 Поиск по каталогу":
        ("🔍 Katalogsuche", "🔍 Search catalog"),
    "👤 Профиль":
        ("👤 Profil", "👤 Profile"),
    "📜 История":
        ("📜 Verlauf", "📜 History"),
    "ℹ️ О нас":
        ("ℹ️ Über uns", "ℹ️ About us"),
    "⬅️ Назад":
        ("⬅️ Zurück", "⬅️ Back"),
    "🛒 Каталог товаров":
        ("🛒 Produktkatalog", "🛒 Product catalog"),
    "👤 Мой профиль":
        ("👤 Mein Profil", "👤 My profile"),
    "✅ Наши отзывы":
        ("✅ Bewertungen", "✅ Reviews"),
    "💬 Наш чат":
        ("💬 Unser Chat", "💬 Our chat"),
    "🛒 Перейти в каталог":
        ("🛒 Zum Katalog", "🛒 Go to catalog"),
    "👋 <b>Привеет, {name}!</b> 🫶\n\n🚀 Этот бот создан, чтобы ты мог быстро, безопасно и удобно купить дешёвый донат для своих любимых игр!\n\n❓ <b>Почему выбирают нас?</b>\n• ⚡️ Быстрая автоматическая выдача товара 24/7\n• 💰 Дешевле, чем в игре\n• ✅ Безопасно — оплата через Telegram Stars и USDT\n• 🙋 Поддержка 24/7 — если что-то пошло не так, мы обязательно поможем\n\n🎮 Игры · 🎁 Гифт-карты · 🔑 Ключи · 🟦 Steam · ⭐ Telegram Stars и Premium\n\n🎮 <b>Играй с нами, играй с выгодой!</b>\nОстались вопросы? Пиши в поддержку — мы на связи!\n\nДля покупок используй клавиатуру внизу 👇":
        ("👋 <b>Hallo, {name}!</b> 🫶\n\n🚀 Mit diesem Bot kaufst du schnell, sicher und bequem günstige In-Game-Währung für deine Lieblingsspiele!\n\n❓ <b>Warum wir?</b>\n• ⚡️ Schnelle automatische Lieferung rund um die Uhr\n• 💰 Günstiger als im Spiel\n• ✅ Sicher: Zahlung per Telegram Stars und USDT\n• 🙋 Support rund um die Uhr: Wenn etwas schiefgeht, helfen wir\n\n🎮 Spiele · 🎁 Geschenkkarten · 🔑 Schlüssel · 🟦 Steam · ⭐ Telegram Stars und Premium\n\n🎮 <b>Spiel mit uns und spar dabei!</b>\nFragen? Schreib dem Support, wir sind da!\n\nFür Käufe nutze die Tastatur unten 👇", "👋 <b>Hi, {name}!</b> 🫶\n\n🚀 This bot lets you buy cheap in-game currency for your favourite games quickly, safely and conveniently!\n\n❓ <b>Why choose us?</b>\n• ⚡️ Fast automatic delivery 24/7\n• 💰 Cheaper than in the game\n• ✅ Safe: pay with Telegram Stars and USDT\n• 🙋 24/7 support: if something goes wrong, we will help\n\n🎮 Games · 🎁 Gift cards · 🔑 Keys · 🟦 Steam · ⭐ Telegram Stars and Premium\n\n🎮 <b>Play with us and save!</b>\nQuestions? Contact support, we are here!\n\nUse the keyboard below to shop 👇"),
    "ℹ️ <b>О нашем магазине</b>\n\n🚀 Мы продаём игровую валюту, гифт-карты, ключи для игр, пополнение Steam, Telegram Stars и Premium.\n\n<b>Почему выбирают нас:</b>\n• ⚡️ Моментальная автоматическая выдача 24/7\n• 💎 Цены ниже, чем в официальных магазинах\n• 🛡 Безопасная оплата: Telegram Stars и криптовалюта USDT\n• 🙋 Поддержка 24/7 — всегда поможем, если что-то пошло не так\n\n🎮 <b>Играй с нами, играй с выгодой!</b>":
        ("ℹ️ <b>Über unseren Shop</b>\n\n🚀 Wir verkaufen Spielwährung, Geschenkkarten, Spielschlüssel, Steam-Guthaben, Telegram Stars und Premium.\n\n<b>Warum wir:</b>\n• ⚡️ Sofortige automatische Lieferung rund um die Uhr\n• 💎 Preise unter denen der offiziellen Shops\n• 🛡 Sichere Zahlung: Telegram Stars und Kryptowährung USDT\n• 🙋 Support rund um die Uhr: Wir helfen, wenn etwas schiefgeht\n\n🎮 <b>Spiel mit uns und spar dabei!</b>", "ℹ️ <b>About our shop</b>\n\n🚀 We sell game currency, gift cards, game keys, Steam top-ups, Telegram Stars and Premium.\n\n<b>Why choose us:</b>\n• ⚡️ Instant automatic delivery 24/7\n• 💎 Prices below the official stores\n• 🛡 Safe payment: Telegram Stars and USDT cryptocurrency\n• 🙋 24/7 support: we help if something goes wrong\n\n🎮 <b>Play with us and save!</b>"),
    "Оплатить {0} ⭐ (Stars)":
        ("Bezahlen {0} ⭐ (Stars)", "Pay {0} ⭐ (Stars)"),
    "Оплатить {0:.2f} USDT":
        ("Bezahlen {0:.2f} USDT", "Pay {0:.2f} USDT"),
    "✅ Использовать сохранённые":
        ("✅ Gespeicherte verwenden", "✅ Use saved"),
    "✏️ Ввести новые":
        ("✏️ Neue eingeben", "✏️ Enter new"),
    "друг":
        ("Freund", "friend"),
    "🔗 <b>Мы в Telegram:</b>":
        ("🔗 <b>Wir auf Telegram:</b>", "🔗 <b>We are on Telegram:</b>"),
    "👤 <b>Профиль</b>\n🆔 <code>{0}</code>\n\n🎮 <b>Сохранённые ID:</b>\n":
        ("👤 <b>Profil</b>\n🆔 <code>{0}</code>\n\n🎮 <b>Gespeicherte IDs:</b>\n", "👤 <b>Profile</b>\n🆔 <code>{0}</code>\n\n🎮 <b>Saved IDs:</b>\n"),
    "<i>нет</i>":
        ("<i>keine</i>", "<i>none</i>"),
    "📜 <b>История</b>\n\nПока нет покупок.":
        ("📜 <b>Verlauf</b>\n\nNoch keine Käufe.", "📜 <b>History</b>\n\nNo purchases yet."),
    "📜 <b>История</b>\n\n":
        ("📜 <b>Verlauf</b>\n\n", "📜 <b>History</b>\n\n"),
    "⬅️ В меню":
        ("⬅️ Zum Menü", "⬅️ To menu"),
    "🛍 <b>Выберите раздел</b> 👇":
        ("🛍 <b>Bereich wählen</b> 👇", "🛍 <b>Choose a section</b> 👇"),
    "🆘 <b>Поддержка</b>\n\nЕсли возник вопрос или проблема с заказом, напишите нам:\n👉 @{0}\n\nМы на связи и обязательно поможем!":
        ("🆘 <b>Support</b>\n\nBei Fragen oder Problemen mit einer Bestellung schreib uns:\n👉 @{0}\n\nWir sind erreichbar und helfen gern!", "🆘 <b>Support</b>\n\nIf you have a question or a problem with an order, write to us:\n👉 @{0}\n\nWe are here and happy to help!"),
    "🏠 <b>Главное меню</b>\nВыберите раздел 👇":
        ("🏠 <b>Hauptmenü</b>\nBereich wählen 👇", "🏠 <b>Main menu</b>\nChoose a section 👇"),
    "🎮 <b>Пополнение игр</b>":
        ("🎮 <b>Spiele aufladen</b>", "🎮 <b>Game top-ups</b>"),
    "🎁 <b>Гифт-карты</b>":
        ("🎁 <b>Geschenkkarten</b>", "🎁 <b>Gift cards</b>"),
    "🔑 <b>Ключи игр</b>":
        ("🔑 <b>Spielschlüssel</b>", "🔑 <b>Game keys</b>"),
    "Нет товаров.":
        ("Keine Artikel.", "No items."),
    "🔍 Поиск":
        ("🔍 Suche", "🔍 Search"),
    "Выберите игру 👆":
        ("Spiel wählen 👆", "Choose a game 👆"),
    "🔍 <b>Поиск</b>\nВведите название игры или сервиса, например: <i>pubg</i>, <i>steam</i>, <i>roblox</i>":
        ("🔍 <b>Suche</b>\nGib den Namen eines Spiels oder Dienstes ein, z. B.: <i>pubg</i>, <i>steam</i>, <i>roblox</i>", "🔍 <b>Search</b>\nEnter the name of a game or service, e.g.: <i>pubg</i>, <i>steam</i>, <i>roblox</i>"),
    "Введите название игры текстом.":
        ("Bitte den Spielnamen als Text eingeben.", "Please enter the game name as text."),
    "Не найдено.":
        ("Nichts gefunden.", "Nothing found."),
    "Результаты 👇":
        ("Ergebnisse 👇", "Results 👇"),
    "⚠️ Ошибка загрузки. Попробуйте позже.":
        ("⚠️ Ladefehler. Bitte später erneut versuchen.", "⚠️ Loading error. Please try again later."),
    "⚠️ Ошибка загрузки: {0}":
        ("⚠️ Ladefehler: {0}", "⚠️ Loading error: {0}"),
    "Нет товаров в наличии.":
        ("Keine Artikel auf Lager.", "No items in stock."),
    "⚠️ Есть ограничения по странам активации.\n":
        ("⚠️ Es gibt Länderbeschränkungen bei der Aktivierung.\n", "⚠️ There are country restrictions for activation.\n"),
    "💰 Цены указаны в USDT\nВыберите товар 👇":
        ("💰 Preise in USDT\nArtikel wählen 👇", "💰 Prices in USDT\nChoose an item 👇"),
    "Вариант для <b>{0}</b> 👇":
        ("Variante für <b>{0}</b> 👇", "Variant for <b>{0}</b> 👇"),
    "⚠️ Товар устарел.":
        ("⚠️ Artikel veraltet.", "⚠️ Item is outdated."),
    "Игровой ID":
        ("Spiel-ID", "Game ID"),
    "Ваши сохранённые данные:\n{0}":
        ("Deine gespeicherten Daten:\n{0}", "Your saved data:\n{0}"),
    "🎮 Выберите <b>{0}</b>:":
        ("🎮 Wähle <b>{0}</b>:", "🎮 Choose <b>{0}</b>:"),
    "🎮 Введите <b>{0}</b>:":
        ("🎮 Gib <b>{0}</b> ein:", "🎮 Enter <b>{0}</b>:"),
    "Сессия устарела. Откройте каталог заново.":
        ("Sitzung abgelaufen. Bitte den Katalog neu öffnen.", "Session expired. Please reopen the catalog."),
    "Сохранённые данные не найдены.":
        ("Gespeicherte Daten nicht gefunden.", "Saved data not found."),
    "Устарело, откройте каталог заново.":
        ("Veraltet, bitte den Katalog neu öffnen.", "Outdated, please reopen the catalog."),
    "Выберите вариант кнопкой выше 👆":
        ("Bitte die Option über die Schaltfläche oben wählen 👆", "Please choose an option with the button above 👆"),
    "Введите значение текстом или нажмите «Назад».":
        ("Wert als Text eingeben oder auf „Zurück“ tippen.", "Enter the value as text or tap “Back”."),
    "❌ Слишком короткое значение.":
        ("❌ Wert zu kurz.", "❌ Value too short."),
    "❌ Слишком длинное значение.":
        ("❌ Wert zu lang.", "❌ Value too long."),
    "⏳ Проверяем данные...":
        ("⏳ Daten werden geprüft...", "⏳ Checking data..."),
    "✅ Да, это мой аккаунт":
        ("✅ Ja, das ist mein Konto", "✅ Yes, this is my account"),
    "✏️ Ввести другой":
        ("✏️ Andere eingeben", "✏️ Enter another"),
    "Аккаунт найден:\n👤 <b>{0}</b>{1}\n\nЭто ваш аккаунт?":
        ("Konto gefunden:\n👤 <b>{0}</b>{1}\n\nIst das dein Konto?", "Account found:\n👤 <b>{0}</b>{1}\n\nIs this your account?"),
    "🔄 Повторить проверку":
        ("🔄 Erneut prüfen", "🔄 Check again"),
    "⚠️ Сервис проверки ID временно недоступен. Попробуйте через минуту.":
        ("⚠️ Der ID-Prüfdienst ist vorübergehend nicht erreichbar. Bitte in einer Minute erneut versuchen.", "⚠️ The ID check service is temporarily unavailable. Please try again in a minute."),
    "❌ Не удалось подтвердить ID. Проверьте данные или обратитесь в поддержку.":
        ("❌ ID konnte nicht bestätigt werden. Daten prüfen oder den Support kontaktieren.", "❌ Could not verify the ID. Check your data or contact support."),
    "❌ {0}":
        ("❌ {0}", "❌ {0}"),
    "🧾 <b>Ваш заказ</b>\n━━━━━━━━━━━━\n{0}📦 {1}\n━━━━━━━━━━━━\n💎 USDT — моментально\n⭐ Stars — заморозка 21 день\n\n👇 Выберите способ оплаты":
        ("🧾 <b>Deine Bestellung</b>\n━━━━━━━━━━━━\n{0}📦 {1}\n━━━━━━━━━━━━\n💎 USDT: sofort\n⭐ Stars: 21 Tage Sperrfrist\n\n👇 Zahlungsart wählen", "🧾 <b>Your order</b>\n━━━━━━━━━━━━\n{0}📦 {1}\n━━━━━━━━━━━━\n💎 USDT: instant\n⭐ Stars: 21-day hold\n\n👇 Choose a payment method"),
    "💎 Оплатить {0:.2f} USDT":
        ("💎 Bezahlen {0:.2f} USDT", "💎 Pay {0:.2f} USDT"),
    "⭐ <b>Telegram</b>\n━━━━━━━━━━━━\n⭐ Звёзды — для подарков, ботов и каналов\n💎 Premium — подписка на 3, 6 или 12 месяцев\n━━━━━━━━━━━━\n💳 Оплата в USDT\n📨 Выдача на @username получателя":
        ("⭐ <b>Telegram</b>\n━━━━━━━━━━━━\n⭐ Stars: für Geschenke, Bots und Kanäle\n💎 Premium: Abo für 3, 6 oder 12 Monate\n━━━━━━━━━━━━\n💳 Zahlung in USDT\n📨 Lieferung an den @username des Empfängers", "⭐ <b>Telegram</b>\n━━━━━━━━━━━━\n⭐ Stars: for gifts, bots and channels\n💎 Premium: subscription for 3, 6 or 12 months\n━━━━━━━━━━━━\n💳 Payment in USDT\n📨 Delivered to the recipient's @username"),
    "⚠️ Не удалось получить цены. Попробуйте позже.":
        ("⚠️ Preise konnten nicht abgerufen werden. Bitte später erneut versuchen.", "⚠️ Could not get prices. Please try again later."),
    "⭐ <b>Telegram Stars</b>\n💰 Цены в USDT\nВыберите количество 👇":
        ("⭐ <b>Telegram Stars</b>\n💰 Preise in USDT\nMenge wählen 👇", "⭐ <b>Telegram Stars</b>\n💰 Prices in USDT\nChoose an amount 👇"),
    "Цена недоступна, попробуйте позже.":
        ("Preis nicht verfügbar, bitte später erneut versuchen.", "Price unavailable, please try again later."),
    "💎 {0} мес. — {1:.2f} USDT":
        ("💎 {0} Mon. — {1:.2f} USDT", "💎 {0} mo. — {1:.2f} USDT"),
    "💎 <b>Telegram Premium</b>\n💰 Цены в USDT\nВыберите срок 👇":
        ("💎 <b>Telegram Premium</b>\n💰 Preise in USDT\nLaufzeit wählen 👇", "💎 <b>Telegram Premium</b>\n💰 Prices in USDT\nChoose a term 👇"),
    "💎 Telegram Premium {0} мес.":
        ("💎 Telegram Premium {0} Mon.", "💎 Telegram Premium {0} mo."),
    "🟦 <b>Пополнение Steam</b>\n━━━━━━━━━━━━\nПополнение кошелька по логину Steam.\n💳 Оплата в USDT\n\nВыберите сумму 👇":
        ("🟦 <b>Steam-Guthaben aufladen</b>\n━━━━━━━━━━━━\nAufladung des Guthabens per Steam-Login.\n💳 Zahlung in USDT\n\nBetrag wählen 👇", "🟦 <b>Steam top-up</b>\n━━━━━━━━━━━━\nTop up a wallet by Steam login.\n💳 Payment in USDT\n\nChoose an amount 👇"),
    "Сумма недоступна.":
        ("Betrag nicht verfügbar.", "Amount unavailable."),
    "👤 Для себя (@{0})":
        ("👤 Für mich (@{0})", "👤 For myself (@{0})"),
    "📨 Отправьте <b>@username</b> получателя.":
        ("📨 Sende den <b>@username</b> des Empfängers.", "📨 Send the recipient's <b>@username</b>."),
    "🟦 Отправьте <b>логин Steam</b> (не никнейм!), на который нужно пополнить кошелёк.":
        ("🟦 Sende den <b>Steam-Login</b> (nicht den Spitznamen!), dessen Guthaben aufgeladen werden soll.", "🟦 Send the <b>Steam login</b> (not the nickname!) whose wallet should be topped up."),
    "{0}\n💰 К оплате: <b>{1:.2f} USDT</b>\n\n{2}":
        ("{0}\n💰 Zu zahlen: <b>{1:.2f} USDT</b>\n\n{2}", "{0}\n💰 To pay: <b>{1:.2f} USDT</b>\n\n{2}"),
    "🧾 <b>Ваш заказ</b>\n━━━━━━━━━━━━\n📦 {0}\n👤 Получатель: <code>{1}</code>\n━━━━━━━━━━━━\n💎 К оплате: <b>{2:.2f} USDT</b>{3}\n\n⚠️ Проверьте данные: после выдачи возврат невозможен.":
        ("🧾 <b>Deine Bestellung</b>\n━━━━━━━━━━━━\n📦 {0}\n👤 Empfänger: <code>{1}</code>\n━━━━━━━━━━━━\n💎 Zu zahlen: <b>{2:.2f} USDT</b>{3}\n\n⚠️ Daten prüfen: Nach der Lieferung ist keine Erstattung möglich.", "🧾 <b>Your order</b>\n━━━━━━━━━━━━\n📦 {0}\n👤 Recipient: <code>{1}</code>\n━━━━━━━━━━━━\n💎 To pay: <b>{2:.2f} USDT</b>{3}\n\n⚠️ Check the details: no refund is possible after delivery."),
    "Сессия устарела.":
        ("Sitzung abgelaufen.", "Session expired."),
    "Сессия устарела. Откройте меню заново.":
        ("Sitzung abgelaufen. Bitte das Menü neu öffnen.", "Session expired. Please reopen the menu."),
    "❌ Неверный username. Пример: <code>@durov</code>":
        ("❌ Ungültiger Username. Beispiel: <code>@durov</code>", "❌ Invalid username. Example: <code>@durov</code>"),
    "❌ Введите логин Steam одним словом (без пробелов).":
        ("❌ Steam-Login in einem Wort eingeben (ohne Leerzeichen).", "❌ Enter the Steam login as one word (no spaces)."),
    "⏳ Проверяем логин...":
        ("⏳ Login wird geprüft...", "⏳ Checking login..."),
    "❌ На этот аккаунт нельзя пополнить кошелёк. Проверьте логин.":
        ("❌ Dieses Konto kann nicht aufgeladen werden. Login prüfen.", "❌ This account cannot be topped up. Check the login."),
    "\n⚠️ Логин не удалось проверить заранее, убедитесь, что он верный.":
        ("\n⚠️ Der Login konnte vorab nicht geprüft werden, bitte sicherstellen, dass er stimmt.", "\n⚠️ The login could not be verified in advance, please make sure it is correct."),
    "❌ Неверный логин Steam.":
        ("❌ Ungültiger Steam-Login.", "❌ Invalid Steam login."),
    "⚠️ Сервис проверки временно недоступен. Попробуйте через минуту.":
        ("⚠️ Der Prüfdienst ist vorübergehend nicht erreichbar. Bitte in einer Minute erneut versuchen.", "⚠️ The check service is temporarily unavailable. Please try again in a minute."),
    "❌ Товар недоступен: {0}":
        ("❌ Artikel nicht verfügbar: {0}", "❌ Item unavailable: {0}"),
    "⚠️ У вас уже есть неоплаченный счёт на этот товар. Оплатите его или подождите, пока истечёт.":
        ("⚠️ Für diesen Artikel gibt es bereits eine unbezahlte Rechnung. Bitte bezahlen oder warten, bis sie abläuft.", "⚠️ You already have an unpaid invoice for this item. Please pay it or wait until it expires."),
    "Этот товар оплачивается только в USDT.":
        ("Dieser Artikel kann nur in USDT bezahlt werden.", "This item can only be paid for in USDT."),
    "⏳ Выставляем счёт...":
        ("⏳ Rechnung wird erstellt...", "⏳ Creating invoice..."),
    "Покупка":
        ("Kauf", "Purchase"),
    "Оплата":
        ("Zahlung", "Payment"),
    "Товар":
        ("Artikel", "Item"),
    "❌ Не удалось выставить счёт Stars: {0}. Оплата не требуется, попробуйте ещё раз.":
        ("❌ Stars-Rechnung konnte nicht erstellt werden: {0}. Keine Zahlung nötig, bitte erneut versuchen.", "❌ Could not create the Stars invoice: {0}. No payment needed, please try again."),
    "❌ Сумма мала.":
        ("❌ Betrag zu klein.", "❌ Amount too small."),
    "⏳ Создаём счёт...":
        ("⏳ Rechnung wird erstellt...", "⏳ Creating invoice..."),
    "Покупка {0}":
        ("Kauf {0}", "Purchase {0}"),
    "⚠️ Платёжная система не ответила. Если вы не получили ссылку на оплату — ничего не платите, попробуйте позже.":
        ("⚠️ Das Zahlungssystem hat nicht geantwortet. Falls du keinen Zahlungslink erhalten hast, zahle nichts und versuche es später erneut.", "⚠️ The payment system did not respond. If you did not receive a payment link, do not pay anything and try again later."),
    "❌ Ошибка платёжной системы. Попробуйте позже.":
        ("❌ Fehler im Zahlungssystem. Bitte später erneut versuchen.", "❌ Payment system error. Please try again later."),
    "💳 Перейти к оплате":
        ("💳 Zur Zahlung", "💳 Go to payment"),
    "✅ Я оплатил":
        ("✅ Ich habe bezahlt", "✅ I have paid"),
    "Счёт на <b>{0} USDT</b>\nСчёт действует 15 минут.":
        ("Rechnung über <b>{0} USDT</b>\nDie Rechnung ist 15 Minuten gültig.", "Invoice for <b>{0} USDT</b>\nThe invoice is valid for 15 minutes."),
    "Заказ не найден.":
        ("Bestellung nicht gefunden.", "Order not found."),
    "Чужой заказ.":
        ("Fremde Bestellung.", "Someone else's order."),
    "Уже в обработке.":
        ("Wird bereits bearbeitet.", "Already being processed."),
    "Ожидаем данные.":
        ("Warte auf Daten.", "Waiting for data."),
    "Ошибка сверки ID.":
        ("Fehler beim Abgleich der ID.", "ID matching error."),
    "Сумма не подтверждена.":
        ("Betrag nicht bestätigt.", "Amount not confirmed."),
    "Уже обрабатывается.":
        ("Wird bereits verarbeitet.", "Already being processed."),
    "✅ Оплата подтверждена!":
        ("✅ Zahlung bestätigt!", "✅ Payment confirmed!"),
    "✅ Крипта получена! Выполняем...":
        ("✅ Krypto erhalten! Bestellung wird ausgeführt...", "✅ Crypto received! Processing your order..."),
    "Ожидаем перевод.":
        ("Warte auf die Überweisung.", "Waiting for the transfer."),
    "Счёт истёк.":
        ("Rechnung abgelaufen.", "Invoice expired."),
    "Статус: {0}.":
        ("Status: {0}.", "Status: {0}."),
    "Ошибка счёта.":
        ("Rechnungsfehler.", "Invoice error."),
    "Чужой счёт.":
        ("Fremde Rechnung.", "Someone else's invoice."),
    "Счёт уже оплачен или истёк.":
        ("Rechnung bereits bezahlt oder abgelaufen.", "Invoice already paid or expired."),
    "Неверная валюта.":
        ("Ungültige Währung.", "Invalid currency."),
    "Неверная сумма.":
        ("Ungültiger Betrag.", "Invalid amount."),
    "⚠️ Не удалось обработать платёж. Stars возвращены.":
        ("⚠️ Die Zahlung konnte nicht verarbeitet werden. Stars wurden erstattet.", "⚠️ The payment could not be processed. Stars have been refunded."),
    "⚠️ Платёж не удалось обработать. Напишите в поддержку: @{0}":
        ("⚠️ Die Zahlung konnte nicht verarbeitet werden. Bitte den Support kontaktieren: @{0}", "⚠️ The payment could not be processed. Please contact support: @{0}"),
    "Платёж уже обработан.":
        ("Zahlung bereits verarbeitet.", "Payment already processed."),
    "заказ не найден":
        ("заказ не найден", "заказ не найден"),
    "чужой заказ":
        ("чужой заказ", "чужой заказ"),
    "неверная валюта":
        ("неверная валюта", "неверная валюта"),
    "неверная сумма":
        ("неверная сумма", "неверная сумма"),
    "✅ Оплата получена! Выполняем...":
        ("✅ Zahlung erhalten! Bestellung wird ausgeführt...", "✅ Payment received! Processing your order..."),
    "🎉 <b>Спасибо за покупку!</b>\n\n<code>{0}</code>":
        ("🎉 <b>Danke für deinen Kauf!</b>\n\n<code>{0}</code>", "🎉 <b>Thank you for your purchase!</b>\n\n<code>{0}</code>"),
    "🎉 <b>Спасибо за покупку!</b>\nТовар отправлен на <code>{0}</code>.":
        ("🎉 <b>Danke für deinen Kauf!</b>\nDer Artikel wurde an <code>{0}</code> gesendet.", "🎉 <b>Thank you for your purchase!</b>\nThe item was sent to <code>{0}</code>."),
    "⚠️ Заказ выполняется дольше обычного. Мы проверим вручную. Поддержка: @{0}":
        ("⚠️ Die Bestellung dauert länger als üblich. Wir prüfen sie manuell. Support: @{0}", "⚠️ The order is taking longer than usual. We will check it manually. Support: @{0}"),
    "⚠️ Заказ выполняется дольше обычного. Мы разберёмся вручную. Поддержка: @{0}":
        ("⚠️ Die Bestellung dauert länger als üblich. Wir klären das manuell. Support: @{0}", "⚠️ The order is taking longer than usual. We will sort it out manually. Support: @{0}"),
    "⏳ Заказ оплачен и выполняется. Пришлём результат сразу после выполнения.":
        ("⏳ Die Bestellung ist bezahlt und wird ausgeführt. Du erhältst das Ergebnis sofort danach.", "⏳ The order is paid and being processed. You will get the result right after."),
    "❌ Счёт истёк.":
        ("❌ Rechnung abgelaufen.", "❌ Invoice expired."),
}


def _(text):
    lang = _lang.get()
    if lang == "ru" or text not in TEXTS:
        return text
    return TEXTS[text][0 if lang == "de" else 1]


def variants(text):
    """All language versions of a button text (for reply-keyboard handlers)."""
    return {text, *TEXTS.get(text, ())}


def _normalize(code):
    short = (code or "")[:2]
    return short if short in ("de", "ru") else "en"


def _db():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.execute("CREATE TABLE IF NOT EXISTS langs (user_id INTEGER PRIMARY KEY, lang TEXT)")
    return conn


def use_user(user_id, code=None):
    """Select a user's language; remember it for background messages."""
    if code:
        lang = _normalize(code)
        if _cache.get(user_id) != lang:
            with _db() as conn:
                conn.execute("INSERT OR REPLACE INTO langs VALUES (?, ?)", (user_id, lang))
            _cache[user_id] = lang
    elif user_id not in _cache:
        with _db() as conn:
            row = conn.execute("SELECT lang FROM langs WHERE user_id=?", (user_id,)).fetchone()
        _cache[user_id] = row[0] if row else "en"
    _lang.set(_cache[user_id])


async def lang_mw(handler, event, data):
    """aiogram outer middleware: set the language from the Telegram user."""
    user = getattr(event, "from_user", None)
    if user:
        use_user(user.id, user.language_code)
    return await handler(event, data)
