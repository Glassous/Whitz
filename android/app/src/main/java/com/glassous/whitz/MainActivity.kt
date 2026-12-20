package com.glassous.whitz

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.statusBars
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import com.glassous.glescompose.dialog.LiquidGlassDialogHost
import com.glassous.glescompose.dialog.LocalLiquidGlassDialogHost
import com.glassous.glescompose.dialog.rememberLiquidGlassDialogHostState
import com.glassous.glescompose.glass.LocalRootBackdrop
import com.glassous.glescompose.layout.LocalTopContentInset
import com.glassous.glescompose.motion.GlesMotion
import com.glassous.glescompose.navigation.LocalSecondaryPageNavigator
import com.glassous.glescompose.navigation.SecondaryPageDestination
import com.glassous.glescompose.navigation.SecondaryPageHost
import com.glassous.glescompose.navigation.SecondaryPageHostState
import com.glassous.glescompose.navigation.SecondaryPageNavigator
import com.glassous.glescompose.sheet.FloatingBottomSheetHost
import com.glassous.glescompose.sheet.LocalFloatingBottomSheetHost
import com.glassous.glescompose.sheet.rememberFloatingBottomSheetHostState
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
import com.glassous.whitz.ui.theme.SecondarySharedOrigin
import com.glassous.whitz.ui.theme.WhitzTheme
import com.glassous.whitz.ui.theme.isSidebar
import com.glassous.whitz.ui.theme.isWhitzDarkTheme
import com.kyant.backdrop.backdrops.layerBackdrop
import com.kyant.backdrop.backdrops.rememberLayerBackdrop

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
    val rootBackdrop = rememberLayerBackdrop()
    val bottomSheetHostState = rememberFloatingBottomSheetHostState()
    val dialogHostState = rememberLiquidGlassDialogHostState()
    val statusTop = WindowInsets.statusBars.asPaddingValues().calculateTopPadding()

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

    CompositionLocalProvider(
        LocalTopContentInset provides statusTop,
        LocalFloatingBottomSheetHost provides bottomSheetHostState,
        LocalLiquidGlassDialogHost provides dialogHostState,
        LocalRootBackdrop provides rootBackdrop,
    ) {
        Box(modifier = Modifier.fillMaxSize()) {
            Box(modifier = Modifier.fillMaxSize().layerBackdrop(rootBackdrop)) {
                NavHost(
                    navController = navController,
                    startDestination = startDestination,
                    enterTransition = {
                        fadeIn(animationSpec = tween(GlesMotion.SmoothMillis, easing = LinearEasing))
                    },
                    exitTransition = {
                        fadeOut(animationSpec = tween(GlesMotion.SmoothMillis, easing = LinearEasing))
                    },
                    popEnterTransition = {
                        fadeIn(animationSpec = tween(GlesMotion.SmoothMillis, easing = LinearEasing))
                    },
                    popExitTransition = {
                        fadeOut(animationSpec = tween(GlesMotion.SmoothMillis, easing = LinearEasing))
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
            }
            FloatingBottomSheetHost(hostState = bottomSheetHostState)
            LiquidGlassDialogHost(hostState = dialogHostState)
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

private data class WhitzSecondaryRoute(
    val id: SecondaryPageId,
    val origin: SecondarySharedOrigin?,
    val taskId: String = "",
    val initialTab: Int = 0,
)

private val SecondaryHostStateSaver = listSaver<SecondaryPageHostState, Any>(
    save = { state ->
        state.stack.flatMap { dest ->
            val origin = dest.origin as? SecondarySharedOrigin
            val route = normalizeSecondaryRoute(dest.route, origin) ?: return@flatMap emptyList()
            listOf(
                route.id.name,
                origin?.name ?: "",
                dest.sessionKey,
                route.taskId,
                route.initialTab,
            )
        }
    },
    restore = { flat ->
        val stack = flat.chunked(5).mapNotNull { chunk ->
            if (chunk.size < 3) return@mapNotNull null
            runCatching {
                val id = SecondaryPageId.valueOf(chunk[0] as String)
                val origin = (chunk[1] as String).takeIf { it.isNotEmpty() }
                    ?.let { SecondarySharedOrigin.valueOf(it) }
                val sessionKey = (chunk[2] as Number).toLong()
                val taskId = chunk.getOrNull(3) as? String ?: ""
                val initialTab = (chunk.getOrNull(4) as? Number)?.toInt() ?: 0
                SecondaryPageDestination(
                    route = WhitzSecondaryRoute(id, origin, taskId, initialTab),
                    origin = origin,
                    sessionKey = sessionKey,
                )
            }.getOrNull()
        }
        SecondaryPageHostState(maxDepth = SecondaryHostMaxDepth, initialStack = stack)
    },
)

/** 兼容应用回调与 `LocalSecondaryPageNavigator` 直接压入的字符串路由。 */
private fun normalizeSecondaryRoute(
    route: Any,
    origin: SecondarySharedOrigin?,
): WhitzSecondaryRoute? {
    return when (route) {
        is WhitzSecondaryRoute -> route
        is String -> routeToSecondaryDestination(route, origin)
        else -> null
    }
}

private fun routeToSecondaryDestination(
    route: String,
    origin: SecondarySharedOrigin?,
): WhitzSecondaryRoute? {
    return when {
        route == "posts" -> WhitzSecondaryRoute(SecondaryPageId.POSTS, origin)
        route == "posts_compose" -> WhitzSecondaryRoute(SecondaryPageId.POSTS_COMPOSE, origin)
        route == "posts_guide" -> WhitzSecondaryRoute(SecondaryPageId.POSTS_GUIDE, origin)
        route == "library" -> WhitzSecondaryRoute(SecondaryPageId.LIBRARY, origin)
        route == "schedules" -> WhitzSecondaryRoute(SecondaryPageId.SCHEDULES, origin)
        route == "schedule_editor" -> WhitzSecondaryRoute(SecondaryPageId.SCHEDULE_EDITOR, origin)
        route.startsWith("schedule_editor?taskId=") -> WhitzSecondaryRoute(
            id = SecondaryPageId.SCHEDULE_EDITOR,
            origin = origin,
            taskId = route.removePrefix("schedule_editor?taskId="),
        )
        route.startsWith("task_details") -> {
            val tab = route.substringAfter("tab=", "0").toIntOrNull() ?: 0
            WhitzSecondaryRoute(SecondaryPageId.TASK_DETAILS, origin, initialTab = tab)
        }
        route == SettingsRoutes.GRAPH || route == SettingsRoutes.HOME ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_HOME, origin)
        route == SettingsRoutes.PROFILE ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_PROFILE, origin)
        route == SettingsRoutes.PASSWORD ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_PASSWORD, origin)
        route == SettingsRoutes.LIBRARY ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_LIBRARY, origin)
        route == SettingsRoutes.MEMORY ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_MEMORY, origin)
        route == SettingsRoutes.MEMORY_ADD ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_MEMORY_ADD, origin)
        route == SettingsRoutes.SKILLS ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_SKILLS, origin)
        route == SettingsRoutes.SKILLS_CREATE ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_SKILLS_CREATE, origin)
        route == SettingsRoutes.SKILLS_GITHUB ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_SKILLS_GITHUB, origin)
        route == SettingsRoutes.MEMBERSHIP ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_MEMBERSHIP, origin)
        route == SettingsRoutes.MODELS ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_MODELS, origin)
        route == SettingsRoutes.MCP ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_MCP, origin)
        route == SettingsRoutes.PROACTIVE ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_PROACTIVE, origin)
        route == SettingsRoutes.ASSISTANT ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_ASSISTANT, origin)
        route == SettingsRoutes.PERSONA ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_PERSONA, origin)
        route == SettingsRoutes.DEVICES ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_DEVICES, origin)
        route == SettingsRoutes.FEEDBACK ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_FEEDBACK, origin)
        route == SettingsRoutes.ONE_HANDED ->
            WhitzSecondaryRoute(SecondaryPageId.SETTINGS_ONE_HANDED, origin)
        else -> null
    }
}

