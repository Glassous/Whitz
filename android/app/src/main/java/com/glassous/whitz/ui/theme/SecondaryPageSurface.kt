package com.glassous.whitz.ui.theme

import androidx.compose.animation.AnimatedVisibilityScope
import androidx.compose.animation.EnterExitState
import androidx.compose.animation.ExperimentalSharedTransitionApi
import androidx.compose.animation.SharedTransitionScope
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.graphics.RectangleShape
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.dp

/** 二级页面进入起始圆角半径（无共享来源回退时，从 Bento 卡片感展开至全屏）。 */
val SecondaryPageEnterCorner = 36.dp

/** 二级页面返回 / 预测性返回拖拽收折时的圆角半径（MD3E extraLargeIncreased）。 */
val SecondaryPageExitCorner = 32.dp

/** 二级页面预测性返回拖拽时的最大悬浮投影高度。 */
private val SecondaryPageExitElevation = 20.dp

/** 预测性返回拖拽阶段的最大缩小幅度（1.0 -> 0.85）。 */
private const val PredictiveBackMaxScaleDelta = 0.15f

/**
 * 预测性返回拖拽阶段的水平推移比例（相对屏幕宽度）。
 * 保持 0.065 < (1 - 0.85) / 2 = 0.075，确保缩小后的窗口始终完整落在屏幕内不裁边。
 */
private const val PredictiveBackHorizontalPushFraction = 0.065f

/**
 * 二级页面立体空间与共享元素容器：
 * - 正向进入与关闭：当绑定了 [origin] 时接入 [SharedTransitionScope.sharedBounds]，
 *   从入口卡片平滑展开至全屏，关闭时反向精准飞回原卡片；
 * - 预测性返回拖拽阶段（未松手，[predictiveProgress] 跟随手指 0f..1f）：
 *   不提前触发共享形变，仅执行「左右推 + 缩小 + 圆角 + 悬浮投影」，背后露出下层主页；
 * - 松手确认后：外层清空打开状态触发共享元素反向动画，同时 [predictiveProgress] 平滑衰减回 0f，
 *   实现「缩小偏移窗口 → 原入口卡片」起止零跳变的无缝衔接。
 */
