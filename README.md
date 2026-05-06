# Wi‑Fi Map Server

Система для сбора и визуализации Wi‑Fi сетей с геопривязкой.

## Состав проекта

- **Android-приложение** — подключается к ESP32-S3 по BLE, получает Wi‑Fi scan JSON, добавляет координаты телефона и отправляет данные на сервер.
- **ESP32-S3** — выполняет Wi‑Fi scan и обменивается данными по BLE.
- **FastAPI сервер** — принимает данные, сохраняет их в SQLite и показывает карту Wi‑Fi сетей.

## Архитектура

```text
ESP32-S3 --BLE--> Android app --HTTP+JSON--> FastAPI --SQLite--> Web map
```

## Структура

```text
wi-fi-map-server/
├── android-app/
├── app-server/
└── esp32-s3-app/
```

## Android

Функции:
- поиск ESP32 по BLE
- подключение по GATT
- получение Wi‑Fi scan JSON
- определение координат телефона
- отправка данных на сервер
- foreground service с уведомлением

Используется:
- Kotlin
- BLE API
- Fused Location Provider
- OkHttp
- ViewBinding

Параметры:
- device name: `ESP32S3-WiFi-Scanner`
- service UUID: `12345678-1234-1234-1234-1234567890ab`
- characteristic UUID: `abcdefab-1234-1234-1234-abcdefabcdef`
- endpoint: `http://78.17.16.84:8000/api/wifi-scan`

### Запуск Android
1. Открыть `android-app/` в Android Studio
2. Выполнить Gradle Sync
3. Установить приложение на телефон
4. Выдать разрешения Bluetooth / Location / Notifications
5. Нажать **Включить**

## Сервер

Стек:
- FastAPI
- SQLAlchemy
- Pydantic
- SQLite
- Leaflet

Endpoints:
- `GET /` — проверка сервера
- `GET /map` — страница карты
- `GET /api/health` — health check
- `POST /api/wifi-scan` — прием новых данных
- `GET /api/wifi-scan` — список батчей
- `GET /api/wifi-points` — сырые точки
- `GET /api/wifi-aggregated-networks` — агрегированные сети

Что хранится:
- батчи сканирования
- координаты телефона
- сырые JSON payloads
- отдельные записи по Wi‑Fi сетям

Карта:
- одна точка = один агрегированный BSSID
- используются SSID, BSSID, RSSI, канал, шифрование
- поддерживаются фильтры по поиску, числу наблюдений и GPS accuracy

### Запуск сервера

```bash
cd app-server
python -m venv .venv
```

Windows:
```bash
.venv\Scripts\activate
```

Linux/macOS:
```bash
source .venv/bin/activate
```

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

После запуска:
- `http://127.0.0.1:8000/`
- `http://127.0.0.1:8000/map`

## Формат данных

```json
{
  "phone_timestamp": 1710000000000,
  "phone_readable_time": "2026-05-06 13:20:11",
  "phone_location": {
    "latitude": 55.751244,
    "longitude": 37.618423,
    "accuracy_m": 8.5
  },
  "esp_payload": {
    "type": "wifi_scan",
    "device": "ESP32S3-WiFi-Scanner",
    "network_count": 3,
    "millis": 123456,
    "networks": [
      {
        "ssid": "MyWiFi",
        "bssid": "AA:BB:CC:DD:EE:FF",
        "rssi_dbm": -61,
        "channel": 6,
        "encryption": "WPA2"
      }
    ]
  }
}
```

Сервер принимает и альтернативные имена полей: `device_name/device`, `scan_time/millis`, `rssi/rssi_dbm`.

## ESP32-S3

В каталоге `esp32-s3-app/`:
- `esp32-s3-program.ino`
- `send-gps-over-BLE.py`

### Прошивка
1. Открыть `esp32-s3-program.ino`
2. Выбрать плату ESP32-S3
3. Выбрать COM-порт
4. Загрузить прошивку
5. Открыть Serial Monitor

### Важное замечание
Текущий `esp32-s3-program.ino` в репозитории выглядит как BLE GPS bridge:
- BLE name: `ESP32-GPS-Bridge`
- принимает GPS по BLE write
- выполняет Wi‑Fi scan и печатает его в Serial

Это не полностью совпадает с Android-клиентом, который ожидает `ESP32S3-WiFi-Scanner` и прием JSON от ESP32. Если финальная схема проекта — `ESP32 -> Android -> Server`, ESP32-часть стоит синхронизировать с Android по имени устройства, UUID и формату BLE JSON.

## Быстрый сценарий
1. Запустить FastAPI сервер
2. Прошить и включить ESP32-S3
3. Запустить Android-приложение
4. Подключиться к ESP32 по BLE
5. Отправлять Wi‑Fi scan данные на сервер с координатами
6. Открыть `/map` и смотреть карту сетей

## Что можно улучшить
- синхронизировать Android и ESP32 протокол
- добавить авторизацию
- перейти с SQLite на PostgreSQL
- добавить экспорт GeoJSON/CSV
- добавить тепловую карту RSSI
- завернуть сервер в Docker

## Репозиторий
`https://github.com/NOTfedos/wi-fi-map-server`
