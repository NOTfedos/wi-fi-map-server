package com.example.wifigpssender

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanFilter
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.location.Location
import android.os.Build
import android.os.IBinder
import android.os.ParcelUuid
import androidx.core.app.ActivityCompat
import androidx.core.app.NotificationCompat
import com.google.android.gms.location.LocationCallback
import com.google.android.gms.location.LocationRequest
import com.google.android.gms.location.LocationResult
import com.google.android.gms.location.LocationServices
import com.google.android.gms.location.Priority
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancelChildren
import kotlinx.coroutines.launch
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONException
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID

class BleForegroundService : Service() {

    companion object {
        const val ACTION_START = "ACTION_START"
        const val ACTION_STOP = "ACTION_STOP"

        private const val NOTIFICATION_CHANNEL_ID = "ble_wifi_scan_channel"
        private const val NOTIFICATION_ID = 1001

        // ===== НАСТРОЙКИ ПОД ТВОЙ ESP32 =====
        private const val DEVICE_NAME = "ESP32S3-WiFi-Scanner"
        private const val SERVER_URL = "http://78.17.16.84:8000/api/wifi-scan"

        private val SERVICE_UUID: UUID =
            UUID.fromString("12345678-1234-1234-1234-1234567890ab")

        private val CHARACTERISTIC_UUID: UUID =
            UUID.fromString("abcdefab-1234-1234-1234-abcdefabcdef")

        private val CLIENT_CONFIG_UUID: UUID =
            UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")
    }

    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    private lateinit var bluetoothManager: BluetoothManager
    private var bluetoothGatt: BluetoothGatt? = null
    private var scanning = false

    private lateinit var fusedLocationClient: com.google.android.gms.location.FusedLocationProviderClient
    private lateinit var okHttpClient: OkHttpClient

    private var currentLocation: Location? = null

    private var droppedJsonCount = 0

    // Буфер под реальные BLE-чанки от ESP32.
    // ESP32 завершает каждый JSON символом '\n', как и Python-клиент.
    private val incomingBuffer = StringBuilder()

    override fun onCreate() {
        super.onCreate()

        bluetoothManager = getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager
        fusedLocationClient = LocationServices.getFusedLocationProviderClient(this)
        okHttpClient = OkHttpClient()

        createNotificationChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_START -> startWork()
            ACTION_STOP -> stopWork()
        }
        return START_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun startWork() {
        startForeground(NOTIFICATION_ID, buildNotification("Запуск..."))

        AppState.update {
            it.copy(
                isRunning = true,
                statusText = "запуск..."
            )
        }

        requestLocationUpdates()
        startBleScan()
    }

