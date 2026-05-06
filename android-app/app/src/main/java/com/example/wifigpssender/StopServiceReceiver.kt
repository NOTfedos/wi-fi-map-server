package com.example.wifigpssender

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

class StopServiceReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
        val serviceIntent = Intent(context, BleForegroundService::class.java).apply {
            action = BleForegroundService.ACTION_STOP
        }
        context.startService(serviceIntent)
    }
}