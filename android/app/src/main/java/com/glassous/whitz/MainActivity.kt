package com.glassous.whitz

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.PredictiveBackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.EnterTransition
import androidx.compose.animation.ExitTransition
import androidx.compose.animation.ExperimentalSharedTransitionApi
import androidx.compose.animation.SharedTransitionLayout
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.tween
import androidx.compose.animation.core.updateTransition
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.animation.slideIn
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.graphics.Color as ComposeColor
import androidx.compose.ui.graphics.TransformOrigin
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import com.glassous.whitz.feature.auth.AuthViewModel
import com.glassous.whitz.feature.auth.ForgotPasswordScreen
import com.glassous.whitz.feature.auth.LoginScreen
import com.glassous.whitz.feature.auth.RegisterScreen
import com.glassous.whitz.feature.chat.ChatScreen
import com.glassous.whitz.feature.chat.ChatViewModel
import com.glassous.whitz.feature.chat.LibraryScreen
import com.glassous.whitz.feature.chat.TaskDetailScreen
import com.glassous.whitz.feature.posts.PostComposeScreen
import com.glassous.whitz.feature.posts.PostsGuideScreen
import com.glassous.whitz.feature.posts.PostsScreen
import com.glassous.whitz.feature.schedules.ScheduleEditorScreen
import com.glassous.whitz.feature.schedules.SchedulesScreen
import com.glassous.whitz.feature.settings.AddMemoryScreen
import com.glassous.whitz.feature.settings.AssistantSettingsScreen
import com.glassous.whitz.feature.settings.CreateSkillScreen
import com.glassous.whitz.feature.settings.DevicesSettingsScreen
import com.glassous.whitz.feature.settings.FeedbackSettingsScreen
import com.glassous.whitz.feature.settings.GithubSkillInstallScreen
import com.glassous.whitz.feature.settings.LibrarySettingsScreen
import com.glassous.whitz.feature.settings.McpServersSettingsScreen
import com.glassous.whitz.feature.settings.ProactiveSettingsScreen
import com.glassous.whitz.feature.settings.MembershipSettingsScreen
import com.glassous.whitz.feature.settings.MemorySettingsScreen
import com.glassous.whitz.feature.settings.ModelSelectionSettingsScreen
import com.glassous.whitz.feature.settings.OneHandedSettingsScreen
import com.glassous.whitz.feature.settings.PasswordSettingsScreen
import com.glassous.whitz.feature.settings.PersonaSettingsScreen
import com.glassous.whitz.feature.settings.ProfileSettingsScreen
import com.glassous.whitz.feature.settings.SettingsHomeScreen
import com.glassous.whitz.feature.settings.SettingsRoutes
import com.glassous.whitz.feature.settings.SettingsViewModel
import com.glassous.whitz.feature.settings.SkillsSettingsScreen
import com.glassous.whitz.ui.theme.AppMotion
import com.glassous.whitz.ui.theme.FloatingBottomSheetHost
import com.glassous.whitz.ui.theme.LocalFloatingBottomSheetHost
import com.glassous.whitz.ui.theme.LocalSecondaryActiveOriginsState
import com.glassous.whitz.ui.theme.rememberFloatingBottomSheetHostState
import com.glassous.whitz.ui.theme.LocalSecondaryHostDepth
import com.glassous.whitz.ui.theme.LocalSecondaryPageNavigator
import com.glassous.whitz.ui.theme.LocalSharedTransitionScope
import com.glassous.whitz.ui.theme.LocalSuppressedReturnOriginState
import com.glassous.whitz.ui.theme.SecondaryPageNavigator
import com.glassous.whitz.ui.theme.SecondaryPageSurface
import com.glassous.whitz.ui.theme.SecondarySharedOrigin
import com.glassous.whitz.ui.theme.isSidebar
import com.glassous.whitz.ui.theme.WhitzTheme
import com.glassous.whitz.ui.theme.isWhitzDarkTheme
import kotlin.coroutines.cancellation.CancellationException
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private lateinit var appContainer: AppContainer

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        window.isNavigationBarContrastEnforced = false
        val container = (application as WhitzApplication).container
        appContainer = container

        setContent {
            val themePref by container.themePreference.collectAsState()
            val oneHandedConfig by container.oneHandedConfig.collectAsState()
            val dark = isWhitzDarkTheme(themePref)

            SideEffect {
                val barStyle = if (dark) {
                    SystemBarStyle.dark(Color.TRANSPARENT)
                } else {
                    SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT)
                }
                enableEdgeToEdge(
                    statusBarStyle = barStyle,
                    navigationBarStyle = barStyle,
                )
                window.isNavigationBarContrastEnforced = false
            }

            WhitzTheme(
                preference = themePref,
                oneHandedConfig = oneHandedConfig,
            ) {
                WhitzRoot(container = container)
            }
        }
    }

    override fun onStart() {
        super.onStart()
        if (::appContainer.isInitialized) {
            appContainer.authManager.refreshIfNeededOnForeground()
        }
    }
}

