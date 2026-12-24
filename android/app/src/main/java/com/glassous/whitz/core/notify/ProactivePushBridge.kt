package com.glassous.whitz.core.notify

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.content.ContextCompat

/**
 * Pluggable push-token bridge for proactive holiday notifications.
 *
 * Firebase Cloud Messaging is intentionally decoupled so the app ships cleanly
 * without `google-services.json`. Once Firebase credentials are added, swap in
 * an FCM-backed implementation of [PushTokenRegistrar] and call [registerCurrentToken]
 * only after the user opts into notifications.
 */
interface PushTokenRegistrar {
    val isConfigured: Boolean
    suspend fun registerCurrentToken(deviceLabel: String = "")
}

object NoopPushTokenRegistrar : PushTokenRegistrar {
    override val isConfigured: Boolean = false
    override suspend fun registerCurrentToken(deviceLabel: String) = Unit
}

object NotificationPermissionHelper {
    /** Returns true when Android 13+ runtime notification permission is still needed. */
    fun requiresRuntimePermission(context: Context): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return false
        return ContextCompat.checkSelfPermission(
            context,
            Manifest.permission.POST_NOTIFICATIONS,
        ) != PackageManager.PERMISSION_GRANTED
    }

    /** Permission string to pass to `ActivityResultContracts.RequestPermission()` on explicit opt-in. */
    fun runtimePermissionName(): String? {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            Manifest.permission.POST_NOTIFICATIONS
        } else {
            null
        }
    }
}
