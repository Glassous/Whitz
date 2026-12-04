package com.glassous.whitz.ui.theme

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.glassous.whitz.R

/**
 * Web-aligned Whitz wordmark: tight "W" vector mark + "hitz" wordmark.
 */
@Composable
fun WhitzBrandMark(
    modifier: Modifier = Modifier,
    markHeight: Dp = 16.dp,
    markWidth: Dp = 24.dp,
    fontSize: TextUnit = 22.sp,
    tint: Color = LocalWhitzColors.current.fg,
) {
    Row(
        modifier = modifier,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(
            painter = painterResource(R.drawable.ic_whitz_logo_tight),
            contentDescription = "Whitz",
            tint = tint,
            modifier = Modifier
                .width(markWidth)
                .height(markHeight),
        )
        Spacer(modifier = Modifier.width(1.dp))
        Text(
            text = "hitz",
            color = tint,
            fontSize = fontSize,
            fontWeight = FontWeight.SemiBold,
            letterSpacing = (-0.5).sp,
            modifier = Modifier.offset(y = 0.5.dp),
        )
    }
}

/**
 * Standalone Whitz W glyph (64x64 viewport).
 */
@Composable
fun WhitzLogoMark(
    modifier: Modifier = Modifier,
    tint: Color = LocalWhitzColors.current.fg,
) {
    Icon(
        painter = painterResource(R.drawable.ic_whitz_logo),
        contentDescription = "Whitz",
        tint = tint,
        modifier = modifier,
    )
}

@Composable
fun ModelProviderIcon(
    iconName: String?,
    fallbackText: String,
    modifier: Modifier = Modifier,
    size: Dp = 18.dp,
) {
    val colors = LocalWhitzColors.current
    val key = iconName?.trim()?.lowercase()?.takeIf { it.isNotEmpty() }
        ?: inferModelIconKey(fallbackText)
    val resAndMono: Pair<Int, Boolean>? = when (key) {
        "chinatelecom" -> R.drawable.chinatelecom to false
        "claude" -> R.drawable.claude to false
        "deepseek" -> R.drawable.deepseek to false
        "doubao" -> R.drawable.doubao to false
        "gemini" -> R.drawable.gemini to false
        "grok" -> R.drawable.grok to true
        "huawei" -> R.drawable.huawei to false
        "hunyuan" -> R.drawable.hunyuan to false
        "kimi" -> R.drawable.kimi to false
        "ling" -> R.drawable.ling to false
        "longcat" -> R.drawable.longcat to false
        "meta" -> R.drawable.meta to false
        "minimax" -> R.drawable.minimax to false
        "mistral" -> R.drawable.mistral to false
        "openai" -> R.drawable.openai to true
        "qwen" -> R.drawable.qwen to false
        "stepfun" -> R.drawable.stepfun to true
        "upstage" -> R.drawable.upstage to false
        "wenxin" -> R.drawable.wenxin to false
        "xiaohongshu" -> R.drawable.xiaohongshu to false
        "xiaomi" -> R.drawable.xiaomi to false
        "zai" -> R.drawable.zai to true
        else -> null
    }
    if (resAndMono != null) {
        val (resId, isMono) = resAndMono
        Image(
            painter = painterResource(resId),
            contentDescription = null,
            colorFilter = if (isMono) ColorFilter.tint(LocalContentColor.current) else null,
            modifier = modifier.size(size),
        )
    } else {
        val initial = fallbackText.trim().firstOrNull()?.uppercaseChar()?.toString() ?: "M"
        Box(
            modifier = modifier
                .size(size)
                .clip(RoundedCornerShape(5.dp))
                .background(colors.surface)
                .border(0.5.dp, colors.line, RoundedCornerShape(5.dp)),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = initial,
                fontSize = 10.sp,
                fontWeight = FontWeight.SemiBold,
                color = colors.fgMuted,
            )
        }
    }
}

private fun inferModelIconKey(text: String): String? {
    val lower = text.lowercase()
    return when {
        "claude" in lower || "anthropic" in lower -> "claude"
        "deepseek" in lower -> "deepseek"
        "doubao" in lower || "bytedance" in lower -> "doubao"
        "gemini" in lower || "google" in lower -> "gemini"
        "grok" in lower || "xai" in lower -> "grok"
        "hunyuan" in lower || "tencent" in lower -> "hunyuan"
        "kimi" in lower || "moonshot" in lower -> "kimi"
        "llama" in lower || "meta" in lower -> "meta"
        "minimax" in lower -> "minimax"
        "mistral" in lower -> "mistral"
        "gpt" in lower || "openai" in lower || "o1" in lower || "o3" in lower || "o4" in lower -> "openai"
        "qwen" in lower || "alibaba" in lower -> "qwen"
        "step" in lower -> "stepfun"
        "xiaomi" in lower || "mimo" in lower -> "xiaomi"
        "glm" in lower || "zhipu" in lower || "zai" in lower -> "zai"
        "chinatelecom" in lower || "telecom" in lower || "电信" in lower -> "chinatelecom"
        "huawei" in lower || "华为" in lower -> "huawei"
        "longcat" in lower || "long cat" in lower || "美团" in lower -> "longcat"
        "upstage" in lower || "solar" in lower -> "upstage"
        "wenxin" in lower || "ernie" in lower || "文心" in lower ||
            "baidu" in lower || "百度" in lower -> "wenxin"
        "xiaohongshu" in lower || "rednote" in lower || "小红书" in lower -> "xiaohongshu"
        "inclusion" in lower || "蚂蚁" in lower || "ling" in lower -> "ling"
        else -> null
    }
}