private class ContainerVmFactory(
    private val container: AppContainer,
) : ViewModelProvider.Factory {
    @Suppress("UNCHECKED_CAST")
    override fun <T : ViewModel> create(modelClass: Class<T>): T {
        return when {
            modelClass.isAssignableFrom(AuthViewModel::class.java) -> AuthViewModel(container) as T
            modelClass.isAssignableFrom(ChatViewModel::class.java) -> ChatViewModel(container) as T
            modelClass.isAssignableFrom(SettingsViewModel::class.java) -> SettingsViewModel(container) as T
            else -> throw IllegalArgumentException("Unknown ViewModel: ${modelClass.name}")
        }
    }
}

@Composable
private fun WhitzRoot(container: AppContainer) {
    val user by container.authManager.user.collectAsState()

    LaunchedEffect(Unit) {
        container.authManager.init { container.network.api.getMe() }
    }

    val navController = rememberNavController()
    val factory = ContainerVmFactory(container)
    val startDestination = remember { if (user != null) "main" else "login" }
    val bottomSheetHostState = rememberFloatingBottomSheetHostState()

    LaunchedEffect(user) {
        val currentRoute = navController.currentBackStackEntry?.destination?.route
        if (user == null && currentRoute != null && currentRoute !in setOf("login", "register", "forgot")) {
            navController.navigate("login") {
                popUpTo(0) { inclusive = true }
            }
        } else if (user != null && currentRoute in setOf("login", "register", "forgot")) {
            navController.navigate("main") {
                popUpTo(0) { inclusive = true }
            }
        }
    }

    CompositionLocalProvider(LocalFloatingBottomSheetHost provides bottomSheetHostState) {
        Box(modifier = Modifier.fillMaxSize()) {
            NavHost(
                navController = navController,
                startDestination = startDestination,
                enterTransition = {
                    fadeIn(animationSpec = tween(AppMotion.SmoothMillis, easing = LinearEasing))
                },
                exitTransition = {
                    fadeOut(animationSpec = tween(AppMotion.SmoothMillis, easing = LinearEasing))
                },
                popEnterTransition = {
                    fadeIn(animationSpec = tween(AppMotion.SmoothMillis, easing = LinearEasing))
                },
                popExitTransition = {
                    fadeOut(animationSpec = tween(AppMotion.SmoothMillis, easing = LinearEasing))
                },
            ) {
                composable("login") {
                    val authVm: AuthViewModel = viewModel(factory = factory)
                    LoginScreen(
                        vm = authVm,
                        onLoginSuccess = {
                            navController.navigate("main") {
                                popUpTo(0) { inclusive = true }
                            }
                        },
                        onNavigateRegister = { navController.navigate("register") },
                        onNavigateForgot = { navController.navigate("forgot") },
                    )
                }
                composable("register") {
                    val authVm: AuthViewModel = viewModel(factory = factory)
                    RegisterScreen(
                        vm = authVm,
                        onRegisterSuccess = {
                            navController.navigate("main") {
                                popUpTo(0) { inclusive = true }
                            }
                        },
                        onBack = { navController.popBackStack() },
                    )
                }
                composable("forgot") {
                    val authVm: AuthViewModel = viewModel(factory = factory)
                    ForgotPasswordScreen(
                        vm = authVm,
                        onResetSuccess = { navController.popBackStack() },
                        onBack = { navController.popBackStack() },
                    )
                }
                composable("main") { entry ->
                    val chatVm: ChatViewModel = viewModel(entry, factory = factory)
                    val settingsVm: SettingsViewModel = viewModel(entry, factory = factory)
                    WhitzMainWithSecondaryHost(
                        chatVm = chatVm,
                        settingsVm = settingsVm,
                        onLoggedOut = {
                            navController.navigate("login") {
                                popUpTo(0) { inclusive = true }
                            }
                        },
                    )
                }
            }
            FloatingBottomSheetHost(hostState = bottomSheetHostState)
        }
    }
}

