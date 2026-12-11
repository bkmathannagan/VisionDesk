package com.visiondesk.student.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import com.visiondesk.student.network.NetworkManager

class StudentAgentService : Service() {

    companion object {
        const val CHANNEL_ID = "VisionDeskStudentServiceChannel"
        const val NOTIFICATION_ID = 1001
        
        @Volatile
        private var instanceManager: NetworkManager? = null

        fun getNetworkManager(context: Context): NetworkManager {
            return instanceManager ?: synchronized(this) {
                instanceManager ?: NetworkManager(context.applicationContext).also { instanceManager = it }
            }
        }
    }

    override fun onCreate() {
        super.onCreate()
        createNotificationChannel()
        getNetworkManager(this)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val studentName = intent?.getStringExtra("STUDENT_NAME") ?: "Android Student"
        val studentClass = intent?.getStringExtra("STUDENT_CLASS") ?: "Class A"
        val manualTeacherIp = intent?.getStringExtra("MANUAL_TEACHER_IP")

        val notification = createNotification("Student client connected to network")
        startForeground(NOTIFICATION_ID, notification)

        getNetworkManager(this).start(studentName, studentClass, manualTeacherIp)

        return START_STICKY
    }

    override fun onDestroy() {
        getNetworkManager(this).stop()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun createNotification(contentText: String): Notification {
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("VisionDesk Student Running")
            .setContentText(contentText)
            .setSmallIcon(android.R.drawable.stat_notify_chat)
            .setOngoing(true)
            .build()
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val serviceChannel = NotificationChannel(
                CHANNEL_ID,
                "VisionDesk Student Agent Channel",
                NotificationManager.IMPORTANCE_LOW
            )
            val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            manager.createNotificationChannel(serviceChannel)
        }
    }
}
