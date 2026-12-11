package com.visiondesk.student.ui

import android.app.Activity
import android.content.pm.ActivityInfo
import android.graphics.Bitmap
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

import android.content.Intent
import android.net.Uri

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DashboardScreen(
    connectionState: String,
    teacherIp: String,
    lastMessage: String,
    broadcastFrame: Bitmap? = null,
    onStartService: (name: String, studentClass: String, manualIp: String) -> Unit,
    onStopService: () -> Unit,
    onExitApp: () -> Unit = {}
) {
    val context = LocalContext.current
    var name by remember { mutableStateOf("Android Student") }
    var studentClass by remember { mutableStateOf("Class 10A") }
    var manualTeacherIp by remember { mutableStateOf("") }
    var isConnected by remember { mutableStateOf(false) }
    var isFullScreen by remember { mutableStateOf(false) }
    var showCompanyInfo by remember { mutableStateOf(false) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("VisionDesk Student Client", fontWeight = FontWeight.Bold) },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.primaryContainer
                ),
                actions = {
                    IconButton(onClick = { showCompanyInfo = true }) {
                        Text("ℹ️", fontSize = 18.sp)
                    }
                    Button(
                        onClick = onExitApp,
                        colors = ButtonDefaults.buttonColors(
                            containerColor = Color(0xFFD32F2F),
                            contentColor = Color.White
                        ),
                        shape = RoundedCornerShape(6.dp),
                        modifier = Modifier.padding(end = 8.dp)
                    ) {
                        Text("Exit App", fontWeight = FontWeight.Bold, fontSize = 12.sp)
                    }
                }
            )
        }
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            // Status Card
            Card(
                modifier = Modifier.fillMaxWidth(),
                colors = CardDefaults.cardColors(
                    containerColor = if (connectionState.startsWith("Connected")) Color(0xFFE8F5E9) else Color(0xFFFFEBEE)
                )
            ) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Text("Connection Status", fontSize = 14.sp, color = Color.Gray)
                    Text(
                        text = connectionState,
                        fontSize = 18.sp,
                        fontWeight = FontWeight.Bold,
                        color = if (connectionState.startsWith("Connected")) Color(0xFF2E7D32) else Color(0xFFC62828)
                    )
                    Spacer(modifier = Modifier.height(8.dp))
                    Text("Teacher IP: $teacherIp", fontSize = 14.sp)
                }
            }

            // Student Config Inputs
            OutlinedTextField(
                value = name,
                onValueChange = { name = it },
                label = { Text("Student Name") },
                modifier = Modifier.fillMaxWidth(),
                enabled = !isConnected
            )

            OutlinedTextField(
                value = studentClass,
                onValueChange = { studentClass = it },
                label = { Text("Class / Group") },
                modifier = Modifier.fillMaxWidth(),
                enabled = !isConnected
            )

            OutlinedTextField(
                value = manualTeacherIp,
                onValueChange = { manualTeacherIp = it },
                label = { Text("Teacher IP Address (Manual / Optional)") },
                placeholder = { Text("e.g. 192.168.1.100 (Leave empty for Auto-Discover)") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
                enabled = !isConnected
            )

            // Connect / Disconnect Buttons
            Button(
                onClick = {
                    if (!isConnected) {
                        onStartService(name, studentClass, manualTeacherIp.trim())
                        isConnected = true
                    } else {
                        onStopService()
                        isConnected = false
                    }
                },
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(8.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = if (!isConnected) MaterialTheme.colorScheme.primary else Color(0xFFD32F2F)
                )
            ) {
                Text(if (!isConnected) "Connect to Classroom" else "Disconnect Agent")
            }

            // Broadcast / Live Activity Log Card
            Card(
                modifier = Modifier
                    .fillMaxWidth()
                    .weight(1f),
                colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant)
            ) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text("Teacher Stream & Activity", fontWeight = FontWeight.Bold, fontSize = 16.sp)

                        OutlinedButton(
                            onClick = { isFullScreen = true },
                            enabled = broadcastFrame != null
                        ) {
                            Text("Full Screen ⛶", fontSize = 12.sp)
                        }
                    }

                    Spacer(modifier = Modifier.height(8.dp))

                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .background(Color.Black, RoundedCornerShape(8.dp))
                            .clickable(enabled = broadcastFrame != null) { isFullScreen = true },
                        contentAlignment = Alignment.Center
                    ) {
                        if (broadcastFrame != null) {
                            Image(
                                bitmap = broadcastFrame.asImageBitmap(),
                                contentDescription = "Teacher Broadcast Screen",
                                modifier = Modifier.fillMaxSize(),
                                contentScale = ContentScale.Fit
                            )
                        } else {
                            Text(
                                text = if (lastMessage.isNotEmpty()) lastMessage else "Waiting for Teacher Broadcast...",
                                color = Color.White,
                                fontSize = 14.sp,
                                modifier = Modifier.padding(12.dp)
                            )
                        }
                    }
                }
            }

            // M Designs Company Branding Card
            Card(
                modifier = Modifier.fillMaxWidth(),
                colors = CardDefaults.cardColors(containerColor = Color(0xFF0F172A)),
                shape = RoundedCornerShape(12.dp)
            ) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(12.dp),
                    horizontalAlignment = Alignment.CenterHorizontally
                ) {
                    Text(
                        text = "Developed & Powered by M Designs",
                        color = Color(0xFF94A3B8),
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Medium
                    )
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = "M Designs",
                        color = Color(0xFF38BDF8),
                        fontSize = 16.sp,
                        fontWeight = FontWeight.Bold
                    )
                    Spacer(modifier = Modifier.height(8.dp))
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        OutlinedButton(
                            onClick = {
                                try {
                                    val intent = Intent(Intent.ACTION_VIEW, Uri.parse("https://mdesignsrmd.com/"))
                                    context.startActivity(intent)
                                } catch (e: Exception) {
                                    android.util.Log.e("Dashboard", "Error opening website: ${e.message}")
                                }
                            },
                            colors = ButtonDefaults.outlinedButtonColors(contentColor = Color(0xFF38BDF8)),
                            border = ButtonDefaults.outlinedButtonBorder.copy(brush = androidx.compose.ui.graphics.SolidColor(Color(0xFF38BDF8))),
                            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp)
                        ) {
                            Text("🌐 mdesignsrmd.com", fontSize = 11.sp)
                        }

                        OutlinedButton(
                            onClick = {
                                try {
                                    val intent = Intent(Intent.ACTION_DIAL, Uri.parse("tel:+919994634644"))
                                    context.startActivity(intent)
                                } catch (e: Exception) {
                                    android.util.Log.e("Dashboard", "Error calling dialer: ${e.message}")
                                }
                            },
                            colors = ButtonDefaults.outlinedButtonColors(contentColor = Color(0xFF4ADE80)),
                            border = ButtonDefaults.outlinedButtonBorder.copy(brush = androidx.compose.ui.graphics.SolidColor(Color(0xFF4ADE80))),
                            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp)
                        ) {
                            Text("📞 (+91) 99946 34644", fontSize = 11.sp)
                        }
                    }
                }
            }
        }
    }

    // M Designs Info Dialog Modal
    if (showCompanyInfo) {
        AlertDialog(
            onDismissRequest = { showCompanyInfo = false },
            title = {
                Column {
                    Text("M Designs", fontWeight = FontWeight.Bold, color = Color(0xFF0284C7))
                    Text("Software & Tech Solutions", fontSize = 12.sp, color = Color.Gray)
                }
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("VisionDesk Student Client Edition is proudly developed and powered by M Designs.", fontSize = 14.sp)
                    Divider()
                    Text("🌐 Website: https://mdesignsrmd.com/", fontSize = 13.sp, fontWeight = FontWeight.Medium)
                    Text("📞 Contact: (+91) 99946 34644", fontSize = 13.sp, fontWeight = FontWeight.Medium)
                }
            },
            confirmButton = {
                Button(onClick = {
                    try {
                        val intent = Intent(Intent.ACTION_VIEW, Uri.parse("https://mdesignsrmd.com/"))
                        context.startActivity(intent)
                    } catch (_: Exception) {}
                }) {
                    Text("Visit Website 🌐")
                }
            },
            dismissButton = {
                TextButton(onClick = { showCompanyInfo = false }) {
                    Text("Close")
                }
            }
        )
    }

    // Full Screen Stream Overlay Dialog
    if (isFullScreen) {
        val context = LocalContext.current
        val activity = context as? Activity

        var scale by remember { mutableStateOf(1f) }
        var offsetX by remember { mutableStateOf(0f) }
        var offsetY by remember { mutableStateOf(0f) }

        androidx.compose.ui.window.Dialog(
            onDismissRequest = {
                activity?.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
                isFullScreen = false
            },
            properties = androidx.compose.ui.window.DialogProperties(
                usePlatformDefaultWidth = false,
                decorFitsSystemWindows = false
            )
        ) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .background(Color.Black),
                contentAlignment = Alignment.Center
            ) {
                if (broadcastFrame != null) {
                    Image(
                        bitmap = broadcastFrame.asImageBitmap(),
                        contentDescription = "Full Screen Broadcast Stream",
                        modifier = Modifier
                            .fillMaxSize()
                            .pointerInput(Unit) {
                                detectTransformGestures { _, pan, zoom, _ ->
                                    scale = (scale * zoom).coerceIn(1f, 6f)
                                    if (scale > 1f) {
                                        offsetX += pan.x
                                        offsetY += pan.y
                                    } else {
                                        offsetX = 0f
                                        offsetY = 0f
                                    }
                                }
                            }
                            .graphicsLayer(
                                scaleX = scale,
                                scaleY = scale,
                                translationX = offsetX,
                                translationY = offsetY
                            ),
                        contentScale = ContentScale.Fit
                    )
                } else {
                    Text(
                        text = if (lastMessage.isNotEmpty()) lastMessage else "Waiting for Teacher Broadcast...",
                        color = Color.White,
                        fontSize = 16.sp
                    )
                }

                // Floating Top Overlay Control Bar (Zoom Reset, Rotate, Exit)
                Row(
                    modifier = Modifier
                        .align(Alignment.TopEnd)
                        .padding(16.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    if (scale > 1f) {
                        Button(
                            onClick = {
                                scale = 1f
                                offsetX = 0f
                                offsetY = 0f
                            },
                            colors = ButtonDefaults.buttonColors(
                                containerColor = Color(0xCC333333),
                                contentColor = Color.White
                            )
                        ) {
                            Text("Reset Zoom 🔍", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                        }
                    }

                    Button(
                        onClick = {
                            if (activity != null) {
                                val currentOrient = activity.requestedOrientation
                                if (currentOrient == ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE) {
                                    activity.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
                                } else {
                                    activity.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE
                                }
                            }
                        },
                        colors = ButtonDefaults.buttonColors(
                            containerColor = Color(0xCC00ADB5),
                            contentColor = Color.White
                        )
                    ) {
                        Text("Rotate 🔄", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                    }

                    Button(
                        onClick = {
                            activity?.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
                            isFullScreen = false
                        },
                        colors = ButtonDefaults.buttonColors(
                            containerColor = Color(0xCCD32F2F),
                            contentColor = Color.White
                        )
                    ) {
                        Text("✕ Exit", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                    }
                }
            }
        }
    }
}