/** 次级页面宿主同时承载的最大层级（支持二级 → 三级 → 四级）。 */
private const val SecondaryHostMaxDepth = 4

private enum class SecondaryPageId {
    POSTS,
    POSTS_COMPOSE,
    POSTS_GUIDE,
    LIBRARY,
    SCHEDULES,
    SCHEDULE_EDITOR,
    TASK_DETAILS,
    SETTINGS_HOME,
    SETTINGS_PROFILE,
    SETTINGS_PASSWORD,
    SETTINGS_LIBRARY,
    SETTINGS_MEMORY,
    SETTINGS_MEMORY_ADD,
    SETTINGS_SKILLS,
    SETTINGS_SKILLS_CREATE,
    SETTINGS_SKILLS_GITHUB,
    SETTINGS_MEMBERSHIP,
    SETTINGS_MODELS,
    SETTINGS_MCP,
    SETTINGS_PROACTIVE,
    SETTINGS_ASSISTANT,
    SETTINGS_PERSONA,
    SETTINGS_DEVICES,
    SETTINGS_FEEDBACK,
    SETTINGS_ONE_HANDED,
}

private data class SecondaryDestination(
    val id: SecondaryPageId,
    val origin: SecondarySharedOrigin?,
    val sessionKey: Long,
    val taskId: String = "",
    val initialTab: Int = 0,
)

private val SecondaryStackSaver = listSaver<MutableList<SecondaryDestination>, Any>(
    save = { stack ->
        stack.flatMap { listOf(it.id.name, it.origin?.name ?: "", it.sessionKey, it.taskId, it.initialTab) }
    },
    restore = { flat ->
        mutableStateListOf<SecondaryDestination>().apply {
            flat.chunked(5).forEach { chunk ->
                if (chunk.size < 3) return@forEach
                runCatching {
                    SecondaryDestination(
                        id = SecondaryPageId.valueOf(chunk[0] as String),
                        origin = (chunk[1] as String).takeIf { it.isNotEmpty() }
                            ?.let { SecondarySharedOrigin.valueOf(it) },
                        sessionKey = (chunk[2] as Number).toLong(),
                        taskId = chunk.getOrNull(3) as? String ?: "",
                        initialTab = (chunk.getOrNull(4) as? Number)?.toInt() ?: 0,
                    )
                }.getOrNull()?.let { add(it) }
            }
        }
    },
)

