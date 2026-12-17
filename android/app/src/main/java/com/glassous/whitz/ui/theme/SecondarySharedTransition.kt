package com.glassous.whitz.ui.theme

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibilityScope
import androidx.compose.animation.EnterTransition
import androidx.compose.animation.ExitTransition
import androidx.compose.animation.ExperimentalSharedTransitionApi
import androidx.compose.animation.SharedTransitionScope
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.layout.Box
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Stable
import androidx.compose.runtime.State
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

/**
 * 次级页面共享元素来源标识：每个可展开为次级页面的入口卡片 / 列表行 / 按钮对应独立枚举项。
 *
 * @param containerKey 容器共享键（卡片/按钮 ↔ 次级页面 [SecondaryPageSurface]）
 * @param titleKey 标题共享键（卡片标题 ↔ [WhitzCollapsibleTopBarLayout] 标题）；为 null 表示仅共享容器
 * @param cornerRadius 入口容器的原始圆角半径，供共享裁剪参考
 */
enum class SecondarySharedOrigin(
    val containerKey: String,
    val titleKey: String?,
    val cornerRadius: Dp,
    val scaleOriginContent: Boolean = true
) {
    // 手机抽屉和宽屏常驻侧栏的一级入口
    SIDEBAR_POSTS("card_sidebar_posts", "title_sidebar_posts", 12.dp),
    SIDEBAR_LIBRARY("card_sidebar_library", "title_sidebar_library", 12.dp),
    SIDEBAR_SCHEDULES("card_sidebar_schedules", "title_sidebar_schedules", 12.dp),
    SIDEBAR_SETTINGS("card_sidebar_settings", null, 14.dp),

    // 设置主页入口卡片（12 项 + 顶部资料/助手大卡）
    SETTINGS_PROFILE("card_settings_profile", null, 18.dp),
    SETTINGS_PROFILE_ROW("card_settings_profile_row", "title_settings_profile_row", 14.dp),
    SETTINGS_PASSWORD("card_settings_password", "title_settings_password", 14.dp),
    SETTINGS_ASSISTANT("card_settings_assistant", null, 18.dp),
    SETTINGS_LIBRARY("card_settings_library", "title_settings_library", 14.dp),
    SETTINGS_MEMORY("card_settings_memory", "title_settings_memory", 14.dp),
    SETTINGS_SKILLS("card_settings_skills", "title_settings_skills", 14.dp),
    SETTINGS_MODELS("card_settings_models", "title_settings_models", 14.dp),
    SETTINGS_MEMBERSHIP("card_settings_membership", "title_settings_membership", 14.dp),
    SETTINGS_MCP("card_settings_mcp", "title_settings_mcp", 14.dp),
    SETTINGS_PROACTIVE("card_settings_proactive", "title_settings_proactive", 14.dp),
    SETTINGS_PERSONA("card_settings_persona", "title_settings_persona", 14.dp),
    SETTINGS_DEVICES("card_settings_devices", "title_settings_devices", 14.dp),
    SETTINGS_FEEDBACK("card_settings_feedback", "title_settings_feedback", 14.dp),
    SETTINGS_ONE_HANDED("card_settings_one_handed", "title_settings_one_handed", 14.dp),

    // 三级 / 四级页面入口
    PROFILE_PASSWORD("card_profile_password", "title_profile_password", 16.dp),
    MEMORY_ADD("card_memory_add", null, 20.dp, scaleOriginContent = false),
    SKILLS_CREATE("card_skills_create", "title_skills_create", 16.dp),
    SKILLS_GITHUB("card_skills_github", "title_skills_github", 16.dp),
    MODELS_MEMBERSHIP("card_models_membership", "title_models_membership", 14.dp),
    PERSONA_ASSISTANT("card_persona_assistant", null, 16.dp),
    POSTS_COMPOSE("card_posts_compose", null, 20.dp, scaleOriginContent = false),
    POSTS_GUIDE("card_posts_guide", null, 20.dp, scaleOriginContent = false),
    POSTS_GUIDE_MEMORY("card_posts_guide_memory", "title_posts_guide_memory", 14.dp),
    SCHEDULES_ADD("card_schedules_add", null, 20.dp, scaleOriginContent = false),
}