@OptIn(ExperimentalSharedTransitionApi::class)
@Composable
fun AnimatedVisibilityScope.SecondaryPageSurface(
    origin: SecondarySharedOrigin? = null,
    hostLevel: Int = 0,
    predictiveProgress: () -> Float = { 0f },
    predictiveSwipeEdge: Int = 0,
    predictiveTouchYOffsetPx: () -> Float = { 0f },
    modifier: Modifier = Modifier,
    // 未贴顶的任务卡自行绘制透明头部，贴顶后沿用完整的页面投影、裁切和返回手势。
    floating: Boolean = false,
    content: @Composable () -> Unit
) {
    val sharedScope = LocalSharedTransitionScope.current
    val suppressedOriginState = LocalSuppressedReturnOriginState.current
    val suppressShared by remember(origin, suppressedOriginState) {
        derivedStateOf { origin != null && suppressedOriginState.value == origin }
    }

    val enterProgressState = if (origin == null) {
        transition.animateFloat(
            transitionSpec = {
                tween(AppMotion.SecondaryEnterMillis, easing = AppMotion.EmphasizedDecelerate)
            },
            label = "secondaryPageEnterCornerProgress"
        ) { state -> if (state == EnterExitState.PreEnter) 1f else 0f }
    } else {
        null
    }

    val exitProgressState = if (origin == null) {
        transition.animateFloat(
            transitionSpec = {
                tween(AppMotion.SecondaryExitMillis, easing = AppMotion.StandardEasing)
            },
            label = "secondaryPageExitProgress"
        ) { state -> if (state == EnterExitState.PostExit) 1f else 0f }
    } else {
        null
    }

    val density = LocalDensity.current
    val baseEnterCornerPx = with(density) { (origin?.cornerRadius ?: SecondaryPageEnterCorner).toPx() }
    val baseExitCornerPx = with(density) { (origin?.cornerRadius ?: SecondaryPageExitCorner).toPx() }
    val predictiveExitCornerPx = with(density) { SecondaryPageExitCorner.toPx() }
    val maxElevationPx = with(density) { SecondaryPageExitElevation.toPx() }
    val outlineStrokePx = with(density) { 1.dp.toPx() }
    val outlineColor = MaterialTheme.colorScheme.outlineVariant
    val pushDirection = if (predictiveSwipeEdge == 1) -1f else 1f
    val hasOrigin = origin != null && !suppressShared
    val zBase = hostLevel * SecondaryOverlayZStep

    val sharedContainerModifier = if (origin != null && sharedScope != null && !suppressShared) {
        with(sharedScope) {
            val overlayClip = remember(origin) { OverlayClip(RoundedCornerShape(origin.cornerRadius)) }
            val surfaceEnter = if (origin.scaleOriginContent) {
                fadeIn(animationSpec = AppMotion.sharedFadeInSpec)
            } else {
                fadeIn(animationSpec = tween(durationMillis = 120, easing = AppMotion.EmphasizedDecelerate))
            }
            val surfaceExit = if (origin.scaleOriginContent) {
                fadeOut(animationSpec = AppMotion.sharedFadeOutSpec)
            } else {
                fadeOut(animationSpec = tween(durationMillis = 140, easing = AppMotion.EmphasizedAccelerate))
            }
            Modifier.sharedBounds(
                sharedContentState = rememberSharedContentState(key = origin.containerKey),
                animatedVisibilityScope = this@SecondaryPageSurface,
                enter = surfaceEnter,
                exit = surfaceExit,
                boundsTransform = AppMotion.sharedBoundsTransform,
                resizeMode = SharedTransitionScope.ResizeMode.scaleToBounds(
                    contentScale = ContentScale.Crop,
                    alignment = Alignment.TopCenter
                ),
                clipInOverlayDuringTransition = overlayClip,
                zIndexInOverlay = zBase + 0.5f
            )
        }
    } else {
        Modifier
    }

    Box(
        modifier = modifier
            .fillMaxSize()
            .then(sharedContainerModifier)
            .graphicsLayer {
                val pred = predictiveProgress()
                val enterVal = enterProgressState?.value ?: 0f
                val exitVal = exitProgressState?.value ?: 0f
                val cornerPx = if (floating) 0f else if (hasOrigin) {
                    predictiveExitCornerPx * pred
                } else {
                    maxOf(
                        baseEnterCornerPx * enterVal,
                        baseExitCornerPx * exitVal,
                        predictiveExitCornerPx * pred
                    )
                }
                val predictiveScale = 1f - PredictiveBackMaxScaleDelta * pred
                scaleX = predictiveScale
                scaleY = predictiveScale
                translationX = size.width * PredictiveBackHorizontalPushFraction * pushDirection * pred
                translationY = predictiveTouchYOffsetPx()
                if (cornerPx > 0.5f) {
                    shape = RoundedCornerShape(cornerPx)
                    clip = true
                } else {
                    shape = RectangleShape
                    clip = false
                }
                shadowElevation = if (floating) 0f else maxElevationPx * maxOf(pred, if (hasOrigin) 0f else exitVal)
            }
            .background(if (floating) androidx.compose.ui.graphics.Color.Transparent else LocalWhitzColors.current.canvas)
            .drawWithContent {
                drawContent()
                val pred = predictiveProgress()
                val enterVal = enterProgressState?.value ?: 0f
                val exit = if (hasOrigin) 0f else (exitProgressState?.value ?: 0f)
                val outlineAlpha = (maxOf(pred, exit) * 0.45f).coerceIn(0f, 0.45f)
                if (!floating && outlineAlpha > 0.01f) {
                    val cornerPx = if (hasOrigin) {
                        predictiveExitCornerPx * pred
                    } else {
                        maxOf(
                            baseEnterCornerPx * enterVal,
                            baseExitCornerPx * exit,
                            predictiveExitCornerPx * pred
                        )
                    }
                    drawRoundRect(
                        color = outlineColor.copy(alpha = outlineAlpha),
                        cornerRadius = CornerRadius(cornerPx, cornerPx),
                        style = Stroke(width = outlineStrokePx)
                    )
                }
            }
    ) {
        CompositionLocalProvider(
            LocalSecondaryPageOrigin provides origin,
            LocalSecondaryAnimatedVisibilityScope provides this@SecondaryPageSurface,
            LocalSecondaryHostDepth provides hostLevel + 1
        ) {
            content()
        }
    }
}