private fun routeToSecondaryDestination(
    route: String,
    origin: SecondarySharedOrigin?,
    sessionKey: Long,
): SecondaryDestination? {
    return when {
        route == "posts" -> SecondaryDestination(SecondaryPageId.POSTS, origin, sessionKey)
        route == "posts_compose" -> SecondaryDestination(SecondaryPageId.POSTS_COMPOSE, origin, sessionKey)
        route == "posts_guide" -> SecondaryDestination(SecondaryPageId.POSTS_GUIDE, origin, sessionKey)
        route == "library" -> SecondaryDestination(SecondaryPageId.LIBRARY, origin, sessionKey)
        route == "schedules" -> SecondaryDestination(SecondaryPageId.SCHEDULES, origin, sessionKey)
        route == "schedule_editor" -> SecondaryDestination(SecondaryPageId.SCHEDULE_EDITOR, origin, sessionKey)
        route.startsWith("schedule_editor?taskId=") -> SecondaryDestination(
            id = SecondaryPageId.SCHEDULE_EDITOR,
            origin = origin,
            sessionKey = sessionKey,
            taskId = route.removePrefix("schedule_editor?taskId="),
        )
        route.startsWith("task_details") -> {
            val tab = route.substringAfter("tab=", "0").toIntOrNull() ?: 0
            SecondaryDestination(SecondaryPageId.TASK_DETAILS, origin, sessionKey, initialTab = tab)
        }
        route == SettingsRoutes.GRAPH || route == SettingsRoutes.HOME ->
            SecondaryDestination(SecondaryPageId.SETTINGS_HOME, origin, sessionKey)
        route == SettingsRoutes.PROFILE ->
            SecondaryDestination(SecondaryPageId.SETTINGS_PROFILE, origin, sessionKey)
        route == SettingsRoutes.PASSWORD ->
            SecondaryDestination(SecondaryPageId.SETTINGS_PASSWORD, origin, sessionKey)
        route == SettingsRoutes.LIBRARY ->
            SecondaryDestination(SecondaryPageId.SETTINGS_LIBRARY, origin, sessionKey)
        route == SettingsRoutes.MEMORY ->
            SecondaryDestination(SecondaryPageId.SETTINGS_MEMORY, origin, sessionKey)
        route == SettingsRoutes.MEMORY_ADD ->
            SecondaryDestination(SecondaryPageId.SETTINGS_MEMORY_ADD, origin, sessionKey)
        route == SettingsRoutes.SKILLS ->
            SecondaryDestination(SecondaryPageId.SETTINGS_SKILLS, origin, sessionKey)
        route == SettingsRoutes.SKILLS_CREATE ->
            SecondaryDestination(SecondaryPageId.SETTINGS_SKILLS_CREATE, origin, sessionKey)
        route == SettingsRoutes.SKILLS_GITHUB ->
            SecondaryDestination(SecondaryPageId.SETTINGS_SKILLS_GITHUB, origin, sessionKey)
        route == SettingsRoutes.MEMBERSHIP ->
            SecondaryDestination(SecondaryPageId.SETTINGS_MEMBERSHIP, origin, sessionKey)
        route == SettingsRoutes.MODELS ->
            SecondaryDestination(SecondaryPageId.SETTINGS_MODELS, origin, sessionKey)
        route == SettingsRoutes.MCP ->
            SecondaryDestination(SecondaryPageId.SETTINGS_MCP, origin, sessionKey)
        route == SettingsRoutes.PROACTIVE ->
            SecondaryDestination(SecondaryPageId.SETTINGS_PROACTIVE, origin, sessionKey)
        route == SettingsRoutes.ASSISTANT ->
            SecondaryDestination(SecondaryPageId.SETTINGS_ASSISTANT, origin, sessionKey)
        route == SettingsRoutes.PERSONA ->
            SecondaryDestination(SecondaryPageId.SETTINGS_PERSONA, origin, sessionKey)
        route == SettingsRoutes.DEVICES ->
            SecondaryDestination(SecondaryPageId.SETTINGS_DEVICES, origin, sessionKey)
        route == SettingsRoutes.FEEDBACK ->
            SecondaryDestination(SecondaryPageId.SETTINGS_FEEDBACK, origin, sessionKey)
        route == SettingsRoutes.ONE_HANDED ->
            SecondaryDestination(SecondaryPageId.SETTINGS_ONE_HANDED, origin, sessionKey)
        else -> null
    }
}

/**
 * 主界面 + 次级/多级页面共享元素承载宿主：
 * - 下层 [ChatScreen] 常驻组合树中，既保证预测性返回未松手拖拽时背后实时可见下层主页，
 *   又让 [SharedTransitionLayout] 在打开与松手关闭时精准匹配源卡片与标题坐标；
 * - 预测性返回分为两阶段：
 *   1. 未松手拖拽中：[PredictiveBackHandler] 仅驱动窗口左右推 + 缩小 + 圆角投影，不提前触发共享形变；
 *   2. 松手确认后：弹出栈顶触发共享元素反向飞回原卡片与标题（或标准收折退场），同时将拖拽偏移与缩放平滑衰减至 0，
 *      实现零跳变衔接。
 */