    private fun stopWork() {
        stopBleScan()
        disconnectGatt()
        serviceScope.coroutineContext.cancelChildren()
        incomingBuffer.clear()

        AppState.update {
            it.copy(
                isRunning = false,
                statusText = "остановлено"
            )
        }

        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    private fun createNotificationChannel() {
        val manager = getSystemService(NotificationManager::class.java)
        val channel = NotificationChannel(
            NOTIFICATION_CHANNEL_ID,
            "BLE WiFi Scanner",
            NotificationManager.IMPORTANCE_LOW
        )
        manager.createNotificationChannel(channel)
    }

    private fun buildNotification(text: String): Notification {
        val stopIntent = Intent(this, StopServiceReceiver::class.java)
        val stopPendingIntent = PendingIntent.getBroadcast(
            this,
            1,
            stopIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        val openAppIntent = Intent(this, MainActivity::class.java)
        val openAppPendingIntent = PendingIntent.getActivity(
            this,
            2,
            openAppIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        return NotificationCompat.Builder(this, NOTIFICATION_CHANNEL_ID)
            .setContentTitle("BLE WiFi Scanner работает")
            .setContentText(text)
            .setSmallIcon(android.R.drawable.stat_sys_data_bluetooth)
            .setOngoing(true)
            .setContentIntent(openAppPendingIntent)
            .addAction(android.R.drawable.ic_media_pause, "Выключить", stopPendingIntent)
            .build()
    }

    private fun updateNotification(text: String) {
        val manager = getSystemService(NotificationManager::class.java)
        manager.notify(NOTIFICATION_ID, buildNotification(text))
    }

    // ------------------------------------------------
    // LOCATION
    // ------------------------------------------------

    private fun requestLocationUpdates() {
        if (!hasLocationPermission()) return

        val request = LocationRequest.Builder(
            Priority.PRIORITY_HIGH_ACCURACY,
            10_000L
        ).setMinUpdateIntervalMillis(5_000L).build()

        fusedLocationClient.requestLocationUpdates(
            request,
            object : LocationCallback() {
                override fun onLocationResult(result: LocationResult) {
                    currentLocation = result.lastLocation
                    currentLocation?.let { loc ->
                        AppState.update { state ->
                            state.copy(currentLocationText = formatLocation(loc))
                        }
                    }
                }
            },
            mainLooper
        )

        fusedLocationClient.lastLocation.addOnSuccessListener { loc ->
            if (loc != null) {
                currentLocation = loc
                AppState.update { state ->
                    state.copy(currentLocationText = formatLocation(loc))
                }
            }
        }
    }

    private fun hasLocationPermission(): Boolean {
        return ActivityCompat.checkSelfPermission(
            this,
            Manifest.permission.ACCESS_FINE_LOCATION
        ) == PackageManager.PERMISSION_GRANTED ||
                ActivityCompat.checkSelfPermission(
                    this,
                    Manifest.permission.ACCESS_COARSE_LOCATION
                ) == PackageManager.PERMISSION_GRANTED
    }

    private fun formatLocation(loc: Location): String {
        return "lat=${loc.latitude}, lon=${loc.longitude}, acc=${loc.accuracy}m"
    }

    // ------------------------------------------------
    // BLE
    // ------------------------------------------------

    private fun startBleScan() {
        if (scanning) return
        if (!hasBleScanPermission()) return

        val adapter = bluetoothManager.adapter ?: run {
            AppState.update { it.copy(statusText = "Bluetooth adapter недоступен") }
            return
        }

        val scanner = adapter.bluetoothLeScanner ?: run {
            AppState.update { it.copy(statusText = "BLE scanner недоступен") }
            return
        }

        val filters = listOf(
            ScanFilter.Builder()
                .setDeviceName(DEVICE_NAME)
                .setServiceUuid(ParcelUuid(SERVICE_UUID))
                .build()
        )

        val settings = ScanSettings.Builder()
            .setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY)
            .build()

        scanning = true
        AppState.update { it.copy(statusText = "поиск ESP32...") }
        updateNotification("Поиск ESP32...")

        scanner.startScan(filters, settings, scanCallback)
    }

    private fun stopBleScan() {
        if (!scanning) return
        if (!hasBleScanPermission()) return

        val adapter = bluetoothManager.adapter ?: return
        adapter.bluetoothLeScanner?.stopScan(scanCallback)
        scanning = false
    }

    private fun hasBleScanPermission(): Boolean {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            ActivityCompat.checkSelfPermission(
                this,
                Manifest.permission.BLUETOOTH_SCAN
            ) == PackageManager.PERMISSION_GRANTED
        } else {
            true
        }
    }

    private fun hasBleConnectPermission(): Boolean {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            ActivityCompat.checkSelfPermission(
                this,
                Manifest.permission.BLUETOOTH_CONNECT
            ) == PackageManager.PERMISSION_GRANTED
        } else {
            true
        }
    }

    private val scanCallback = object : ScanCallback() {
        override fun onScanResult(callbackType: Int, result: ScanResult) {
            val device = result.device ?: return

            val deviceName = try {
                if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S ||
                    ActivityCompat.checkSelfPermission(
                        this@BleForegroundService,
                        Manifest.permission.BLUETOOTH_CONNECT
                    ) == PackageManager.PERMISSION_GRANTED
                ) {
                    device.name
                } else {
                    null
                }
            } catch (_: Exception) {
                null
            }

            if (deviceName == DEVICE_NAME) {
                stopBleScan()
                connectToDevice(device)
            }
        }

