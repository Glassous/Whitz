package com.glassous.whitz.feature.settings

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Matrix
import android.net.Uri
import android.util.Base64
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathFillType
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.glassous.whitz.ui.theme.LocalWhitzColors
import com.glassous.whitz.ui.theme.WhitzLoadingIndicator
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import kotlin.math.max

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
fun AvatarCropDialog(
    imageUri: Uri,
    title: String = "裁剪头像",
    onConfirm: (dataUrl: String) -> Unit,
    onDismiss: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val context = LocalContext.current
    var bitmap by remember(imageUri) { mutableStateOf<Bitmap?>(null) }
    var loadError by remember(imageUri) { mutableStateOf<String?>(null) }
    var scale by remember(imageUri) { mutableFloatStateOf(1f) }
    var offset by remember(imageUri) { mutableStateOf(Offset.Zero) }
    var boxSize by remember { mutableStateOf(IntSize.Zero) }
    var encoding by remember { mutableStateOf(false) }

    LaunchedEffect(imageUri) {
        loadError = null
        bitmap = withContext(Dispatchers.IO) {
            try {
                context.contentResolver.openInputStream(imageUri)?.use { stream ->
                    BitmapFactory.decodeStream(stream)
                }
            } catch (t: Throwable) {
                loadError = t.message ?: "无法读取图片"
                null
            }
        }
    }

    AlertDialog(
        onDismissRequest = { if (!encoding) onDismiss() },
        containerColor = colors.canvas,
        title = { Text(title, fontWeight = FontWeight.SemiBold, color = colors.fg) },
        text = {
            Column(
                modifier = Modifier.fillMaxWidth(),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                val bmp = bitmap
                if (bmp == null) {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .aspectRatio(1f),
                        contentAlignment = Alignment.Center,
                    ) {
                        if (!loadError.isNullOrBlank()) {
                            Text(loadError!!, color = colors.danger, fontSize = 13.sp)
                        } else {
                            WhitzLoadingIndicator()
                        }
                    }
                } else {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .aspectRatio(1f)
                            .clip(RoundedCornerShape(14.dp))
                            .background(Color.Black.copy(alpha = 0.85f))
                            .onSizeChanged { boxSize = it }
                            .pointerInput(bmp) {
                                detectTransformGestures { _, pan, zoom, _ ->
                                    val nextScale = (scale * zoom).coerceIn(1f, 4f)
                                    scale = nextScale
                                    val maxOffset = boxSize.width * (nextScale - 1f) * 0.6f
                                    offset = Offset(
                                        x = (offset.x + pan.x).coerceIn(-maxOffset, maxOffset),
                                        y = (offset.y + pan.y).coerceIn(-maxOffset, maxOffset),
                                    )
                                }
                            },
                        contentAlignment = Alignment.Center,
                    ) {
                        androidx.compose.foundation.Image(
                            bitmap = bmp.asImageBitmap(),
                            contentDescription = null,
                            contentScale = ContentScale.Crop,
                            modifier = Modifier
                                .fillMaxSize()
                                .graphicsLayer(
                                    scaleX = scale,
                                    scaleY = scale,
                                    translationX = offset.x,
                                    translationY = offset.y,
                                ),
                        )
                        Canvas(modifier = Modifier.fillMaxSize()) {
                            val radius = size.minDimension * 0.44f
                            val center = Offset(size.width / 2f, size.height / 2f)
                            val path = Path().apply {
                                fillType = PathFillType.EvenOdd
                                addRect(androidx.compose.ui.geometry.Rect(0f, 0f, size.width, size.height))
                                addOval(
                                    androidx.compose.ui.geometry.Rect(
                                        center.x - radius,
                                        center.y - radius,
                                        center.x + radius,
                                        center.y + radius,
                                    ),
                                )
                            }
                            drawPath(path, Color.Black.copy(alpha = 0.48f))
                            drawCircle(
                                color = Color.White.copy(alpha = 0.85f),
                                radius = radius,
                                center = center,
                                style = Stroke(width = 2.dp.toPx()),
                            )
                        }
                    }
                    Spacer(modifier = Modifier.height(10.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Text("缩放", fontSize = 12.sp, color = colors.fgMuted)
                        Slider(
                            value = scale,
                            onValueChange = { scale = it },
                            valueRange = 1f..4f,
                            modifier = Modifier.weight(1f),
                        )
                    }
                }
            }
        },
        dismissButton = {
            TextButton(enabled = !encoding, onClick = onDismiss) { Text("取消") }
        },
        confirmButton = {
            Button(
                enabled = bitmap != null && !encoding,
                shapes = ButtonDefaults.shapesFor(36.dp),
                onClick = {
                    val bmp = bitmap ?: return@Button
                    encoding = true
                    val out = renderCroppedAvatarDataUrl(
                        src = bmp,
                        viewportPx = max(boxSize.width, 1),
                        scale = scale,
                        offset = offset,
                    )
                    encoding = false
                    onConfirm(out)
                },
            ) {
                Text(if (encoding) "处理中..." else "确认使用")
            }
        },
    )
}

private fun renderCroppedAvatarDataUrl(
    src: Bitmap,
    viewportPx: Int,
    scale: Float,
    offset: Offset,
): String {
    val targetSize = 512
    val out = Bitmap.createBitmap(targetSize, targetSize, Bitmap.Config.ARGB_8888)
    val canvas = Canvas(out)
    val baseScale = max(
        targetSize.toFloat() / src.width.toFloat(),
        targetSize.toFloat() / src.height.toFloat(),
    )
    val totalScale = baseScale * scale
    val factor = targetSize.toFloat() / viewportPx.toFloat()
    val matrix = Matrix().apply {
        postTranslate(-src.width / 2f, -src.height / 2f)
        postScale(totalScale, totalScale)
        postTranslate(
            targetSize / 2f + offset.x * factor,
            targetSize / 2f + offset.y * factor,
        )
    }
    canvas.drawBitmap(src, matrix, null)
    val baos = ByteArrayOutputStream()
    out.compress(Bitmap.CompressFormat.JPEG, 88, baos)
    val b64 = Base64.encodeToString(baos.toByteArray(), Base64.NO_WRAP)
    return "data:image/jpeg;base64,$b64"
}
