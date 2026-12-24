package com.glassous.whitz.feature.chat

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.glassous.whitz.core.model.ConversationFile
import com.glassous.whitz.core.model.GeneratedImageItem
import com.glassous.whitz.core.model.ProactiveCardMeta
import com.glassous.whitz.ui.theme.LocalWhitzColors

private data class EggPalette(
    val border: Color,
    val container: Color,
    val badgeBg: Color,
    val badgeFg: Color,
)

private fun resolveEggPalette(theme: String?, isDark: Boolean): EggPalette {
    return when (theme) {
        "spring_red" -> if (isDark) {
            EggPalette(Color(0x66F43F5E), Color(0xFF2B181E), Color(0x33FB7185), Color(0xFFFECDD3))
        } else {
            EggPalette(Color(0x99FDA4AF), Color(0xFFFFF1F2), Color(0x1FE11D48), Color(0xFFBE123C))
        }
        "lantern_gold", "mid_autumn_amber", "new_year_champagne" -> if (isDark) {
            EggPalette(Color(0x66F59E0B), Color(0xFF282012), Color(0x33FBBF24), Color(0xFFFDE68A))
        } else {
            EggPalette(Color(0x99FCD34D), Color(0xFFFFFBEB), Color(0x24D97706), Color(0xFF92400E))
        }
        "christmas_eve_pine" -> if (isDark) {
            EggPalette(Color(0x6610B981), Color(0xFF13251F), Color(0x3334D399), Color(0xFFA7F3D0))
        } else {
            EggPalette(Color(0x996EE7B7), Color(0xFFECFDF5), Color(0x1F059669), Color(0xFF065F46))
        }
        "birthday_rose" -> if (isDark) {
            EggPalette(Color(0x66EC4899), Color(0xFF2A1723), Color(0x33F472B6), Color(0xFFFBCFE8))
        } else {
            EggPalette(Color(0x99F9A8D4), Color(0xFFFDF2F8), Color(0x1FDB2777), Color(0xFF9D174D))
        }
        "anniversary_violet" -> if (isDark) {
            EggPalette(Color(0x668B5CF6), Color(0xFF1E1930), Color(0x33A78BFA), Color(0xFFDDD6FE))
        } else {
            EggPalette(Color(0x99C4B5FD), Color(0xFFF5F3FF), Color(0x1F7C3AED), Color(0xFF5B21B6))
        }
        else -> if (isDark) {
            EggPalette(Color(0x6660A5FA), Color(0xFF182230), Color(0x3360A5FA), Color(0xFFBFDBFE))
        } else {
            EggPalette(Color(0x8893C5FD), Color(0xFFEFF6FF), Color(0x1F2563EB), Color(0xFF1D4ED8))
        }
    }
}

private fun proactiveCategoryLabel(key: String?): String = when (key) {
    "festival" -> "节日祝福"
    "milestone" -> "生日与周年"
    "campaign" -> "特别活动"
    "reactivation" -> "久别问候"
    "checkin" -> "日常问候"
    else -> "专属彩蛋"
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ProactiveEggCard(
    card: ProactiveCardMeta,
    content: String,
    generatedImages: List<GeneratedImageItem>,
    convFiles: List<ConversationFile>,
    onOpenLightbox: (ConversationFile, List<ConversationFile>?) -> Unit,
    onDownloadFile: ((ConversationFile) -> Unit)?,
    onOptOut: ((String) -> Unit)? = null,
) {
    val colors = LocalWhitzColors.current
    val isDark = colors.canvas.red < 0.3f && colors.canvas.green < 0.3f && colors.canvas.blue < 0.3f
    val palette = remember(card.theme, isDark) { resolveEggPalette(card.theme, isDark) }
    var optedOut by remember(card.eventId) { mutableStateOf(false) }

    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .widthIn(max = 460.dp),
        shape = RoundedCornerShape(22.dp),
        color = palette.container,
        border = BorderStroke(1.dp, palette.border),
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Surface(shape = RoundedCornerShape(999.dp), color = palette.badgeBg) {
                    Text(
                        text = "${card.emoji ?: "✨"} ${card.badgeText ?: proactiveCategoryLabel(card.category)}",
                        fontSize = 11.5.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = palette.badgeFg,
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 3.dp),
                    )
                }
                if (card.avatarBlended) {
                    Surface(
                        shape = RoundedCornerShape(999.dp),
                        color = colors.canvas.copy(alpha = 0.72f),
                        border = BorderStroke(0.5.dp, colors.line),
                    ) {
                        Text(
                            text = "头像融合定制",
                            fontSize = 10.5.sp,
                            color = colors.fgMuted,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                        )
                    }
                }
                if (card.isTest) {
                    Surface(
                        shape = RoundedCornerShape(999.dp),
                        color = colors.canvas.copy(alpha = 0.72f),
                    ) {
                        Text(
                            text = "测试预览",
                            fontSize = 10.5.sp,
                            color = colors.fgFaint,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                        )
                    }
                }
            }

            if (!card.title.isNullOrBlank()) {
                Spacer(modifier = Modifier.height(8.dp))
                Text(
                    text = card.title,
                    fontSize = 16.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = colors.fg,
                )
            }

            Spacer(modifier = Modifier.height(6.dp))
            MarkdownText(
                markdown = content,
                isStreaming = false,
                modifier = Modifier.fillMaxWidth(),
            )

            if (generatedImages.isNotEmpty()) {
                Spacer(modifier = Modifier.height(10.dp))
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    generatedImages.forEach { img ->
                        val resolvedConvFile = img.fileId?.let { fid ->
                            convFiles.firstOrNull { it.id == fid } ?: ConversationFile(
                                id = fid,
                                filename = img.filename ?: "generated.png",
                                ext = img.ext ?: ".png",
                                mimeType = img.mimeType ?: "image/png",
                                category = "image",
                                sizeBytes = img.sizeBytes ?: 0L,
                                source = "assistant",
                                previewUrl = img.previewUrl,
                                thumbUrl = img.thumbUrl,
                                previewExpiresAt = img.previewExpiresAt,
                            )
                        }
                        GeneratedImageBox(
                            item = img,
                            convFile = resolvedConvFile,
                            onPreview = { f -> onOpenLightbox(f, listOf(f)) },
                            onDownload = onDownloadFile,
                        )
                    }
                }
            }

            val evId = card.eventId
            if (!evId.isNullOrBlank() && !card.isTest && onOptOut != null) {
                Spacer(modifier = Modifier.height(10.dp))
                HorizontalDivider(color = colors.line.copy(alpha = 0.55f))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.End,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    if (optedOut) {
                        Text(
                            text = "已关闭「${proactiveCategoryLabel(card.category)}」",
                            fontSize = 11.5.sp,
                            color = colors.fgMuted,
                            modifier = Modifier.padding(top = 6.dp),
                        )
                    } else {
                        TextButton(
                            onClick = {
                                optedOut = true
                                onOptOut(evId)
                            },
                        ) {
                            Text("不再接收此类祝福", fontSize = 11.5.sp, color = colors.fgFaint)
                        }
                    }
                }
            }
        }
    }
}
