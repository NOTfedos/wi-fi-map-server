import asyncio
from bleak import BleakScanner, BleakClient
import geocoder  # для примера, координаты по IP


SERVICE_UUID        = "12345678-1234-1234-1234-1234567890ab"
CHARACTERISTIC_UUID = "abcdefab-1234-1234-1234-abcdefabcdef"
DEVICE_NAME         = "ESP32-GPS-Bridge"   # имя BLE-устройства ESP32


async def get_gps_coords():
    """
    Пример получения координат.
    Здесь используем geocoder.ip("me") -> координаты по IP.
    Вместо этого можно подставить чтение с реального GPS.
    """
    g = geocoder.ip("me")  # может вернуть None, если сервис не доступен [web:21]
    if g.ok and g.latlng:
        lat, lon = g.latlng
        return lat, lon
    return None, None


async def main():
    print("Сканирую BLE-устройства...")
    devices = await BleakScanner.discover()
    target = None
    for d in devices:
        print(d)
        if d.name == DEVICE_NAME:
            target = d
            break

    if not target:
        print(f"Устройство с именем '{DEVICE_NAME}' не найдено")
        return

    print(f"Нашёл ESP32: {target.address}, подключаюсь...")

    async with BleakClient(target.address) as client:
        if not client.is_connected:
            print("Не удалось подключиться к ESP32")
            return

        print("Подключено к ESP32")

        while True:
            lat, lon = await get_gps_coords()
            if lat is None:
                print("Не удалось получить координаты")
            else:
                payload = f"{lat:.6f},{lon:.6f}"
                print("Отправляю:", payload)
                try:
                    await client.write_gatt_char(
                        CHARACTERISTIC_UUID,
                        bytes(payload, "utf-8"),
                        response=True
                    )
                except Exception as e:
                    print("Ошибка при отправке:", e)
                    break

            await asyncio.sleep(5)  # период отправки, сек


if __name__ == "__main__":
    asyncio.run(main())