internal val SecondarySharedOrigin.isSidebar: Boolean
    get() = when (this) {
        SecondarySharedOrigin.SIDEBAR_SETTINGS, SecondarySharedOrigin.SIDEBAR_LIBRARY,
        SecondarySharedOrigin.SIDEBAR_SCHEDULES, SecondarySharedOrigin.SIDEBAR_POSTS -> true
        else -> false
    }

/** 顶层 [androidx.compose.animation.SharedTransitionLayout] 提供的共享作用域。 */
@OptIn(ExperimentalSharedTransitionApi::class)
val LocalSharedTransitionScope = compositionLocalOf<SharedTransitionScope?> { null }

/**
 * 以稳定 State 暴露当前次级页面栈中所有已打开页面的共享来源集合，供 [SharedCardOriginContainer]
 * 配合 `derivedStateOf` 做按源精准订阅：
 * - 打开/关闭某一个二级或更深层级页面时，仅对应那 1 个入口卡片重组，其余常驻卡片 0 重组；
 * - 深层页面压栈/出栈期间，下层对应页面的来源始终保留在集合中，避免误翻回可见并触发幽灵转场。
 */
val LocalSecondaryActiveOriginsState = staticCompositionLocalOf<State<Set<SecondarySharedOrigin>>> {
    mutableStateOf(emptySet())
}

/**
 * 当前次级页面实例自身绑定的共享来源：
 * 在关闭退出动画期间 [LocalSecondaryActiveOriginsState] 已移除该来源以触发入口卡片回显，
 * 而次级页面内部（如 [WhitzCollapsibleTopBarLayout]）仍需读取自身来源以完成反向共享收折。
 */
val LocalSecondaryPageOrigin = compositionLocalOf<SecondarySharedOrigin?> { null }

/** 当前次级页面转场对应的 [AnimatedVisibilityScope]，供 [WhitzCollapsibleTopBarLayout] 自动接入标题共享。 */
val LocalSecondaryAnimatedVisibilityScope = compositionLocalOf<AnimatedVisibilityScope?> { null }

/**
 * 返回收尾阶段因下层开始滑动而主动脱离 `sharedBounds` 接管的单个来源：
 * 仅当 `value == origin` 时，该入口卡片与对应退场页脱离共享边界，绝不影响其余卡片的坐标缓存。
 */
val LocalSuppressedReturnOriginState = staticCompositionLocalOf<State<SecondarySharedOrigin?>> {
    mutableStateOf(null)
}

/**
 * 当前组合子树所在的次级宿主层级深度：
 * - `0`：主页（一级页）内的入口卡片；
 * - `1+`：二级/三级页内的入口卡片（打开更深层级页面）；
 * 用于按层级递增 `zIndexInOverlay`，防止多层连续转场时高一层级元素被低一层级不透明背景遮挡。
 */
val LocalSecondaryHostDepth = compositionLocalOf { 0 }

/** 单个宿主层级在 `SharedTransitionLayout` 叠加层中占用的 zIndex 步长。 */
internal const val SecondaryOverlayZStep = 10f

/**
 * 次级页面内部打开下级页面的能力。
 *
 * 由宿主（`WhitzMainWithSecondaryHost`）提供：
 * - [push] 压栈，返回时回到当前页；
 * - [replace] 替换栈顶（同层级互跳）；
 * - [pop] 关闭栈顶。
 */
@Stable
class SecondaryPageNavigator(
    val push: (route: String, origin: SecondarySharedOrigin?) -> Unit,
    val replace: (route: String, origin: SecondarySharedOrigin?) -> Unit,
    val pop: () -> Unit
)

val LocalSecondaryPageNavigator = compositionLocalOf<SecondaryPageNavigator?> { null }

/**
 * 入口卡片 / 行 / 按钮的共享元素包装容器：
 * - 未打开时（`origin !in activeOrigins`）：渲染真实内容并挂载容器与标题的 `sharedBounds`；
 * - 已打开时（`origin in activeOrigins`）：在原位渲染等尺寸透明占位，避免列表重排抖动，
 *   并在预测性返回拖拽时于下层自然露出对应卡槽；松手关闭时与次级页面无缝配对飞回。
 */