        override fun onScanFailed(errorCode: Int) {
            AppState.update { it.copy(statusText = "ошибка BLE scan: $errorCode") }
            updateNotification("Ошибка BLE scan: $errorCode")
        }
    }

    private fun connectToDevice(device: BluetoothDevice) {
        if (!hasBleConnectPermission()) return

        incomingBuffer.clear()

        AppState.update { it.copy(statusText = "подключение к $DEVICE_NAME...") }
        updateNotification("Подключение к $DEVICE_NAME...")

        bluetoothGatt = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            device.connectGatt(this, false, gattCallback, BluetoothDevice.TRANSPORT_LE)
        } else {
            device.connectGatt(this, false, gattCallback)
        }
    }

    private fun disconnectGatt() {
        try {
            bluetoothGatt?.disconnect()
            bluetoothGatt?.close()
        } catch (_: Exception) {
        }
        bluetoothGatt = null
    }

    private val gattCallback = object : BluetoothGattCallback() {

        override fun onConnectionStateChange(gatt: BluetoothGatt, status: Int, newState: Int) {
            when (newState) {
                BluetoothProfile.STATE_CONNECTED -> {
                    AppState.update { it.copy(statusText = "подключено, поиск сервисов...") }
                    updateNotification("Подключено к ESP32")
                    if (hasBleConnectPermission()) {
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
                            gatt.requestMtu(517)
                        } else {
                            gatt.discoverServices()
                        }
                    }
                }

                BluetoothProfile.STATE_DISCONNECTED -> {
                    AppState.update { it.copy(statusText = "отключено, переподключение...") }
                    updateNotification("ESP32 отключен, повторный поиск...")
                    disconnectGatt()
                    incomingBuffer.clear()
                    startBleScan()
                }
            }
        }

        override fun onServicesDiscovered(gatt: BluetoothGatt, status: Int) {
            if (status != BluetoothGatt.GATT_SUCCESS) {
                AppState.update { it.copy(statusText = "ошибка discoverServices: $status") }
                return
            }

            val service = gatt.getService(SERVICE_UUID)
            val characteristic = service?.getCharacteristic(CHARACTERISTIC_UUID)

            if (characteristic == null) {
                AppState.update { it.copy(statusText = "Characteristic не найден") }
                updateNotification("Characteristic не найден")
                return
            }

            enableNotifications(gatt, characteristic)
        }

        @Deprecated("Deprecated in Java")
        override fun onCharacteristicChanged(
            gatt: BluetoothGatt,
            characteristic: BluetoothGattCharacteristic
        ) {
            val value = characteristic.value ?: return
            handleIncomingBytes(value)
        }

        override fun onCharacteristicChanged(
            gatt: BluetoothGatt,
            characteristic: BluetoothGattCharacteristic,
            value: ByteArray
        ) {
            handleIncomingBytes(value)
        }

        override fun onMtuChanged(gatt: BluetoothGatt, mtu: Int, status: Int) {
            if (status == BluetoothGatt.GATT_SUCCESS) {
                AppState.update { it.copy(statusText = "MTU установлен: $mtu, поиск сервисов...") }
            } else {
                AppState.update { it.copy(statusText = "MTU change failed: $status, поиск сервисов...") }
            }

            if (hasBleConnectPermission()) {
                gatt.discoverServices()
            }
        }
    }

    private fun enableNotifications(
        gatt: BluetoothGatt,
        characteristic: BluetoothGattCharacteristic
    ) {
        if (!hasBleConnectPermission()) return

        gatt.setCharacteristicNotification(characteristic, true)

        val descriptor = characteristic.getDescriptor(CLIENT_CONFIG_UUID)
        if (descriptor != null) {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                gatt.writeDescriptor(
                    descriptor,
                    BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
                )
            } else {
                @Suppress("DEPRECATION")
                descriptor.value = BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
                @Suppress("DEPRECATION")
                gatt.writeDescriptor(descriptor)
            }
        }

        AppState.update { it.copy(statusText = "ожидание данных от ESP32...") }
        updateNotification("Ожидание данных от ESP32...")
    }

    // ------------------------------------------------
    // РАЗБОР ДАННЫХ ОТ ESP32
    // ------------------------------------------------

    private fun handleIncomingBytes(bytes: ByteArray) {
        val chunk = bytes.toString(Charsets.UTF_8)

        // Добавляем новый кусок
        incomingBuffer.append(chunk)

        // Страховка от бесконечного разрастания буфера
        if (incomingBuffer.length > 100_000) {
            incomingBuffer.clear()
            AppState.update {
                it.copy(statusText = "буфер BLE переполнен, очищен")
            }
            updateNotification("Буфер BLE очищен")
            return
        }

        while (true) {
            val newlineIndex = incomingBuffer.indexOf("\n")
            if (newlineIndex == -1) break

            val line = incomingBuffer.substring(0, newlineIndex).trim()
            incomingBuffer.delete(0, newlineIndex + 1)

            if (line.isBlank()) continue

            processCompleteJsonLine(line)
        }
    }

    private fun processCompleteJsonLine(line: String) {
        try {
            val json = JSONObject(line)

            AppState.update {
                it.copy(
                    lastEspMessageTime = nowText(),
                    statusText = "получены данные от ESP32"
                )
            }

            val type = json.optString("type", "")
            val status = json.optString("status", "")

            when {
                status == "ready" -> {
                    AppState.update {
                        it.copy(statusText = "ESP32 готов к работе")
                    }
                    updateNotification("ESP32 готов")
                }

                type == "wifi_scan" -> {
                    updateNotification("Получен wifi_scan от ESP32")
                    serviceScope.launch {
                        sendToServer(json)
                    }
                }

                else -> {
                    AppState.update {
                        it.copy(statusText = "получен JSON неизвестного типа")
                    }
                }
            }

        } catch (_: Exception) {
            droppedJsonCount++

            val shortPreview = if (line.length > 120) {
                line.take(120) + "..."
            } else {
                line
            }

            AppState.update {
                it.copy(
                    statusText = "битый JSON от ESP32 (#$droppedJsonCount)"
                )
            }

            updateNotification("Поврежденный JSON пропущен")

            android.util.Log.e(
                "BleForegroundService",
                "Broken JSON from ESP32: $shortPreview"
            )
        }
    }

    // ------------------------------------------------
    // HTTP
    // ------------------------------------------------

    private suspend fun sendToServer(espJson: JSONObject) {
        try {
            val payload = JSONObject().apply {
                put("phone_timestamp", System.currentTimeMillis())
                put("phone_readable_time", nowText())

                currentLocation?.let { loc ->
                    put("phone_location", JSONObject().apply {
                        put("latitude", loc.latitude)
                        put("longitude", loc.longitude)
                        put("accuracy_m", loc.accuracy)
                        put("altitude", loc.altitude)
                        put("speed", loc.speed)
                        put("bearing", loc.bearing)
                        put("provider", loc.provider ?: "unknown")
                        put("location_time", loc.time)
                    })
                } ?: put("phone_location", JSONObject().apply {
                    put("error", "location_unavailable")
                })

                put("esp_payload", espJson)
            }

            val body = payload.toString()
                .toRequestBody("application/json; charset=utf-8".toMediaType())

            val request = Request.Builder()
                .url(SERVER_URL)
                .post(body)
                .build()

            okHttpClient.newCall(request).execute().use { response ->
                if (response.isSuccessful) {
                    AppState.update {
                        it.copy(
                            lastServerSendTime = nowText(),
                            statusText = "успешно отправлено на сервер"
                        )
                    }
                    updateNotification("Последняя отправка: ${nowText()}")
                } else {
                    AppState.update {
                        it.copy(statusText = "ошибка HTTP: ${response.code}")
                    }
                    updateNotification("Ошибка HTTP: ${response.code}")
                }
            }
        } catch (e: Exception) {
            AppState.update {
                it.copy(statusText = "ошибка отправки: ${e.message}")
            }
            updateNotification("Ошибка отправки на сервер")
        }
    }

    private fun nowText(): String {
        return SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.getDefault())
            .format(Date())
    }
}