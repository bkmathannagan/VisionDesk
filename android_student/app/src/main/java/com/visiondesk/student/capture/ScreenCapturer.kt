package com.visiondesk.student.capture

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.util.Log
import java.io.ByteArrayOutputStream

class ScreenCapturer(private val context: Context) {
    companion object {
        private const val TAG = "ScreenCapturer"
    }

    private var mediaProjection: MediaProjection? = null
    private var virtualDisplay: VirtualDisplay? = null
    private var imageReader: ImageReader? = null
    @Volatile
    private var lastJpegBytes: ByteArray? = null

    fun setMediaProjection(projection: MediaProjection?) {
        this.mediaProjection = projection
    }

    fun captureFrameJpeg(width: Int = 320, height: Int = 240, quality: Int = 50): ByteArray? {
        val mp = mediaProjection
        if (mp != null) {
            if (imageReader == null) {
                try {
                    imageReader = ImageReader.newInstance(width, height, PixelFormat.RGBA_8888, 2)
                    virtualDisplay = mp.createVirtualDisplay(
                        "VisionDeskStudentCapture",
                        width, height, 160,
                        DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
                        imageReader?.surface,
                        null, Handler(Looper.getMainLooper())
                    )

                    imageReader?.setOnImageAvailableListener({ reader ->
                        val image = reader.acquireLatestImage() ?: return@setOnImageAvailableListener
                        try {
                            val planes = image.planes
                            val buffer = planes[0].buffer
                            val pixelStride = planes[0].pixelStride
                            val rowStride = planes[0].rowStride
                            val rowPadding = rowStride - pixelStride * width

                            val bitmap = Bitmap.createBitmap(
                                width + rowPadding / pixelStride, height, Bitmap.Config.ARGB_8888
                            )
                            bitmap.copyPixelsFromBuffer(buffer)

                            val croppedBitmap = Bitmap.createBitmap(bitmap, 0, 0, width, height)
                            val stream = ByteArrayOutputStream()
                            croppedBitmap.compress(Bitmap.CompressFormat.JPEG, quality, stream)
                            lastJpegBytes = stream.toByteArray()

                            bitmap.recycle()
                            croppedBitmap.recycle()
                        } catch (e: Exception) {
                            Log.e(TAG, "Error acquiring image frame: ${e.message}")
                        } finally {
                            image.close()
                        }
                    }, Handler(Looper.getMainLooper()))
                } catch (e: Exception) {
                    Log.e(TAG, "Error setting up VirtualDisplay: ${e.message}")
                }
            }
            if (lastJpegBytes != null) {
                return lastJpegBytes
            }
        }

        // Fallback status canvas bitmap if MediaProjection is not active yet
        return generateFallbackCanvasJpeg(width, height, quality)
    }

    private fun generateFallbackCanvasJpeg(width: Int, height: Int, quality: Int): ByteArray {
        val bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(bitmap)

        // Dark background
        canvas.drawColor(Color.parseColor("#1A1A2E"))

        val paint = Paint().apply {
            color = Color.parseColor("#00ADB5")
            textSize = 18f
            isAntiAlias = true
            textAlign = Paint.Align.CENTER
        }

        canvas.drawText("VisionDesk Android", width / 2f, height / 2f - 15, paint)

        val subPaint = Paint().apply {
            color = Color.WHITE
            textSize = 14f
            isAntiAlias = true
            textAlign = Paint.Align.CENTER
        }

        canvas.drawText("Device: " + Build.MODEL, width / 2f, height / 2f + 15, subPaint)
        canvas.drawText("Status: Active & Connected", width / 2f, height / 2f + 38, subPaint)

        val stream = ByteArrayOutputStream()
        bitmap.compress(Bitmap.CompressFormat.JPEG, quality, stream)
        val jpegBytes = stream.toByteArray()
        bitmap.recycle()
        return jpegBytes
    }

    fun stop() {
        try {
            virtualDisplay?.release()
            virtualDisplay = null
            imageReader?.close()
            imageReader = null
        } catch (e: Exception) {
            Log.e(TAG, "Error stopping capturer: ${e.message}")
        }
    }
}
