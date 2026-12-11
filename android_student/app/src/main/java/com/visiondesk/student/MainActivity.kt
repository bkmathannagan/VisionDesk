package com.visiondesk.student

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import com.visiondesk.student.service.StudentAgentService
import android.media.projection.MediaProjectionManager
import androidx.activity.result.contract.ActivityResultContracts
import com.visiondesk.student.ui.DashboardScreen

class MainActivity : ComponentActivity() {

    private val screenCaptureLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == RESULT_OK && result.data != null) {
            val projectionManager = getSystemService(MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
            val projection = projectionManager.getMediaProjection(result.resultCode, result.data!!)
            StudentAgentService.getNetworkManager(applicationContext).setMediaProjection(projection)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        setContent {
            MaterialTheme {
                Surface(
                    modifier = Modifier.fillMaxSize(),
                    color = MaterialTheme.colorScheme.background
                ) {
                    val networkManager = remember { StudentAgentService.getNetworkManager(applicationContext) }

                    val connectionState by networkManager.connectionState.collectAsState()
                    val teacherIp by networkManager.teacherIpState.collectAsState()
                    val lastMessage by networkManager.lastMessageState.collectAsState()
                    val broadcastFrame by networkManager.broadcastFrameState.collectAsState()

                    DashboardScreen(
                        connectionState = connectionState,
                        teacherIp = teacherIp,
                        lastMessage = lastMessage,
                        broadcastFrame = broadcastFrame,
                        onStartService = { name, studentClass, manualIp ->
                            try {
                                val projectionManager = getSystemService(MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
                                screenCaptureLauncher.launch(projectionManager.createScreenCaptureIntent())
                            } catch (e: Exception) {
                                android.util.Log.e("MainActivity", "Error launching MediaProjection: ${e.message}")
                            }

                            val intent = Intent(this, StudentAgentService::class.java).apply {
                                putExtra("STUDENT_NAME", name)
                                putExtra("STUDENT_CLASS", studentClass)
                                putExtra("MANUAL_TEACHER_IP", manualIp)
                            }
                            if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.O) {
                                startForegroundService(intent)
                            } else {
                                startService(intent)
                            }
                        },
                        onStopService = {
                            val intent = Intent(this, StudentAgentService::class.java)
                            stopService(intent)
                        },
                        onExitApp = {
                            try {
                                val intent = Intent(this, StudentAgentService::class.java)
                                stopService(intent)
                                StudentAgentService.getNetworkManager(applicationContext).stop()
                            } catch (e: Exception) {
                                android.util.Log.e("MainActivity", "Error stopping service on exit: ${e.message}")
                            }
                            finishAffinity()
                        }
                    )
                }
            }
        }
    }
}
