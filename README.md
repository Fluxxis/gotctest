# Trustify Market — Telegram Гарант-бот с Web App

Telegram-бот гарантийных сделок с Mini App (Web App). Бренд: **Testify OTC**.

## Возможности

- Полный цикл сделки: `open → paying → paid → delivered → completed`
- Команда `/buy #<id>` — покупатель мгновенно присоединяется (без проверки баланса)
- Продавец получает уведомление при входе покупателя в сделку
- Управление реквизитами: криптовалюта / номер телефона / номер карты
- Споры с разрешением админом
- Mini App: фиолетово-чёрный дизайн, liquid-glass навигация, фейковая статистика
- Фото `start.png` в приветственном сообщении + inline-кнопка на Web App

## Быстрый старт (Ubuntu VPS)

```bash
sudo apt update && sudo apt install -y python3 python3-venv tmux curl
# cloudflared
curl -L -o cloudflared.deb https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb
sudo dpkg -i cloudflared.deb

git clone <repo> && cd gotctest
cp .env.example .env && nano .env  # BOT_TOKEN, ADMIN_IDS, GUARANTOR_WALLET
chmod +x start.sh
./start.sh
```

## Команды бота

| Команда | Описание |
|---------|----------|
| `/start` | Приветствие с фото + inline Web App |
| `/new` | Создать сделку (FSM) |
| `/buy #<id>` | Присоединиться как покупатель |
| `/deals` | Мои сделки |
| `/deal <id>` | Карточка сделки |
| `/stats` | Статистика (админ) |
| `/pending` | Ожидающие действий (админ) |

## Web App (Mini App)

- **Главная** — список сделок + статистика (184 895 сделок / $3 629 394 / ~328 онлайн)
- **Новая сделка** — форма создания
- **Реквизиты** — добавление/удаление (crypto / phone / card)
- **Профиль** — информация о пользователе

Дизайн: фиолетово-чёрный, liquid-glass нижнее меню с blur-эффектом.
