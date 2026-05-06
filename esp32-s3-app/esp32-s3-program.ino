#include <WiFi.h>
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>

// ===== Wi-Fi scan =====
void scanWiFi() {
  Serial.println("=== WiFi Scan start ===");
  int n = WiFi.scanNetworks();
  Serial.print("Found ");
  Serial.print(n);
  Serial.println(" networks");

  for (int i = 0; i < n; ++i) {
    Serial.print(i);
    Serial.print(": ");
    Serial.print(WiFi.SSID(i));
    Serial.print(" (RSSI ");
    Serial.print(WiFi.RSSI(i));
    Serial.print(" dBm) CH ");
    Serial.print(WiFi.channel(i));
    Serial.print(" ENC ");

    wifi_auth_mode_t enc = WiFi.encryptionType(i);
    switch (enc) {
      case WIFI_AUTH_OPEN:          Serial.print("OPEN"); break;
      case WIFI_AUTH_WEP:           Serial.print("WEP"); break;
      case WIFI_AUTH_WPA_PSK:       Serial.print("WPA"); break;
      case WIFI_AUTH_WPA2_PSK:      Serial.print("WPA2"); break;
      case WIFI_AUTH_WPA_WPA2_PSK:  Serial.print("WPA/WPA2"); break;
      case WIFI_AUTH_WPA2_ENTERPRISE: Serial.print("WPA2-ENT"); break;
      case WIFI_AUTH_WPA3_PSK:      Serial.print("WPA3"); break;
      case WIFI_AUTH_WPA2_WPA3_PSK: Serial.print("WPA2/WPA3"); break;
      default:                      Serial.print("UNKNOWN"); break;
    }
    Serial.println();
  }
  Serial.println("=== WiFi Scan end ===\n");

  WiFi.scanDelete();   // очищаем результаты
}

// ===== BLE part =====
// Сгенерируйте любые UUID, можно через uuidgenerator.net
// Один сервис и одна характеристика для приёма координат.
#define SERVICE_UUID        "12345678-1234-1234-1234-1234567890ab"
#define CHARACTERISTIC_UUID "abcdefab-1234-1234-1234-abcdefabcdef"

BLEServer* pServer = nullptr;
BLECharacteristic* pGpsChar = nullptr;
bool deviceConnected = false;
String lastGps = "";
String gpsRxBuffer = "";

// Callback на изменение характеристики (когда телефон пишет координаты)
class GpsCallbacks : public BLECharacteristicCallbacks {
  void onWrite(BLECharacteristic* characteristic) override {
    String value = characteristic->getValue();
    if (value.length() == 0) return;

    // Накапливаем куски входящей строки
    gpsRxBuffer += value;

    // Если в буфере есть завершённая строка, забираем её
    int newlinePos;
    while ((newlinePos = gpsRxBuffer.indexOf('\n')) >= 0) {
      String line = gpsRxBuffer.substring(0, newlinePos + 1); // включая \n
      gpsRxBuffer.remove(0, newlinePos + 1);

      lastGps = line;

      Serial.print("GPS from phone: ");
      Serial.print(lastGps); // print, а не println, т.к. \n уже внутри строки
    }
  }
};


// Callback на подключение/отключение
class ServerCallbacks : public BLEServerCallbacks {
  void onConnect(BLEServer* pServer) override {
    deviceConnected = true;
    Serial.println("BLE: phone connected");
  }

  void onDisconnect(BLEServer* pServer) override {
    deviceConnected = false;
    Serial.println("BLE: phone disconnected");
    // Разрешаем новое подключение
    pServer->startAdvertising();
  }
};

void setupBLE() {
  BLEDevice::init("ESP32-GPS-Bridge");      // имя, которое увидит телефон
  BLEDevice::setMTU(185);       
  Serial.printf("BLE MTU set to: %u\n", BLEDevice::getMTU());

  pServer = BLEDevice::createServer();
  pServer->setCallbacks(new ServerCallbacks());

  BLEService* pService = pServer->createService(SERVICE_UUID);

  pGpsChar = pService->createCharacteristic(
    CHARACTERISTIC_UUID,
    BLECharacteristic::PROPERTY_WRITE | BLECharacteristic::PROPERTY_WRITE_NR
  );
  pGpsChar->setCallbacks(new GpsCallbacks());
  pGpsChar->addDescriptor(new BLE2902());

  pService->start();

  BLEAdvertising* pAdvertising = BLEDevice::getAdvertising();
  pAdvertising->addServiceUUID(SERVICE_UUID);
  pAdvertising->setScanResponse(true);
  pAdvertising->setMinPreferred(0x06);
  pAdvertising->setMinPreferred(0x12);

  BLEDevice::startAdvertising();
  Serial.println("BLE: advertising started");
}

unsigned long lastScan = 0;
const unsigned long scanIntervalMs = 10000; // сканировать WiFi каждые 10 секунд

void setup() {
  Serial.begin(115200);
  delay(1000);

  // Wi-Fi только в режиме STA
  WiFi.mode(WIFI_STA);
  WiFi.disconnect(true, true);
  delay(100);

  Serial.println("ESP32-S3 WiFi/BLE GPS bridge starting...");

  setupBLE();
}

void loop() {
  unsigned long now = millis();

  // Периодический скан Wi-Fi
  if (now - lastScan > scanIntervalMs) {
    lastScan = now;
    scanWiFi();

    Serial.print("Last GPS (if any): ");
    if (lastGps.length() > 0) {
      Serial.println(lastGps);
    } else {
      Serial.println("no data yet");
    }
    Serial.println();
  }

  // Здесь можно добавить другую логику
  delay(100);
}
