package com.example.app

import androidx.compose.material3.DatePicker
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import com.google.android.play.agesignals.AgeSignalsManagerFactory
import com.google.android.play.agesignals.AgeSignalsRequest

fun checkAge(context: android.content.Context) {
    AgeSignalsManagerFactory.create(context)
        .checkAgeSignals(AgeSignalsRequest.builder().build())
        .addOnSuccessListener { result -> println(result.userStatus()) }
}

@Composable
fun BirthdayStep() {
    val state = rememberDatePickerState(initialSelectedDateMillis = System.currentTimeMillis())
    DatePicker(state = state)
}

@Composable
fun ChatScreen() {}