@OptIn(ExperimentalSharedTransitionApi::class)
@Composable
fun SharedCardOriginContainer(
    origin: SecondarySharedOrigin,
    shape: Shape,
    modifier: Modifier = Modifier,
    content: @Composable (titleModifier: Modifier) -> Unit
) {
    val sharedScope = LocalSharedTransitionScope.current
    val activeOriginsState = LocalSecondaryActiveOriginsState.current
    val suppressedReturnOriginState = LocalSuppressedReturnOriginState.current
    val hostDepth = LocalSecondaryHostDepth.current

    if (sharedScope == null) {
        Box(modifier = modifier) {
            content(Modifier)
        }
        return
    }

    val isOpened by remember(origin, activeOriginsState) {
        derivedStateOf { origin in activeOriginsState.value }
    }
    val suppressShared by remember(origin, suppressedReturnOriginState) {
        derivedStateOf { suppressedReturnOriginState.value == origin }
    }
    val zBase = hostDepth * SecondaryOverlayZStep

    AnimatedContent(
        targetState = isOpened,
        transitionSpec = { EnterTransition.None togetherWith ExitTransition.None },
        modifier = modifier,
        label = "sharedCardOrigin_${origin.name}"
    ) { opened ->
        if (opened) {
            Box(modifier = Modifier.alpha(0f)) {
                content(Modifier)
            }
        } else {
            with(sharedScope) {
                val overlayClip = remember(shape) { OverlayClip(shape) }
                val containerModifier = if (suppressShared) {
                    Modifier
                } else if (!origin.scaleOriginContent) {
                    Modifier.sharedBounds(
                        sharedContentState = rememberSharedContentState(key = origin.containerKey),
                        animatedVisibilityScope = this@AnimatedContent,
                        enter = fadeIn(
                            animationSpec = tween(
                                durationMillis = 140,
                                delayMillis = 80,
                                easing = AppMotion.EmphasizedDecelerate
                            )
                        ),
                        exit = fadeOut(
                            animationSpec = tween(
                                durationMillis = 70,
                                easing = AppMotion.EmphasizedAccelerate
                            )
                        ),
                        boundsTransform = AppMotion.sharedBoundsTransform,
                        resizeMode = SharedTransitionScope.ResizeMode.scaleToBounds(
                            contentScale = ContentScale.None,
                            alignment = Alignment.Center
                        ),
                        clipInOverlayDuringTransition = overlayClip,
                        zIndexInOverlay = zBase
                    )
                } else {
                    Modifier.sharedBounds(
                        sharedContentState = rememberSharedContentState(key = origin.containerKey),
                        animatedVisibilityScope = this@AnimatedContent,
                        enter = fadeIn(animationSpec = AppMotion.sharedFadeInSpec),
                        exit = fadeOut(animationSpec = AppMotion.sharedFadeOutSpec),
                        boundsTransform = AppMotion.sharedBoundsTransform,
                        resizeMode = SharedTransitionScope.ResizeMode.scaleToBounds(
                            contentScale = ContentScale.Fit,
                            alignment = Alignment.TopStart
                        ),
                        clipInOverlayDuringTransition = overlayClip,
                        zIndexInOverlay = zBase
                    )
                }
                val titleModifier = if (!suppressShared && origin.titleKey != null) {
                    Modifier.sharedBounds(
                        sharedContentState = rememberSharedContentState(key = origin.titleKey),
                        animatedVisibilityScope = this@AnimatedContent,
                        enter = fadeIn(animationSpec = AppMotion.sharedFadeInSpec),
                        exit = fadeOut(animationSpec = AppMotion.sharedFadeOutSpec),
                        boundsTransform = AppMotion.sharedBoundsTransform,
                        resizeMode = SharedTransitionScope.ResizeMode.scaleToBounds(
                            contentScale = ContentScale.Fit,
                            alignment = Alignment.CenterStart
                        ),
                        zIndexInOverlay = zBase + 1f
                    )
                } else {
                    Modifier
                }

                Box(modifier = containerModifier) {
                    content(titleModifier)
                }
            }
        }
    }
}
