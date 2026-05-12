# OTK — Telegram гарант-бот с Web App

Telegram-бот, выступающий посредником-гарантом между продавцом и покупателем.
Включает Mini App (Telegram Web App) для удобной работы со сделками.

## Возможности

- Полный цикл сделки: `open` → `paying` → `paid` → `delivered` → `completed`
- Комиссия гаранта (настраивается в `.env`)
- Deep-link для приглашения покупателя: `https://t.me/<bot>?start=deal_<id>`
- Споры с разрешением администратором (возврат покупателю или выплата продавцу)
- Админ-команды: `/stats`, `/pending`
- Mini App на FastAPI с валидацией Telegram `initData` (HMAC-SHA256)
- SQLite + SQLAlchemy (async)

## Архитектура

```
bot/           # aiogram 3 (polling)
webapp/        # FastAPI + статичный Mini App (HTML/JS)
start.sh       # запуск в tmux + cloudflared tunnel
.env.example   # шаблон конфигурации
```

Бот и веб-апп используют общие модели и `init_db()` для SQLite.

## Установка на Ubuntu VPS

```bash
# 1. Зависимости системы
sudo apt update
sudo apt install -y python3 python3-venv python3-pip tmux curl

# 2. cloudflared (Cloudflare quick tunnel — без аккаунта/домена)
curl -L --output cloudflared.deb \
  https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb
sudo dpkg -i cloudflared.deb

# 3. Проект
git clone <your-repo-url> otk && cd otk
cp .env.example .env
nano .env   # заполните BOT_TOKEN, ADMIN_IDS, GUARANTOR_WALLET

# 4. Запуск
chmod +x start.sh
./start.sh
```

Скрипт:

1. Создаёт venv и ставит зависимости.
2. Поднимает FastAPI на `127.0.0.1:8080` в tmux-сессии `otk-web`.
3. Запускает `cloudflared tunnel` в `otk-tunnel`, ловит выданный
   `https://<random>.trycloudflare.com` и сохраняет его в `.env`
   как `WEBAPP_URL` (бот передаёт его в `WebAppInfo`).
4. Запускает бота в `otk-bot`.

### Управление

```bash
./start.sh           # запуск всего
./start.sh status    # состояние сессий tmux
./start.sh logs web  # attach к логу web-app (web|tunnel|bot)
./start.sh restart   # перезапустить с нуля
./start.sh stop      # остановить все сессии
```

Прямое подключение к tmux также работает:

```bash
tmux ls
tmux attach -t otk-bot
# отсоединиться: Ctrl-b, затем d
```

## Команды бота

| Команда        | Кто        | Что делает                                    |
| -------------- | ---------- | --------------------------------------------- |
| `/start`       | все        | приветствие, главное меню                     |
| `/new`         | продавец   | создать сделку (FSM-визард)                   |
| `/deals`       | все        | список своих сделок                           |
| `/deal <id>`   | участник   | открыть карточку сделки                       |
| `/stats`       | админ      | агрегированная статистика                     |
| `/pending`     | админ      | сделки, требующие действий                    |
| `/help`        | все        | краткая справка                               |

### Сценарий сделки

1. Продавец: `Создать сделку` → заполняет поля → получает ссылку.
2. Покупатель переходит по ссылке → `Присоединиться` → видит реквизиты гаранта.
3. Админ подтверждает приход средств кнопкой `Подтвердить оплату (admin)`.
4. Продавец: `Товар отправлен`.
5. Покупатель: `Подтвердить получение` → сделка завершена, админу приходит
   уведомление о необходимости выплаты продавцу.
6. При конфликте любой участник может нажать `Открыть спор` — админ
   разруливает решением `Вернуть покупателю` / `Отдать продавцу`.

## Mini App

Доступен из бота кнопкой `Открыть панель (Web App)`. Показывает список ваших
сделок и форму создания новой. Авторизация строится на валидации
`window.Telegram.WebApp.initData` через HMAC (`WebAppData` секрет из
`BOT_TOKEN`).

## Настройка cloudflared для постоянного домена (опционально)

Quick-tunnel (`trycloudflare.com`) перегенерируется при каждом старте.
Для постоянного поддомена:

```bash
cloudflared tunnel login
cloudflared tunnel create otk
cloudflared tunnel route dns otk otk.example.com
# ~/.cloudflared/config.yml:
#   tunnel: <id>
#   credentials-file: /home/ubuntu/.cloudflared/<id>.json
#   ingress:
#     - hostname: otk.example.com
#       service: http://127.0.0.1:8080
#     - service: http_status:404
cloudflared tunnel run otk
```

В таком случае пропишите `WEBAPP_URL=https://otk.example.com` вручную в `.env`
и в `start.sh` можно заменить команду туннеля на `cloudflared tunnel run otk`.

## Безопасность

- Никогда не коммитьте `.env` (уже в `.gitignore`).
- `ADMIN_IDS` — список Telegram user-id'ов, которые получают кнопки
  подтверждения оплаты и разрешения споров. Любой другой пользователь
  эти действия выполнить не сможет.
- Web App принимает только запросы с корректным `X-Init-Data` заголовком.