@OptIn(ExperimentalSharedTransitionApi::class)
@Composable
private fun WhitzMainWithSecondaryHost(
    chatVm: ChatViewModel,
    settingsVm: SettingsViewModel,
    onLoggedOut: () -> Unit,
) {
    val coroutineScope = rememberCoroutineScope()
    val density = LocalDensity.current

    val secondaryStack = rememberSaveable<MutableList<SecondaryDestination>>(
        saver = SecondaryStackSaver,
    ) {
        mutableStateListOf()
    }
    val activeSecondary = secondaryStack.lastOrNull()
    var nextSessionKey by rememberSaveable { mutableLongStateOf(1L) }
    val levelTransitionRunning = remember {
        mutableStateListOf<Boolean>().apply {
            repeat(SecondaryHostMaxDepth) { add(false) }
        }
    }
    var returningOrigin by remember { mutableStateOf<SecondarySharedOrigin?>(null) }
    val suppressedReturnOriginState = remember { mutableStateOf<SecondarySharedOrigin?>(null) }

    val predictiveProgress = remember { Animatable(0f) }
    var predictiveSwipeEdge by remember { mutableIntStateOf(0) }
    val predictiveTouchY = remember { Animatable(0f) }
    var predictiveOwner by remember { mutableStateOf<Long?>(null) }
    val maxVerticalFollowPx = with(density) { 20.dp.toPx() }

    fun resetPredictive() {
        predictiveOwner = null
        coroutineScope.launch {
            predictiveProgress.snapTo(0f)
            predictiveTouchY.snapTo(0f)
        }
    }

    fun openSecondary(route: String, origin: SecondarySharedOrigin?) {
        val next = routeToSecondaryDestination(route, origin, nextSessionKey) ?: return
        val current = secondaryStack.singleOrNull()
        if (current != null &&
            current.id == next.id &&
            current.origin == next.origin &&
            current.taskId == next.taskId &&
            current.initialTab == next.initialTab
        ) {
            return
        }
        resetPredictive()
        val previousReturning = returningOrigin
        returningOrigin = null
        suppressedReturnOriginState.value = previousReturning?.takeIf { it != origin }
        nextSessionKey++
        secondaryStack.clear()
        secondaryStack.add(next)
    }

    fun pushSecondary(route: String, origin: SecondarySharedOrigin?) {
        if (secondaryStack.size >= SecondaryHostMaxDepth) return
        val next = routeToSecondaryDestination(route, origin, nextSessionKey) ?: return
        val top = secondaryStack.lastOrNull()
        if (top != null &&
            top.id == next.id &&
            top.origin == next.origin &&
            top.taskId == next.taskId &&
            top.initialTab == next.initialTab
        ) {
            return
        }
        resetPredictive()
        val previousReturning = returningOrigin
        returningOrigin = null
        suppressedReturnOriginState.value = previousReturning?.takeIf { it != origin }
        nextSessionKey++
        secondaryStack.add(next)
    }

    fun closeSecondary(fromPredictive: Boolean = false) {
        if (secondaryStack.isEmpty()) return
        val popped = secondaryStack.removeAt(secondaryStack.lastIndex)
        returningOrigin = popped.origin
        suppressedReturnOriginState.value = null
        if (fromPredictive) {
            coroutineScope.launch {
                val fadeProgress = launch {
                    predictiveProgress.animateTo(
                        targetValue = 0f,
                        animationSpec = tween(
                            durationMillis = AppMotion.SecondaryExitMillis,
                            easing = AppMotion.StandardEasing,
                        ),
                    )
                }
                val fadeTouch = launch {
                    predictiveTouchY.animateTo(
                        targetValue = 0f,
                        animationSpec = tween(
                            durationMillis = AppMotion.SecondaryExitMillis,
                            easing = AppMotion.StandardEasing,
                        ),
                    )
                }
                fadeProgress.join()
                fadeTouch.join()
                predictiveOwner = null
            }
        } else {
            predictiveOwner = null
            coroutineScope.launch {
                predictiveProgress.snapTo(0f)
                predictiveTouchY.snapTo(0f)
            }
        }
    }

    fun closeAllSecondary() {
        if (secondaryStack.isEmpty()) return
        resetPredictive()
        returningOrigin = null
        suppressedReturnOriginState.value = null
        secondaryStack.clear()
    }

    val secondaryNavigator = remember {
        SecondaryPageNavigator(
            push = { route, origin -> pushSecondary(route, origin) },
            replace = { route, origin -> openSecondary(route, origin) },
            pop = { closeSecondary() },
        )
    }

    val hasActiveSecondary = activeSecondary != null
    val baseBackdropDepthState = androidx.compose.animation.core.animateFloatAsState(
        targetValue = if (hasActiveSecondary) 1f else 0f,
        animationSpec = tween(
            durationMillis = AppMotion.SecondaryExitMillis,
            easing = AppMotion.StandardEasing,
        ),
        label = "mainBackdropDepth",
    )

    val activeOriginsState = remember {
        derivedStateOf { secondaryStack.mapNotNull { it.origin }.toSet() }
    }

    SharedTransitionLayout(modifier = Modifier.fillMaxSize()) {
        val sharedTransitionActive by remember {
            derivedStateOf { this@SharedTransitionLayout.isTransitionActive }
        }
        val anyLevelRunning by remember {
            derivedStateOf { levelTransitionRunning.any { it } }
        }
        LaunchedEffect(sharedTransitionActive, anyLevelRunning, returningOrigin) {
            // 出栈与共享层首次布局之间可能有一帧空档。无动画时也要释放返回保护。
            if (returningOrigin != null && !sharedTransitionActive && !anyLevelRunning) {
                withFrameNanos { }
            }
            if (!sharedTransitionActive && !anyLevelRunning) {
                returningOrigin = null
                suppressedReturnOriginState.value = null
            }
        }

        // 保留整个次级栈的根入口，并覆盖出栈后共享元素飞回的时间。
        val retainSidebar = secondaryStack.firstOrNull()?.origin?.isSidebar == true ||
            returningOrigin?.isSidebar == true
        val activeReturningOrigin by rememberUpdatedState(
            returningOrigin.takeIf {
                it != null && suppressedReturnOriginState.value == null && (sharedTransitionActive || anyLevelRunning)
            },
        )

        CompositionLocalProvider(
            LocalSharedTransitionScope provides this,
            LocalSecondaryActiveOriginsState provides activeOriginsState,
            LocalSecondaryPageNavigator provides secondaryNavigator,
            LocalSuppressedReturnOriginState provides suppressedReturnOriginState,
            LocalSecondaryHostDepth provides 0,
        ) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .detectDragWithoutConsuming {
                        activeReturningOrigin?.let { targetOrigin ->
                            if (!targetOrigin.isSidebar) suppressedReturnOriginState.value = targetOrigin
                        }
                    },
            ) {
                // 下层常驻一级页面（ChatScreen）
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .graphicsLayer {
                            val depth = (baseBackdropDepthState.value * (1f - predictiveProgress.value * 0.72f))
                                .coerceIn(0f, 1f)
                            val scale = 1f - 0.04f * depth
                            scaleX = scale
                            scaleY = scale
                        }
                        .drawWithContent {
                            drawContent()
                            val depth = (baseBackdropDepthState.value * (1f - predictiveProgress.value * 0.72f))
                                .coerceIn(0f, 1f)
                            if (depth > 0.005f) {
                                drawRect(ComposeColor.Black.copy(alpha = 0.18f * depth))
                            }
                        }
                        .then(if (hasActiveSecondary || retainSidebar) Modifier.blockPointerInput() else Modifier),
                ) {
                    ChatScreen(
                        vm = chatVm,
                        retainSidebar = retainSidebar,
                        onOpenSettings = {
                            openSecondary(SettingsRoutes.HOME, null)
                        },
                        onOpenSettingsWithOrigin = { origin ->
                            openSecondary(SettingsRoutes.HOME, origin)
                        },
                        onOpenSettingsRoute = { route ->
                            openSecondary(route, null)
                        },
                        onOpenLibrary = {
                            openSecondary("library", null)
                        },
                        onOpenLibraryWithOrigin = { origin ->
                            openSecondary("library", origin)
                        },
                        onOpenSchedules = {
                            openSecondary("schedules", null)
                        },
                        onOpenSchedulesWithOrigin = { origin ->
                            openSecondary("schedules", origin)
                        },
                        onOpenPosts = {
                            openSecondary("posts", null)
                        },
                        onOpenPostsWithOrigin = { origin ->
                            openSecondary("posts", origin)
                        },
                        onOpenTaskDetails = { tab ->
                            openSecondary("task_details?tab=$tab", null)
                        },
                    )
                }

                // 共享元素还在飞回时避免连续返回提前移除下方入口。
                BackHandler(enabled = retainSidebar && !hasActiveSecondary) { }

                // 两阶段预测性返回手势监听：位于次级页面内容之前，确保页面内部 BackHandler（如文件预览/灯箱）优先
                PredictiveBackHandler(enabled = activeSecondary != null) { progressFlow ->
                    var initialTouchY: Float? = null
                    try {
                        progressFlow.collect { backEvent ->
                            val startY = initialTouchY ?: backEvent.touchY.also { initialTouchY = it }
                            if (predictiveOwner == null) {
                                predictiveOwner = activeSecondary?.sessionKey
                            }
                            predictiveSwipeEdge = backEvent.swipeEdge
                            val eased = AppMotion.predictiveBackDecelerate(backEvent.progress)
                            predictiveProgress.snapTo(eased)
                            val deltaY = ((backEvent.touchY - startY) * 0.08f)
                                .coerceIn(-maxVerticalFollowPx, maxVerticalFollowPx)
                            predictiveTouchY.snapTo(deltaY)
                        }
                        closeSecondary(fromPredictive = true)
                    } catch (_: CancellationException) {
                        val cancelledOwner = predictiveOwner
                        coroutineScope.launch {
                            val resetProgress = launch { predictiveProgress.animateTo(0f, AppMotion.springGentle) }
                            val resetTouch = launch { predictiveTouchY.animateTo(0f, AppMotion.springGentle) }
                            resetProgress.join()
                            resetTouch.join()
                            if (predictiveOwner == cancelledOwner) {
                                predictiveOwner = null
                            }
                        }
                    }
                }

                val renderPage: @Composable (SecondaryDestination) -> Unit = { page ->
                    when (page.id) {
                        SecondaryPageId.POSTS -> PostsScreen(
                            vm = chatVm,
                            onOpenCompose = { pushSecondary("posts_compose", SecondarySharedOrigin.POSTS_COMPOSE) },
                            onOpenGuide = { pushSecondary("posts_guide", SecondarySharedOrigin.POSTS_GUIDE) },
                            onOpenMemorySettings = { pushSecondary(SettingsRoutes.MEMORY, null) },
                            onOpenConversation = { convId, _ ->
                                chatVm.refreshConversations()
                                chatVm.openConversation(convId)
                                closeAllSecondary()
                            },
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.POSTS_COMPOSE -> PostComposeScreen(
                            vm = chatVm,
                            onPublished = { closeSecondary() },
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.POSTS_GUIDE -> PostsGuideScreen(
                            vm = chatVm,
                            onOpenMemorySettings = {
                                pushSecondary(SettingsRoutes.MEMORY, SecondarySharedOrigin.POSTS_GUIDE_MEMORY)
                            },
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.LIBRARY -> LibraryScreen(
                            vm = chatVm,
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SCHEDULES -> SchedulesScreen(
                            vm = chatVm,
                            onOpenEditor = { taskId ->
                                if (taskId.isNullOrBlank()) {
                                    pushSecondary("schedule_editor", SecondarySharedOrigin.SCHEDULES_ADD)
                                } else {
                                    pushSecondary("schedule_editor?taskId=$taskId", null)
                                }
                            },
                            onOpenConversation = { convId ->
                                chatVm.openConversation(convId)
                                closeAllSecondary()
                            },
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SCHEDULE_EDITOR -> ScheduleEditorScreen(
                            vm = chatVm,
                            taskId = page.taskId.ifBlank { null },
                            onSaved = { closeSecondary() },
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.TASK_DETAILS -> TaskDetailScreen(
                            vm = chatVm,
                            initialTab = page.initialTab,
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_HOME -> SettingsHomeScreen(
                            vm = settingsVm,
                            onNavigateRoute = { route -> pushSecondary(route, null) },
                            onBackToChat = { closeSecondary() },
                            onLoggedOut = {
                                closeAllSecondary()
                                onLoggedOut()
                            },
                        )
                        SecondaryPageId.SETTINGS_PROFILE -> ProfileSettingsScreen(
                            vm = settingsVm,
                            onOpenPassword = {
                                pushSecondary(SettingsRoutes.PASSWORD, SecondarySharedOrigin.PROFILE_PASSWORD)
                            },
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_PASSWORD -> PasswordSettingsScreen(
                            vm = settingsVm,
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_LIBRARY -> LibrarySettingsScreen(
                            vm = settingsVm,
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_MEMORY -> MemorySettingsScreen(
                            vm = settingsVm,
                            onOpenAddMemory = {
                                pushSecondary(SettingsRoutes.MEMORY_ADD, SecondarySharedOrigin.MEMORY_ADD)
                            },
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_MEMORY_ADD -> AddMemoryScreen(
                            vm = settingsVm,
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_SKILLS -> SkillsSettingsScreen(
                            vm = settingsVm,
                            onOpenCreateSkill = {
                                pushSecondary(SettingsRoutes.SKILLS_CREATE, SecondarySharedOrigin.SKILLS_CREATE)
                            },
                            onOpenGithubInstall = {
                                pushSecondary(SettingsRoutes.SKILLS_GITHUB, SecondarySharedOrigin.SKILLS_GITHUB)
                            },
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_SKILLS_CREATE -> CreateSkillScreen(
                            vm = settingsVm,
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_SKILLS_GITHUB -> GithubSkillInstallScreen(
                            vm = settingsVm,
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_MEMBERSHIP -> MembershipSettingsScreen(
                            vm = settingsVm,
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_MODELS -> ModelSelectionSettingsScreen(
                            vm = settingsVm,
                            onOpenMembership = {
                                pushSecondary(SettingsRoutes.MEMBERSHIP, SecondarySharedOrigin.MODELS_MEMBERSHIP)
                            },
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_MCP -> McpServersSettingsScreen(
                            vm = settingsVm,
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_PROACTIVE -> ProactiveSettingsScreen(
                            vm = settingsVm,
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_ASSISTANT -> AssistantSettingsScreen(
                            vm = settingsVm,
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_PERSONA -> PersonaSettingsScreen(
                            vm = settingsVm,
                            onOpenEditAssistant = {
                                pushSecondary(SettingsRoutes.ASSISTANT, SecondarySharedOrigin.PERSONA_ASSISTANT)
                            },
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_DEVICES -> DevicesSettingsScreen(
                            vm = settingsVm,
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_FEEDBACK -> FeedbackSettingsScreen(
                            vm = settingsVm,
                            onBack = { closeSecondary() },
                        )
                        SecondaryPageId.SETTINGS_ONE_HANDED -> OneHandedSettingsScreen(
                            vm = settingsVm,
                            onBack = { closeSecondary() },
                        )
                    }
                }

                // 次级页面承载层：每个栈位一个独立的 AnimatedContent
                repeat(SecondaryHostMaxDepth) { level ->
                    val levelTransition = updateTransition(
                        targetState = secondaryStack.getOrNull(level),
                        label = "secondaryPageHost$level",
                    )
                    LaunchedEffect(levelTransition.isRunning) {
                        levelTransitionRunning[level] = levelTransition.isRunning
                    }

                    levelTransition.AnimatedContent(
                        transitionSpec = {
                            val entering = targetState
                            val exiting = initialState

                            val enterAnim = when {
                                entering == null || entering.origin != null -> EnterTransition.None
                                else -> scaleIn(
                                    initialScale = 0.92f,
                                    transformOrigin = TransformOrigin(0.5f, 0.45f),
                                    animationSpec = tween(
                                        durationMillis = AppMotion.SecondaryEnterMillis,
                                        easing = AppMotion.EmphasizedDecelerate,
                                    ),
                                ) + slideIn(
                                    animationSpec = tween(
                                        durationMillis = AppMotion.SecondaryEnterMillis,
                                        easing = AppMotion.EmphasizedDecelerate,
                                    ),
                                ) { fullSize -> IntOffset(x = 0, y = fullSize.height / 14) } + fadeIn(
                                    animationSpec = tween(220, easing = LinearEasing),
                                )
                            }

                            val exitAnim = when {
                                exiting == null || exiting.origin != null -> ExitTransition.None
                                else -> scaleOut(
                                    targetScale = 0.90f,
                                    transformOrigin = TransformOrigin(0.5f, 0.5f),
                                    animationSpec = tween(
                                        durationMillis = AppMotion.SecondaryExitMillis,
                                        easing = AppMotion.StandardEasing,
                                    ),
                                ) + fadeOut(
                                    animationSpec = tween(
                                        durationMillis = AppMotion.SecondaryExitMillis,
                                        easing = AppMotion.StandardEasing,
                                    ),
                                )
                            }

                            enterAnim togetherWith exitAnim
                        },
                        modifier = Modifier.fillMaxSize(),
                    ) { page ->
                        if (page != null) {
                            val isCoveredByUpperLevel = level < secondaryStack.lastIndex
                            SecondaryPageSurface(
                                origin = page.origin,
                                hostLevel = level,
                                predictiveProgress = {
                                    if (predictiveOwner == page.sessionKey) predictiveProgress.value else 0f
                                },
                                predictiveSwipeEdge = predictiveSwipeEdge,
                                predictiveTouchYOffsetPx = {
                                    if (predictiveOwner == page.sessionKey) predictiveTouchY.value else 0f
                                },
                                modifier = if (isCoveredByUpperLevel) Modifier.blockPointerInput() else Modifier,
                            ) {
                                renderPage(page)
                            }
                        }
                    }
                }
            }
        }
    }
}

private fun Modifier.blockPointerInput(): Modifier = pointerInput(Unit) {
    awaitPointerEventScope {
        while (true) {
            awaitPointerEvent(PointerEventPass.Initial).changes.forEach { it.consume() }
        }
    }
}

private fun Modifier.detectDragWithoutConsuming(
    onDragStart: () -> Unit,
): Modifier = pointerInput(Unit) {
    val touchSlop = viewConfiguration.touchSlop
    awaitPointerEventScope {
        while (true) {
            val down = awaitPointerEvent(PointerEventPass.Initial)
            val firstChange = down.changes.firstOrNull { it.pressed && !it.previousPressed } ?: continue
            val startPos = firstChange.position
            while (true) {
                val event = awaitPointerEvent(PointerEventPass.Initial)
                val change = event.changes.firstOrNull { it.id == firstChange.id }
                    ?: event.changes.firstOrNull()
                    ?: break
                if (!change.pressed) break
                if ((change.position - startPos).getDistance() > touchSlop) {
                    onDragStart()
                    break
                }
            }
        }
    }
}