/**
 * 主界面 + 次级/多级页面共享元素承载宿主：
 * - 下层 [ChatScreen] 常驻组合树中；
 * - 共享元素转场、预测性返回与页面栈由 GlesCompose [SecondaryPageHost] 承载；
 * - 保留 Whitz 侧栏来源的次级页面打开 / 返回期间抽屉保持打开，以及返回过程中不因列表滑动而提前打断共享动画。
 */
@Composable
private fun WhitzMainWithSecondaryHost(
    chatVm: ChatViewModel,
    settingsVm: SettingsViewModel,
    onLoggedOut: () -> Unit,
) {
    val hostState = rememberSaveable(saver = SecondaryHostStateSaver) {
        SecondaryPageHostState(maxDepth = SecondaryHostMaxDepth)
    }
    var returningOrigin by remember { mutableStateOf<SecondarySharedOrigin?>(null) }

    fun openSecondary(route: String, origin: SecondarySharedOrigin?) {
        val next = routeToSecondaryDestination(route, origin) ?: return
        hostState.open(next, origin)
    }

    fun pushSecondary(route: String, origin: SecondarySharedOrigin?) {
        val next = routeToSecondaryDestination(route, origin) ?: return
        hostState.push(next, origin)
    }

    fun closeSecondary() = hostState.pop()

    fun closeAllSecondary() = hostState.closeAll()

    // 页面内部通过 LocalSecondaryPageNavigator 发起跳转时，同样把字符串路由归一化为应用路由。
    val whitzNavigator = remember(hostState) {
        SecondaryPageNavigator(
            push = { route, origin ->
                normalizeSecondaryRoute(route, origin as? SecondarySharedOrigin)?.let {
                    hostState.push(it, origin)
                }
            },
            replace = { route, origin ->
                normalizeSecondaryRoute(route, origin as? SecondarySharedOrigin)?.let {
                    hostState.replace(it, origin)
                }
            },
            replaceTop = { route, origin ->
                normalizeSecondaryRoute(route, origin as? SecondarySharedOrigin)?.let {
                    hostState.replaceTop(it, origin)
                }
            },
            pop = { hostState.pop() },
        )
    }

    val stack = hostState.stack
    val hasActiveSecondary = hostState.activeDestination != null
    // 保留整个次级栈的根入口，并覆盖出栈后共享元素飞回的时间。
    val stackRootOrigin = stack.firstOrNull()?.origin as? SecondarySharedOrigin
    val retainSidebar = stackRootOrigin?.isSidebar == true ||
        returningOrigin?.isSidebar == true

    SecondaryPageHost(
        state = hostState,
        onReturningOriginChanged = { returningOrigin = it as? SecondarySharedOrigin },
        suppressReturnOnDrag = { origin -> (origin as? SecondarySharedOrigin)?.isSidebar != true },
        main = {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .then(
                        if (retainSidebar && !hasActiveSecondary) {
                            Modifier.pointerInput(Unit) {
                                awaitPointerEventScope {
                                    while (true) {
                                        awaitPointerEvent(PointerEventPass.Initial).changes.forEach { it.consume() }
                                    }
                                }
                            }
                        } else {
                            Modifier
                        },
                    ),
            ) {
                // 共享元素还在飞回时避免连续返回提前移除下方入口。
                BackHandler(enabled = retainSidebar && !hasActiveSecondary) { }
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
        },
    ) { page ->
        val route = normalizeSecondaryRoute(page.route, page.origin as? SecondarySharedOrigin)
        if (route != null) {
        CompositionLocalProvider(LocalSecondaryPageNavigator provides whitzNavigator) {
        when (route.id) {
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
                taskId = route.taskId.ifBlank { null },
                onSaved = { closeSecondary() },
                onBack = { closeSecondary() },
            )
            SecondaryPageId.TASK_DETAILS -> TaskDetailScreen(
                vm = chatVm,
                initialTab = route.initialTab,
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
        }
    }
}
