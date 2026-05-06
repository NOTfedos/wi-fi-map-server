package com.example.wifigpssender

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

data class UiState(
    val isRunning: Boolean = false,
    val currentLocationText: String = "неизвестно",
    val lastEspMessageTime: String = "—",
    val lastServerSendTime: String = "—",
    val statusText: String = "остановлено"
)

object AppState {
    private val _state = MutableStateFlow(UiState())
    val state: StateFlow<UiState> = _state

    fun update(transform: (UiState) -> UiState) {
        _state.value = transform(_state.value)
    }
}