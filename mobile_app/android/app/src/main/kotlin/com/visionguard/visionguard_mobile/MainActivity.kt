package com.visionguard.visionguard_mobile

import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import android.content.Intent
import android.os.Build
import android.provider.Settings

class MainActivity : FlutterActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "visionguard/notification_settings")
            .setMethodCallHandler { call, result ->
                if (call.method != "openAlertSound") {
                    result.notImplemented()
                } else {
                    val vibration = call.argument<Boolean>("vibration")
                    if (vibration == null || Build.VERSION.SDK_INT < Build.VERSION_CODES.O) {
                        result.error("unavailable", "Channel sound settings are unavailable.", null)
                    } else {
                        // Only existing sound-enabled channels; never expose an arbitrary intent/URI.
                        val channelId = "visionguard_alerts_s1v${if (vibration) 1 else 0}"
                        try {
                            startActivity(Intent(Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS)
                                .putExtra(Settings.EXTRA_APP_PACKAGE, packageName)
                                .putExtra(Settings.EXTRA_CHANNEL_ID, channelId))
                            result.success(null)
                        } catch (_: Exception) {
                            result.error("unavailable", "Android notification settings could not be opened.", null)
                        }
                    }
                }
            }
    }
}
