package com.glassous.whitz.feature.settings

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import com.glassous.whitz.ui.theme.Logout
import androidx.compose.material.icons.filled.Add
import com.glassous.whitz.ui.theme.AutoAwesome
import com.glassous.whitz.ui.theme.CreditCard
import androidx.compose.material.icons.filled.Delete
import com.glassous.whitz.ui.theme.Devices
import androidx.compose.material.icons.filled.Edit
import com.glassous.whitz.ui.theme.Folder
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Refresh
import com.glassous.whitz.ui.theme.Psychology
import com.glassous.whitz.ui.theme.PushPin
import com.glassous.whitz.ui.theme.RateReview
import com.glassous.whitz.ui.theme.SmartToy
import com.glassous.whitz.ui.theme.Smartphone
import com.glassous.whitz.ui.theme.Terminal
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.LinearWavyProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.MediumFlexibleTopAppBar
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil3.compose.AsyncImage
import com.glassous.whitz.core.model.OneHandedConfig
import com.glassous.whitz.core.model.OneHandedSide
import com.glassous.whitz.core.model.ThemePreference
import com.glassous.whitz.core.model.availablePercent
import com.glassous.whitz.core.model.fiveHourPercent
import com.glassous.whitz.core.model.quotaPercentLabel
import com.glassous.whitz.core.model.resolvedAssistantName
import com.glassous.whitz.core.model.weeklyPercent
import com.glassous.whitz.core.util.DateTimeUtils
import com.glassous.whitz.feature.chat.LibraryPane
import com.glassous.whitz.ui.theme.LocalSecondaryPageNavigator
import com.glassous.whitz.ui.theme.LocalWhitzColors
import com.glassous.whitz.ui.theme.SecondarySharedOrigin
import com.glassous.whitz.ui.theme.SharedCardOriginContainer
import com.glassous.whitz.ui.theme.WhitzCollapsibleTopBarLayout
import com.glassous.whitz.ui.theme.WhitzConnectedRadioGroup
import com.glassous.whitz.ui.theme.WhitzLoadingIndicator
import com.glassous.whitz.ui.theme.WhitzLogoMark
import com.glassous.whitz.ui.theme.WhitzOneHandedBackDock
import com.glassous.whitz.ui.theme.WhitzTextField
import com.glassous.whitz.ui.theme.pressClickable

object SettingsRoutes {
    const val GRAPH = "settings"
    const val HOME = "settings/home"
    const val PROFILE = "settings/profile"
    const val PASSWORD = "settings/password"
    const val LIBRARY = "settings/library"
    const val MEMORY = "settings/memory"
    const val MEMORY_ADD = "settings/memory/add"
    const val SKILLS = "settings/skills"
    const val SKILLS_CREATE = "settings/skills/create"
    const val SKILLS_GITHUB = "settings/skills/github"
    const val MEMBERSHIP = "settings/membership"
    const val MODELS = "settings/models"
    const val MCP = "settings/mcp"
    const val PROACTIVE = "settings/proactive"
    const val ASSISTANT = "settings/assistant"
    const val PERSONA = "settings/persona"
    const val DEVICES = "settings/devices"
    const val FEEDBACK = "settings/feedback"
    const val ONE_HANDED = "settings/one_handed"
}

@Composable
private fun SettingsPageScaffold(
    title: String,
    ui: SettingsUiState,
    onBack: () -> Unit,
    content: @Composable ColumnScope.() -> Unit,
) {
    val colors = LocalWhitzColors.current

    WhitzCollapsibleTopBarLayout(
        title = title,
        onBack = onBack,
        applyImePadding = true,
        overlay = { WhitzOneHandedBackDock(onBack = onBack) },
    ) { topPadding ->
        Column(
            modifier = Modifier
                .widthIn(max = 840.dp)
                .fillMaxSize()
                .padding(top = topPadding),
        ) {
            val errorText = ui.error
            if (!errorText.isNullOrBlank()) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(colors.dangerWeak)
                        .padding(horizontal = 16.dp, vertical = 10.dp),
                ) {
                    Text(errorText, color = colors.danger, fontSize = 13.sp)
                }
            }
            val messageText = ui.message
            if (!messageText.isNullOrBlank()) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(colors.successWeak)
                        .padding(horizontal = 16.dp, vertical = 10.dp),
                ) {
                    Text(messageText, color = colors.success, fontSize = 13.sp)
                }
            }
            content()
        }
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
fun SettingsHomeScreen(
    vm: SettingsViewModel,
    onNavigateRoute: (String) -> Unit,
    onBackToChat: () -> Unit,
    onLoggedOut: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val secondaryNav = LocalSecondaryPageNavigator.current
    val user by vm.user.collectAsState()
    val theme by vm.themePreference.collectAsState()
    val oneHanded by vm.oneHandedConfig.collectAsState()
    val ui by vm.ui.collectAsState()
    var confirmLogout by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) {
        vm.refreshAll()
        vm.loadModels()
    }

    SettingsPageScaffold(
        title = "设置",
        ui = ui,
        onBack = {
            vm.clearFeedback()
            onBackToChat()
        },
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .navigationBarsPadding()
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            SharedCardOriginContainer(
                origin = SecondarySharedOrigin.SETTINGS_PROFILE,
                shape = RoundedCornerShape(18.dp),
            ) { _ ->
                Surface(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(18.dp))
                        .pressClickable {
                            vm.clearFeedback()
                            secondaryNav?.push(SettingsRoutes.PROFILE, SecondarySharedOrigin.SETTINGS_PROFILE)
                                ?: onNavigateRoute(SettingsRoutes.PROFILE)
                        },
                    shape = RoundedCornerShape(18.dp),
                    color = colors.surface,
                    border = BorderStroke(0.5.dp, colors.line),
                ) {
                    Row(
                        modifier = Modifier.padding(14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        val avatarUrl = vm.resolveAssetUrl(user?.avatarUrl)
                        if (!avatarUrl.isNullOrBlank()) {
                            AsyncImage(
                                model = avatarUrl,
                                contentDescription = "头像",
                                contentScale = ContentScale.Crop,
                                modifier = Modifier.size(48.dp).clip(CircleShape),
                            )
                        } else {
                            Box(
                                modifier = Modifier.size(48.dp).clip(CircleShape).background(MaterialTheme.colorScheme.primary),
                                contentAlignment = Alignment.Center,
                            ) {
                                Text(
                                    (user?.displayName?.firstOrNull() ?: 'U').uppercase(),
                                    color = MaterialTheme.colorScheme.onPrimary,
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 18.sp,
                                )
                            }
                        }
                        Spacer(modifier = Modifier.width(12.dp))
                        Column(modifier = Modifier.weight(1f)) {
                            Text(user?.displayName ?: "", fontWeight = FontWeight.SemiBold, fontSize = 16.sp, color = colors.fg)
                            Text(user?.email ?: "", fontSize = 13.sp, color = colors.fgMuted, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        }
                        Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null, tint = colors.fgFaint)
                    }
                }
            }

            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = colors.surface,
                border = BorderStroke(0.5.dp, colors.line),
            ) {
                Column(modifier = Modifier.padding(14.dp)) {
                    Text("外观主题", fontWeight = FontWeight.Medium, fontSize = 14.sp, color = colors.fg)
                    Spacer(modifier = Modifier.height(10.dp))
                    WhitzConnectedRadioGroup(
                        options = listOf(
                            ThemePreference.SYSTEM to "跟随系统",
                            ThemePreference.LIGHT to "浅色",
                            ThemePreference.DARK to "深色",
                        ),
                        selected = theme,
                        onSelect = { vm.setTheme(it) },
                    )
                }
            }

            SharedCardOriginContainer(
                origin = SecondarySharedOrigin.SETTINGS_ASSISTANT,
                shape = RoundedCornerShape(18.dp),
            ) { _ ->
                Surface(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(18.dp))
                        .pressClickable {
                            vm.clearFeedback()
                            secondaryNav?.push(SettingsRoutes.ASSISTANT, SecondarySharedOrigin.SETTINGS_ASSISTANT)
                                ?: onNavigateRoute(SettingsRoutes.ASSISTANT)
                        },
                    shape = RoundedCornerShape(18.dp),
                    color = colors.surface,
                    border = BorderStroke(0.5.dp, colors.line),
                ) {
                    Row(
                        modifier = Modifier.padding(14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        val assistantAvatarUrl = vm.resolveAssetUrl(user?.assistantAvatarUrl)
                        val assistantName = user?.resolvedAssistantName() ?: "Whitz"
                        Surface(
                            modifier = Modifier.size(48.dp),
                            shape = CircleShape,
                            color = colors.canvas,
                            border = BorderStroke(0.5.dp, colors.line),
                        ) {
                            Box(contentAlignment = Alignment.Center) {
                                if (!assistantAvatarUrl.isNullOrBlank()) {
                                    AsyncImage(
                                        model = assistantAvatarUrl,
                                        contentDescription = assistantName,
                                        contentScale = ContentScale.Crop,
                                        modifier = Modifier.fillMaxSize(),
                                    )
                                } else {
                                    WhitzLogoMark(modifier = Modifier.size(24.dp))
                                }
                            }
                        }
                        Spacer(modifier = Modifier.width(12.dp))
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = assistantName,
                                fontWeight = FontWeight.SemiBold,
                                fontSize = 16.sp,
                                color = colors.fg,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                            Text(
                                text = "编辑助手头像与昵称",
                                fontSize = 13.sp,
                                color = colors.fgMuted,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                        Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null, tint = colors.fgFaint)
                    }
                }
            }

            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = colors.surface,
                border = BorderStroke(0.5.dp, colors.line),
            ) {
                Column {
                    val go: (String, SecondarySharedOrigin) -> Unit = { route, origin ->
                        vm.clearFeedback()
                        secondaryNav?.push(route, origin) ?: onNavigateRoute(route)
                    }
                    SettingsMenuRow(Icons.Default.Person, "个人资料", null, SecondarySharedOrigin.SETTINGS_PROFILE_ROW) {
                        go(SettingsRoutes.PROFILE, SecondarySharedOrigin.SETTINGS_PROFILE_ROW)
                    }
                    HorizontalDivider(color = colors.line)
                    SettingsMenuRow(Icons.Default.Lock, "修改密码", null, SecondarySharedOrigin.SETTINGS_PASSWORD) {
                        go(SettingsRoutes.PASSWORD, SecondarySharedOrigin.SETTINGS_PASSWORD)
                    }
                    HorizontalDivider(color = colors.line)
                    SettingsMenuRow(Icons.Default.Folder, "资料库", null, SecondarySharedOrigin.SETTINGS_LIBRARY) {
                        go(SettingsRoutes.LIBRARY, SecondarySharedOrigin.SETTINGS_LIBRARY)
                    }
                    HorizontalDivider(color = colors.line)
                    SettingsMenuRow(Icons.Default.Psychology, "记忆管理", null, SecondarySharedOrigin.SETTINGS_MEMORY) {
                        go(SettingsRoutes.MEMORY, SecondarySharedOrigin.SETTINGS_MEMORY)
                    }
                    HorizontalDivider(color = colors.line)
                    SettingsMenuRow(Icons.Default.AutoAwesome, "技能管理", null, SecondarySharedOrigin.SETTINGS_SKILLS) {
                        go(SettingsRoutes.SKILLS, SecondarySharedOrigin.SETTINGS_SKILLS)
                    }
                    HorizontalDivider(color = colors.line)
                    SettingsMenuRow(Icons.Default.Terminal, "外部 MCP 服务", null, SecondarySharedOrigin.SETTINGS_MCP) {
                        go(SettingsRoutes.MCP, SecondarySharedOrigin.SETTINGS_MCP)
                    }
                    HorizontalDivider(color = colors.line)
                    SettingsMenuRow(Icons.Default.AutoAwesome, "主动触达与通知", null, SecondarySharedOrigin.SETTINGS_PROACTIVE) {
                        go(SettingsRoutes.PROACTIVE, SecondarySharedOrigin.SETTINGS_PROACTIVE)
                    }
                    HorizontalDivider(color = colors.line)
                    val selectedModelBadge = ui.models.firstOrNull { it.id == ui.selectedModelId }?.displayName ?: "Auto"
                    SettingsMenuRow(Icons.Default.Psychology, "模型", selectedModelBadge, SecondarySharedOrigin.SETTINGS_MODELS) {
                        go(SettingsRoutes.MODELS, SecondarySharedOrigin.SETTINGS_MODELS)
                    }
                    HorizontalDivider(color = colors.line)
                    SettingsMenuRow(
                        Icons.Default.CreditCard,
                        "会员与积分",
                        ui.credits?.let { "${it.tierLabel} · ${it.quotaPercentLabel()}" },
                        SecondarySharedOrigin.SETTINGS_MEMBERSHIP,
                    ) { go(SettingsRoutes.MEMBERSHIP, SecondarySharedOrigin.SETTINGS_MEMBERSHIP) }
                    HorizontalDivider(color = colors.line)
                    SettingsMenuRow(Icons.Default.SmartToy, "专属助手", null, SecondarySharedOrigin.SETTINGS_PERSONA) {
                        go(SettingsRoutes.PERSONA, SecondarySharedOrigin.SETTINGS_PERSONA)
                    }
                    HorizontalDivider(color = colors.line)
                    SettingsMenuRow(Icons.Default.Devices, "登录设备", null, SecondarySharedOrigin.SETTINGS_DEVICES) {
                        go(SettingsRoutes.DEVICES, SecondarySharedOrigin.SETTINGS_DEVICES)
                    }
                    HorizontalDivider(color = colors.line)
                    val oneHandedBadge = if (oneHanded.enabled) {
                        if (oneHanded.side == OneHandedSide.LEFT) "已开启 · 左下角" else "已开启 · 右下角"
                    } else {
                        "已关闭"
                    }
                    SettingsMenuRow(Icons.Default.Smartphone, "单手模式", oneHandedBadge, SecondarySharedOrigin.SETTINGS_ONE_HANDED) {
                        go(SettingsRoutes.ONE_HANDED, SecondarySharedOrigin.SETTINGS_ONE_HANDED)
                    }
                    HorizontalDivider(color = colors.line)
                    SettingsMenuRow(Icons.Default.RateReview, "反馈与评价", null, SecondarySharedOrigin.SETTINGS_FEEDBACK) {
                        go(SettingsRoutes.FEEDBACK, SecondarySharedOrigin.SETTINGS_FEEDBACK)
                    }
                }
            }

            Spacer(modifier = Modifier.height(4.dp))
            OutlinedButton(
                onClick = { confirmLogout = true },
                shapes = ButtonDefaults.shapesFor(46.dp),
                modifier = Modifier.fillMaxWidth().height(46.dp),
                border = BorderStroke(1.dp, colors.danger.copy(alpha = 0.35f)),
                colors = ButtonDefaults.outlinedButtonColors(contentColor = colors.danger),
            ) {
                Icon(Icons.AutoMirrored.Filled.Logout, contentDescription = null, modifier = Modifier.size(18.dp))
                Spacer(modifier = Modifier.width(8.dp))
                Text("退出登录", fontWeight = FontWeight.Medium)
            }
            Spacer(modifier = Modifier.height(8.dp))
        }
    }

    if (confirmLogout) {
        AlertDialog(
            onDismissRequest = { confirmLogout = false },
            containerColor = colors.canvas,
            title = { Text("退出登录", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = { Text("确定要退出当前账号吗？", color = colors.fgMuted) },
            dismissButton = { TextButton(onClick = { confirmLogout = false }) { Text("取消") } },
            confirmButton = {
                Button(
                    onClick = {
                        confirmLogout = false
                        vm.logout(onLoggedOut)
                    },
                    shapes = ButtonDefaults.shapesFor(36.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = colors.danger),
                ) { Text("退出") }
            },
        )
    }
}

@Composable
private fun SettingsMenuRow(
    icon: ImageVector,
    title: String,
    badge: String?,
    origin: SecondarySharedOrigin? = null,
    onClick: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val rowContent: @Composable (Modifier) -> Unit = { titleMod ->
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .background(colors.surface)
                .pressClickable(onClick = onClick)
                .padding(horizontal = 14.dp, vertical = 14.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(icon, contentDescription = null, tint = colors.fgMuted, modifier = Modifier.size(20.dp))
            Spacer(modifier = Modifier.width(12.dp))
            Box(modifier = Modifier.weight(1f)) {
                Text(title, fontSize = 15.sp, color = colors.fg, modifier = titleMod)
            }
            if (!badge.isNullOrBlank()) {
                Text(badge, fontSize = 12.sp, color = colors.fgFaint, modifier = Modifier.padding(end = 4.dp))
            }
            Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null, tint = colors.fgFaint)
        }
    }
    if (origin != null) {
        SharedCardOriginContainer(
            origin = origin,
            shape = RoundedCornerShape(origin.cornerRadius),
            content = rowContent,
        )
    } else {
        rowContent(Modifier)
    }
}

@Composable
fun OneHandedSettingsScreen(
    vm: SettingsViewModel,
    onBack: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val config by vm.oneHandedConfig.collectAsState()
    val ui by vm.ui.collectAsState()

    SettingsPageScaffold(
        title = "单手模式",
        ui = ui,
        onBack = {
            vm.clearFeedback()
            onBack()
        },
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .navigationBarsPadding()
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            OneHandedPreviewCard(config = config)

            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = colors.surface,
                border = BorderStroke(0.5.dp, colors.line),
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(
                        modifier = Modifier.weight(1f),
                        verticalArrangement = Arrangement.spacedBy(3.dp),
                    ) {
                        Text(
                            text = "启用单手模式",
                            fontWeight = FontWeight.Medium,
                            fontSize = 15.sp,
                            color = colors.fg,
                        )
                        Text(
                            text = "将主页菜单键、各页面返回键及悬浮操作统一收拢到单侧竖排，贴合拇指自然触达区",
                            fontSize = 12.5.sp,
                            lineHeight = 18.sp,
                            color = colors.fgMuted,
                        )
                    }
                    Spacer(modifier = Modifier.width(12.dp))
                    Switch(
                        checked = config.enabled,
                        onCheckedChange = { vm.setOneHandedEnabled(it) },
                    )
                }
            }

            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .alpha(if (config.enabled) 1f else 0.72f),
                shape = RoundedCornerShape(18.dp),
                color = colors.surface,
                border = BorderStroke(0.5.dp, colors.line),
            ) {
                Column(modifier = Modifier.padding(14.dp)) {
                    Text(
                        text = "悬浮位置",
                        fontWeight = FontWeight.Medium,
                        fontSize = 14.sp,
                        color = colors.fg,
                    )
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = "根据常用握持手势，选择控件竖排悬浮在左下角或右下角",
                        fontSize = 12.sp,
                        color = colors.fgMuted,
                    )
                    Spacer(modifier = Modifier.height(10.dp))
                    WhitzConnectedRadioGroup(
                        options = listOf(
                            OneHandedSide.LEFT to "左下角",
                            OneHandedSide.RIGHT to "右下角",
                        ),
                        selected = config.side,
                        onSelect = { vm.setOneHandedSide(it) },
                    )
                }
            }

            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = colors.surface.copy(alpha = 0.7f),
                border = BorderStroke(0.5.dp, colors.line),
            ) {
                Column(
                    modifier = Modifier.padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Text(
                        text = "交互说明",
                        fontWeight = FontWeight.Medium,
                        fontSize = 13.5.sp,
                        color = colors.fg,
                    )
                    Text(
                        text = "• 默认不主动开启，随时可在此开关或切换左右侧。\n• 竖排悬浮栏已抬升至拇指热区，避开底部系统导航栏与聊天输入框。\n• 主页侧栏将自动切换为「对话列表在上、按钮区固定在底部」，设置等子页面同时保留顶部原有按钮。",
                        fontSize = 12.5.sp,
                        lineHeight = 19.sp,
                        color = colors.fgMuted,
                    )
                }
            }
            Spacer(modifier = Modifier.height(24.dp))
        }
    }
}

@Composable
private fun OneHandedPreviewCard(config: OneHandedConfig) {
    val colors = LocalWhitzColors.current
    val primary = MaterialTheme.colorScheme.primary
    val onPrimary = MaterialTheme.colorScheme.onPrimary

    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(18.dp),
        color = colors.surface,
        border = BorderStroke(0.5.dp, colors.line),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(vertical = 18.dp, horizontal = 16.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            // Minimalist phone silhouette showing live control placement & thumb zone
            Box(
                modifier = Modifier
                    .width(126.dp)
                    .height(212.dp)
                    .clip(RoundedCornerShape(22.dp))
                    .background(colors.canvas)
                    .border(1.5.dp, colors.lineStrong, RoundedCornerShape(22.dp)),
            ) {
                // Soft thumb-reach arc highlight when enabled
                if (config.enabled) {
                    Canvas(modifier = Modifier.fillMaxSize()) {
                        val centerX = if (config.side == OneHandedSide.LEFT) 0f else size.width
                        val centerY = size.height * 0.76f
                        val radius = size.width * 0.85f
                        drawCircle(
                            brush = Brush.radialGradient(
                                colors = listOf(
                                    primary.copy(alpha = if (colors.isDark) 0.22f else 0.12f),
                                    Color.Transparent,
                                ),
                                center = Offset(centerX, centerY),
                                radius = radius,
                            ),
                            radius = radius,
                            center = Offset(centerX, centerY),
                        )
                    }
                }

                // Top status / header bar preview
                Row(
                    modifier = Modifier
                        .align(Alignment.TopCenter)
                        .fillMaxWidth()
                        .padding(horizontal = 10.dp, vertical = 12.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    if (!config.enabled) {
                        Box(
                            modifier = Modifier
                                .size(14.dp)
                                .clip(CircleShape)
                                .background(primary),
                        )
                    } else {
                        Spacer(modifier = Modifier.size(14.dp))
                    }
                    Box(
                        modifier = Modifier
                            .width(34.dp)
                            .height(6.dp)
                            .clip(CircleShape)
                            .background(colors.lineStrong),
                    )
                    if (!config.enabled) {
                        Box(
                            modifier = Modifier
                                .size(14.dp)
                                .clip(CircleShape)
                                .background(colors.lineStrong),
                        )
                    } else {
                        Spacer(modifier = Modifier.size(14.dp))
                    }
                }

                // Mock content lines
                Column(
                    modifier = Modifier
                        .align(Alignment.Center)
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth(0.75f)
                            .height(8.dp)
                            .clip(CircleShape)
                            .background(colors.surface),
                    )
                    Box(
                        modifier = Modifier
                            .fillMaxWidth(0.55f)
                            .height(8.dp)
                            .clip(CircleShape)
                            .background(colors.surface),
                    )
                }

                // Floating vertical dock preview in thumb zone (raised above bottom composer/nav)
                if (config.enabled) {
                    Column(
                        modifier = Modifier
                            .align(
                                if (config.side == OneHandedSide.LEFT) {
                                    Alignment.BottomStart
                                } else {
                                    Alignment.BottomEnd
                                },
                            )
                            .padding(horizontal = 8.dp)
                            .padding(bottom = 36.dp),
                        verticalArrangement = Arrangement.spacedBy(5.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        Box(
                            modifier = Modifier
                                .size(14.dp)
                                .clip(CircleShape)
                                .background(colors.surface)
                                .border(0.8.dp, colors.lineStrong, CircleShape),
                        )
                        Box(
                            modifier = Modifier
                                .size(14.dp)
                                .clip(CircleShape)
                                .background(colors.surface)
                                .border(0.8.dp, colors.lineStrong, CircleShape),
                        )
                        Box(
                            modifier = Modifier
                                .size(15.dp)
                                .clip(CircleShape)
                                .background(primary),
                            contentAlignment = Alignment.Center,
                        ) {
                            Box(
                                modifier = Modifier
                                    .size(5.dp)
                                    .clip(CircleShape)
                                    .background(onPrimary),
                            )
                        }
                    }
                }

                // Bottom composer / nav bar placeholder
                Box(
                    modifier = Modifier
                        .align(Alignment.BottomCenter)
                        .padding(horizontal = 12.dp, vertical = 10.dp)
                        .fillMaxWidth()
                        .height(14.dp)
                        .clip(CircleShape)
                        .background(colors.surface),
                )
            }

            Spacer(modifier = Modifier.height(12.dp))
            Text(
                text = when {
                    !config.enabled -> "当前为标准布局（按钮位于顶部）"
                    config.side == OneHandedSide.LEFT -> "单手模式已开启 · 左下角拇指热区竖排悬浮"
                    else -> "单手模式已开启 · 右下角拇指热区竖排悬浮"
                },
                fontSize = 12.5.sp,
                color = colors.fgMuted,
            )
        }
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
fun ProfileSettingsScreen(
    vm: SettingsViewModel,
    onOpenPassword: () -> Unit,
    onBack: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val secondaryNav = LocalSecondaryPageNavigator.current
    val user by vm.user.collectAsState()
    val ui by vm.ui.collectAsState()

    var displayName by remember(user?.id) { mutableStateOf(user?.displayName ?: "") }
    var bio by remember(user?.id) { mutableStateOf(user?.bio ?: "") }
    var gender by remember(user?.id) { mutableStateOf(user?.gender ?: "") }
    var birthday by remember(user?.id) { mutableStateOf(user?.birthday ?: "") }
    var phone by remember(user?.id) { mutableStateOf(user?.phone ?: "") }
    var location by remember(user?.id) { mutableStateOf(user?.location ?: "") }
    var occupation by remember(user?.id) { mutableStateOf(user?.occupation ?: "") }
    var website by remember(user?.id) { mutableStateOf(user?.website ?: "") }
    var language by remember(user?.id) { mutableStateOf(user?.preferredLanguage ?: "zh-CN") }
    var timezone by remember(user?.id) { mutableStateOf(user?.timezone ?: "Asia/Shanghai") }
    var pendingCropUri by remember { mutableStateOf<android.net.Uri?>(null) }
    var profileConsentDialogOpen by remember { mutableStateOf(false) }
    var shareSensitiveConsentDialogOpen by remember { mutableStateOf(false) }
    var languagePickerOpen by remember { mutableStateOf(false) }
    var timezonePickerOpen by remember { mutableStateOf(false) }

    val avatarPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) pendingCropUri = uri
    }

    pendingCropUri?.let { uri ->
        AvatarCropDialog(
            imageUri = uri,
            title = "裁剪个人头像",
            onConfirm = { dataUrl ->
                pendingCropUri = null
                vm.uploadAvatarDataUrl(dataUrl)
            },
            onDismiss = { pendingCropUri = null },
        )
    }

    if (profileConsentDialogOpen) {
        AlertDialog(
            onDismissRequest = { profileConsentDialogOpen = false },
            containerColor = colors.canvas,
            title = { Text("允许 AI 参考个人资料？", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = {
                Text(
                    "开启后，AI 助理在对话中将参考你的昵称、语言偏好、时区、职业、所在地、性别与个人简介，以提供更贴合的回复。邮箱、手机号、生日等敏感隐私绝不会被注入。",
                    fontSize = 13.sp,
                    color = colors.fgMuted,
                )
            },
            dismissButton = { TextButton(onClick = { profileConsentDialogOpen = false }) { Text("暂不开启") } },
            confirmButton = {
                Button(
                    onClick = {
                        profileConsentDialogOpen = false
                        vm.toggleProfileContext(true)
                    },
                    shapes = ButtonDefaults.shapesFor(36.dp),
                ) { Text("同意并开启") }
            },
        )
    }

    if (shareSensitiveConsentDialogOpen) {
        AlertDialog(
            onDismissRequest = { shareSensitiveConsentDialogOpen = false },
            containerColor = colors.canvas,
            title = { Text("开启分享前 AI 敏感信息检测", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = {
                Text(
                    "开启后，每次生成对话只读分享链接前，系统会将您勾选的对话上下文打包发送给 AI 模型，自动识别可能包含的密钥凭据、个人隐私（手机号、身份证号、地址等）及内部机密。\n\n计费说明：每次检测会发起一次独立的 AI 模型调用，并按实际消耗的 Token 正常计费（扣减您的可用额度/积分）。检出风险后，您仍可选择确认继续分享。",
                    fontSize = 13.sp,
                    color = colors.fgMuted,
                )
            },
            dismissButton = { TextButton(onClick = { shareSensitiveConsentDialogOpen = false }) { Text("暂不开启") } },
            confirmButton = {
                Button(
                    onClick = {
                        shareSensitiveConsentDialogOpen = false
                        vm.toggleShareSensitiveCheck(enabled = true, acknowledgedBilling = true)
                    },
                    shapes = ButtonDefaults.shapesFor(36.dp),
                ) { Text("知晓额外计费并开启") }
            },
        )
    }

    if (languagePickerOpen) {
        val options = listOf(
            "zh-CN" to "简体中文 (zh-CN)",
            "zh-TW" to "繁體中文 (zh-TW)",
            "en-US" to "English (en-US)",
            "ja-JP" to "日本語 (ja-JP)",
        )
        AlertDialog(
            onDismissRequest = { languagePickerOpen = false },
            containerColor = colors.canvas,
            title = { Text("选择偏好语言", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = {
                Column {
                    options.forEach { (code, label) ->
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(10.dp))
                                .clickable {
                                    language = code
                                    languagePickerOpen = false
                                }
                                .padding(vertical = 8.dp, horizontal = 6.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            RadioButton(selected = language == code, onClick = {
                                language = code
                                languagePickerOpen = false
                            })
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(label, fontSize = 14.sp, color = colors.fg)
                        }
                    }
                }
            },
            confirmButton = { TextButton(onClick = { languagePickerOpen = false }) { Text("关闭") } },
        )
    }

    if (timezonePickerOpen) {
        val options = listOf(
            "Asia/Shanghai" to "北京时间 (Asia/Shanghai)",
            "Asia/Tokyo" to "东京 (Asia/Tokyo)",
            "Asia/Singapore" to "新加坡 (Asia/Singapore)",
            "America/New_York" to "纽约 (America/New_York)",
            "America/Los_Angeles" to "洛杉矶 (America/Los_Angeles)",
            "Europe/London" to "伦敦 (Europe/London)",
            "UTC" to "协调世界时 (UTC)",
        )
        AlertDialog(
            onDismissRequest = { timezonePickerOpen = false },
            containerColor = colors.canvas,
            title = { Text("选择时区", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = {
                Column(modifier = Modifier.verticalScroll(rememberScrollState())) {
                    options.forEach { (tz, label) ->
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(10.dp))
                                .clickable {
                                    timezone = tz
                                    timezonePickerOpen = false
                                }
                                .padding(vertical = 8.dp, horizontal = 6.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            RadioButton(selected = timezone == tz, onClick = {
                                timezone = tz
                                timezonePickerOpen = false
                            })
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(label, fontSize = 14.sp, color = colors.fg)
                        }
                    }
                }
            },
            confirmButton = { TextButton(onClick = { timezonePickerOpen = false }) { Text("关闭") } },
        )
    }

    SettingsPageScaffold(
        title = "个人资料",
        ui = ui,
        onBack = {
            vm.clearFeedback()
            onBack()
        },
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .navigationBarsPadding()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                val userAvatarUrl = vm.resolveAssetUrl(user?.avatarUrl)
                if (!userAvatarUrl.isNullOrBlank()) {
                    AsyncImage(
                        model = userAvatarUrl,
                        contentDescription = "头像",
                        contentScale = ContentScale.Crop,
                        modifier = Modifier.size(64.dp).clip(CircleShape),
                    )
                } else {
                    Box(
                        modifier = Modifier.size(64.dp).clip(CircleShape).background(MaterialTheme.colorScheme.primary),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(
                            (user?.displayName?.firstOrNull() ?: 'U').uppercase(),
                            color = MaterialTheme.colorScheme.onPrimary,
                            fontSize = 22.sp,
                            fontWeight = FontWeight.Bold,
                        )
                    }
                }
                OutlinedButton(
                    onClick = { avatarPicker.launch("image/*") },
                    shapes = ButtonDefaults.shapesFor(40.dp),
                ) { Text("更换头像") }
                if (!user?.avatarUrl.isNullOrBlank()) {
                    TextButton(onClick = { vm.deleteAvatar() }) { Text("移除", color = colors.danger) }
                }
                if (user?.role == "admin") {
                    Surface(shape = RoundedCornerShape(999.dp), color = colors.active) {
                        Text(
                            text = "管理员",
                            fontSize = 11.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = MaterialTheme.colorScheme.primary,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                        )
                    }
                }
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(14.dp))
                    .background(colors.surface)
                    .padding(14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("允许 AI 读取个人资料上下文", fontWeight = FontWeight.Medium, fontSize = 14.sp, color = colors.fg)
                    Text("开启后对话将参考你的职业、地区、语言偏好等资料", fontSize = 12.sp, color = colors.fgMuted)
                    if (user?.profileContextEnabled == true && !user?.profileContextConsentedAt.isNullOrBlank()) {
                        Text(
                            text = "授权时间：${user?.profileContextConsentedAt}",
                            fontSize = 11.sp,
                            color = colors.fgFaint,
                        )
                    }
                }
                Switch(
                    checked = user?.profileContextEnabled == true,
                    onCheckedChange = { next ->
                        if (next && user?.profileContextEnabled != true) {
                            profileConsentDialogOpen = true
                        } else {
                            vm.toggleProfileContext(next)
                        }
                    },
                )
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(14.dp))
                    .background(colors.surface)
                    .padding(14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("分享前 AI 敏感信息检测", fontWeight = FontWeight.Medium, fontSize = 14.sp, color = colors.fg)
                    Text("手动开启后，每次分享前将打包上下文调用 AI 检测隐私/风险（产生额外模型计费）", fontSize = 12.sp, color = colors.fgMuted)
                }
                Switch(
                    checked = user?.shareSensitiveCheckEnabled == true,
                    onCheckedChange = { next ->
                        if (next && user?.shareSensitiveCheckEnabled != true) {
                            shareSensitiveConsentDialogOpen = true
                        } else {
                            vm.toggleShareSensitiveCheck(enabled = false, acknowledgedBilling = false)
                        }
                    },
                )
            }

            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(14.dp),
                color = colors.surface,
                border = BorderStroke(0.5.dp, colors.line),
            ) {
                SettingsMenuRow(
                    icon = Icons.Default.Lock,
                    title = "修改密码",
                    badge = null,
                    origin = SecondarySharedOrigin.PROFILE_PASSWORD,
                ) {
                    vm.clearFeedback()
                    onOpenPassword()
                }
            }

            WhitzTextField(value = displayName, onValueChange = { displayName = it }, label = "昵称", modifier = Modifier.fillMaxWidth())
            WhitzTextField(value = bio, onValueChange = { bio = it }, label = "个人简介", singleLine = false, maxLines = 3, modifier = Modifier.fillMaxWidth())
            WhitzTextField(value = gender, onValueChange = { gender = it }, label = "性别", modifier = Modifier.fillMaxWidth())
            WhitzTextField(value = birthday, onValueChange = { birthday = it }, label = "生日 (YYYY-MM-DD)", modifier = Modifier.fillMaxWidth())
            WhitzTextField(value = phone, onValueChange = { phone = it }, label = "手机号", modifier = Modifier.fillMaxWidth())
            WhitzTextField(value = location, onValueChange = { location = it }, label = "所在地", modifier = Modifier.fillMaxWidth())
            WhitzTextField(value = occupation, onValueChange = { occupation = it }, label = "职业", modifier = Modifier.fillMaxWidth())
            WhitzTextField(value = website, onValueChange = { website = it }, label = "个人网站", modifier = Modifier.fillMaxWidth())
            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(14.dp))
                    .clickable { languagePickerOpen = true },
                shape = RoundedCornerShape(14.dp),
                color = colors.surface,
                border = BorderStroke(0.5.dp, colors.line),
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 13.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text("偏好语言", fontSize = 14.sp, color = colors.fgMuted, modifier = Modifier.weight(1f))
                    Text(language, fontSize = 14.sp, fontWeight = FontWeight.Medium, color = colors.fg)
                    Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null, tint = colors.fgFaint)
                }
            }
            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(14.dp))
                    .clickable { timezonePickerOpen = true },
                shape = RoundedCornerShape(14.dp),
                color = colors.surface,
                border = BorderStroke(0.5.dp, colors.line),
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 13.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text("时区", fontSize = 14.sp, color = colors.fgMuted, modifier = Modifier.weight(1f))
                    Text(timezone, fontSize = 14.sp, fontWeight = FontWeight.Medium, color = colors.fg)
                    Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, contentDescription = null, tint = colors.fgFaint)
                }
            }

            Button(
                onClick = {
                    vm.updateProfile(displayName, bio, gender, birthday, phone, location, occupation, website, language, timezone)
                },
                shapes = ButtonDefaults.shapesFor(48.dp),
                enabled = !ui.loading && displayName.isNotBlank(),
                modifier = Modifier.fillMaxWidth().height(48.dp),
            ) {
                Text(if (ui.loading) "保存中..." else "保存个人资料")
            }
        }
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
fun PasswordSettingsScreen(
    vm: SettingsViewModel,
    onBack: () -> Unit,
) {
    val ui by vm.ui.collectAsState()
    var current by remember { mutableStateOf("") }
    var next by remember { mutableStateOf("") }
    var confirm by remember { mutableStateOf("") }

    SettingsPageScaffold(
        title = "修改密码",
        ui = ui,
        onBack = {
            vm.clearFeedback()
            onBack()
        },
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .navigationBarsPadding()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            WhitzTextField(
                value = current,
                onValueChange = { current = it },
                label = "当前密码",
                visualTransformation = PasswordVisualTransformation(),
                modifier = Modifier.fillMaxWidth(),
            )
            WhitzTextField(
                value = next,
                onValueChange = { next = it },
                label = "新密码（至少 8 位）",
                visualTransformation = PasswordVisualTransformation(),
                modifier = Modifier.fillMaxWidth(),
            )
            WhitzTextField(
                value = confirm,
                onValueChange = { confirm = it },
                label = "确认新密码",
                visualTransformation = PasswordVisualTransformation(),
                modifier = Modifier.fillMaxWidth(),
            )
            Button(
                onClick = {
                    if (next != confirm) return@Button
                    vm.updatePassword(current, next)
                },
                shapes = ButtonDefaults.shapesFor(48.dp),
                enabled = !ui.loading && current.isNotBlank() && next.length >= 8 && next == confirm,
                modifier = Modifier.fillMaxWidth().height(48.dp),
            ) {
                Text("更新密码")
            }
        }
    }
}

@Composable
fun LibrarySettingsScreen(
    vm: SettingsViewModel,
    onBack: () -> Unit,
) {
    val ui by vm.ui.collectAsState()
    val navBottom = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()

    LaunchedEffect(Unit) { vm.library.loadFiles() }

    SettingsPageScaffold(
        title = "资料库",
        ui = ui,
        onBack = {
            vm.clearFeedback()
            onBack()
        },
    ) {
        LibraryPane(
            controller = vm.library,
            bottomPadding = navBottom + 24.dp,
            modifier = Modifier.fillMaxSize(),
        )
    }
}

@Composable
fun MemorySettingsScreen(
    vm: SettingsViewModel,
    onOpenAddMemory: () -> Unit,
    onBack: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val ui by vm.ui.collectAsState()
    val navBottom = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
    var searchQuery by remember { mutableStateOf("") }
    var showCreateColDialog by remember { mutableStateOf(false) }
    var newColName by remember { mutableStateOf("") }
    var newColSlug by remember { mutableStateOf("") }
    var newColDesc by remember { mutableStateOf("") }
    var newColLimit by remember { mutableStateOf("12000") }
    var editColTarget by remember { mutableStateOf<com.glassous.whitz.core.model.MemoryCollection?>(null) }
    var editEntryTarget by remember { mutableStateOf<com.glassous.whitz.core.model.MemoryEntry?>(null) }
    var confirmClearTarget by remember { mutableStateOf<String?>(null) }
    var showClearDialog by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) { vm.loadMemory() }

    if (showCreateColDialog) {
        AlertDialog(
            onDismissRequest = { showCreateColDialog = false },
            containerColor = colors.canvas,
            title = { Text("新建记忆集", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    WhitzTextField(
                        value = newColName,
                        onValueChange = { newColName = it },
                        label = "名称（如：项目A、阅读笔记）",
                        modifier = Modifier.fillMaxWidth(),
                    )
                    WhitzTextField(
                        value = newColSlug,
                        onValueChange = { newColSlug = it },
                        label = "英文标识 slug（可选）",
                        modifier = Modifier.fillMaxWidth(),
                    )
                    WhitzTextField(
                        value = newColDesc,
                        onValueChange = { newColDesc = it },
                        label = "简介（可选，便于 AI 归类）",
                        modifier = Modifier.fillMaxWidth(),
                    )
                    WhitzTextField(
                        value = newColLimit,
                        onValueChange = { newColLimit = it.filter { ch -> ch.isDigit() } },
                        label = "字符上限（默认 12000）",
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        vm.createMemoryCollection(
                            name = newColName,
                            slug = newColSlug,
                            description = newColDesc,
                            charLimit = newColLimit.toIntOrNull() ?: 12000,
                        ) {
                            newColName = ""
                            newColSlug = ""
                            newColDesc = ""
                            newColLimit = "12000"
                            showCreateColDialog = false
                        }
                    },
                    enabled = newColName.isNotBlank(),
                ) { Text("创建") }
            },
            dismissButton = {
                TextButton(onClick = { showCreateColDialog = false }) { Text("取消") }
            },
        )
    }

    editColTarget?.let { col ->
        var colName by remember(col.id) { mutableStateOf(col.name) }
        var colDesc by remember(col.id) { mutableStateOf(col.description) }
        var colLimit by remember(col.id) { mutableStateOf(col.charLimit.toString()) }
        AlertDialog(
            onDismissRequest = { editColTarget = null },
            containerColor = colors.canvas,
            title = { Text("编辑记忆集", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    WhitzTextField(value = colName, onValueChange = { colName = it }, label = "名称", modifier = Modifier.fillMaxWidth())
                    WhitzTextField(value = colDesc, onValueChange = { colDesc = it }, label = "简介", modifier = Modifier.fillMaxWidth())
                    WhitzTextField(
                        value = colLimit,
                        onValueChange = { colLimit = it.filter { ch -> ch.isDigit() } },
                        label = "字符上限",
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
            },
            dismissButton = { TextButton(onClick = { editColTarget = null }) { Text("取消") } },
            confirmButton = {
                TextButton(
                    enabled = colName.isNotBlank(),
                    onClick = {
                        vm.updateMemoryCollection(
                            id = col.id,
                            name = colName,
                            description = colDesc,
                            charLimit = colLimit.toIntOrNull() ?: col.charLimit,
                        ) { editColTarget = null }
                    },
                ) { Text("保存") }
            },
        )
    }

    editEntryTarget?.let { entry ->
        var eTitle by remember(entry.id) { mutableStateOf(entry.title) }
        var eContent by remember(entry.id) { mutableStateOf(entry.content) }
        var eTags by remember(entry.id) { mutableStateOf(entry.tags.joinToString(", ")) }
        var eTarget by remember(entry.id) { mutableStateOf(entry.target ?: "memory") }
        val cols = ui.memory?.collections.orEmpty()
        AlertDialog(
            onDismissRequest = { editEntryTarget = null },
            containerColor = colors.canvas,
            title = { Text("编辑记忆条目", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = {
                Column(
                    modifier = Modifier.verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    if (cols.isNotEmpty()) {
                        LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            items(cols, key = { it.id }) { c ->
                                FilterChip(
                                    selected = eTarget == c.slug,
                                    onClick = { eTarget = c.slug },
                                    label = { Text(c.name) },
                                )
                            }
                        }
                    }
                    WhitzTextField(value = eTitle, onValueChange = { eTitle = it }, label = "标题（可选）", modifier = Modifier.fillMaxWidth())
                    WhitzTextField(
                        value = eContent,
                        onValueChange = { eContent = it },
                        label = "记忆内容",
                        singleLine = false,
                        maxLines = 5,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    WhitzTextField(value = eTags, onValueChange = { eTags = it }, label = "标签（逗号分隔）", modifier = Modifier.fillMaxWidth())
                }
            },
            dismissButton = { TextButton(onClick = { editEntryTarget = null }) { Text("取消") } },
            confirmButton = {
                TextButton(
                    enabled = eContent.isNotBlank(),
                    onClick = {
                        val parsedTags = eTags.split(",", "，").map { it.trim() }.filter { it.isNotEmpty() }.distinct()
                        vm.updateMemoryEntry(
                            id = entry.id,
                            content = eContent,
                            title = eTitle,
                            target = eTarget,
                            tags = parsedTags,
                        ) { editEntryTarget = null }
                    },
                ) { Text("保存") }
            },
        )
    }

    if (showClearDialog) {
        AlertDialog(
            onDismissRequest = { showClearDialog = false },
            containerColor = colors.canvas,
            title = { Text("确认清空记忆？", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = {
                Text(
                    if (confirmClearTarget != null) "确定要清空当前选中记忆集中的所有条目吗？此操作不可撤销。"
                    else "确定要清空全部记忆条目吗？此操作不可撤销。",
                    color = colors.fgMuted,
                )
            },
            dismissButton = { TextButton(onClick = { showClearDialog = false }) { Text("取消") } },
            confirmButton = {
                Button(
                    onClick = {
                        vm.clearAllMemory(confirmClearTarget)
                        showClearDialog = false
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = colors.danger),
                ) { Text("确认清空") }
            },
        )
    }

    SettingsPageScaffold(
        title = "记忆集管理",
        ui = ui,
        onBack = {
            vm.clearFeedback()
            vm.clearMemorySearch()
            onBack()
        },
    ) {
        val mem = ui.memory
        Column(modifier = Modifier.fillMaxSize().padding(horizontal = 16.dp)) {
            if (mem != null) {
                val activeCol = ui.selectedMemoryCollection?.let { slug ->
                    mem.collections.firstOrNull { it.slug == slug }
                }
                val filteredEntries = if (ui.selectedMemoryCollection == null) {
                    mem.entries
                } else {
                    mem.entries.filter { (it.target ?: "memory") == ui.selectedMemoryCollection }
                }

                Spacer(modifier = Modifier.height(8.dp))
                Row(
                    modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(colors.surface).padding(12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                        ) {
                            Text("启用长期记忆集", fontWeight = FontWeight.Medium, fontSize = 14.sp, color = colors.fg)
                            val pinnedCnt = mem.pinnedCount ?: mem.entries.count { it.isPinned }
                            val pinnedLim = mem.pinnedLimit ?: 10
                            Box(
                                modifier = Modifier
                                    .clip(RoundedCornerShape(999.dp))
                                    .background(MaterialTheme.colorScheme.primary.copy(alpha = 0.12f))
                                    .padding(horizontal = 7.dp, vertical = 2.dp),
                            ) {
                                Text(
                                    text = "L0 常驻 $pinnedCnt/$pinnedLim",
                                    fontSize = 10.5.sp,
                                    fontWeight = FontWeight.Medium,
                                    color = MaterialTheme.colorScheme.primary,
                                )
                            }
                        }
                        val totalChars = mem.totalCharCount ?: mem.charCount ?: 0
                        val totalLimit = mem.totalCharLimit ?: mem.charLimit ?: 0
                        Text(
                            text = if (totalLimit > 0) {
                                "${mem.collections.size} 个记忆集 · ${mem.entries.size} 条 · $totalChars / $totalLimit 字符"
                            } else {
                                "${mem.collections.size} 个记忆集 · ${mem.entries.size} 条 · $totalChars 字符"
                            },
                            fontSize = 12.sp,
                            color = colors.fgMuted,
                        )
                        if (totalLimit > 0) {
                            LinearProgressIndicator(
                                progress = { (totalChars.toFloat() / totalLimit.toFloat()).coerceIn(0f, 1f) },
                                modifier = Modifier.fillMaxWidth().height(4.dp).clip(RoundedCornerShape(999.dp)),
                                color = MaterialTheme.colorScheme.primary,
                                trackColor = colors.canvas,
                            )
                        }
                    }
                    Switch(checked = mem.memoryEnabled, onCheckedChange = { vm.updateMemorySettings(enabled = it) })
                }
                Spacer(modifier = Modifier.height(8.dp))
                Row(
                    modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(colors.surface).padding(12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("写入记忆前需要确认", fontWeight = FontWeight.Medium, fontSize = 14.sp, color = colors.fg)
                        Text("关闭时 AI 可直接写入与修改记忆；开启后需你批准", fontSize = 12.sp, color = colors.fgMuted)
                    }
                    Switch(checked = mem.memoryRequireConfirm, onCheckedChange = { vm.updateMemorySettings(requireConfirm = it) })
                }
                Spacer(modifier = Modifier.height(8.dp))
                Row(
                    modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(colors.surface).padding(12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("定时任务不参考记忆", fontWeight = FontWeight.Medium, fontSize = 14.sp, color = colors.fg)
                        Text("默认关闭：定时任务可只读参考记忆；开启后将完全忽略长期记忆", fontSize = 12.sp, color = colors.fgMuted)
                    }
                    Switch(checked = mem.scheduleSkipMemory, onCheckedChange = { vm.updateMemorySettings(scheduleSkipMemory = it) })
                }
                Spacer(modifier = Modifier.height(10.dp))

                // Collections horizontal chips
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text("记忆集 (${mem.collections.size})", fontWeight = FontWeight.SemiBold, fontSize = 13.sp, color = colors.fg)
                    TextButton(onClick = { showCreateColDialog = true }) { Text("+ 新建集") }
                }
                LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    item {
                        FilterChip(
                            selected = ui.selectedMemoryCollection == null,
                            onClick = { vm.selectMemoryCollection(null) },
                            label = { Text("全部 (${mem.entries.size})") },
                        )
                    }
                    items(mem.collections, key = { it.id }) { col ->
                        FilterChip(
                            selected = ui.selectedMemoryCollection == col.slug,
                            onClick = { vm.selectMemoryCollection(col.slug) },
                            label = { Text("${col.name} (${col.entryCount})") },
                        )
                    }
                }
                if (activeCol != null) {
                    Spacer(modifier = Modifier.height(6.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(colors.surface).padding(horizontal = 12.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                            Text(activeCol.name, fontWeight = FontWeight.Medium, fontSize = 13.sp, color = colors.fg)
                            if (activeCol.description.isNotBlank()) {
                                Text(activeCol.description, fontSize = 11.sp, color = colors.fgMuted, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            }
                            if (activeCol.charLimit > 0) {
                                Text("${activeCol.charCount} / ${activeCol.charLimit} 字符", fontSize = 10.5.sp, color = colors.fgFaint)
                                LinearProgressIndicator(
                                    progress = { (activeCol.charCount.toFloat() / activeCol.charLimit.toFloat()).coerceIn(0f, 1f) },
                                    modifier = Modifier.fillMaxWidth().height(3.dp).clip(RoundedCornerShape(999.dp)),
                                    color = MaterialTheme.colorScheme.primary,
                                    trackColor = colors.canvas,
                                )
                            }
                        }
                        TextButton(onClick = { editColTarget = activeCol }) { Text("编辑") }
                        TextButton(onClick = { vm.toggleMemoryCollection(activeCol.id, !activeCol.enabled) }) {
                            Text(if (activeCol.enabled) "暂停" else "启用")
                        }
                        if (activeCol.kind != "system") {
                            TextButton(onClick = { vm.deleteMemoryCollection(activeCol.id) }) {
                                Text("删集", color = colors.danger)
                            }
                        }
                    }
                }

                Spacer(modifier = Modifier.height(8.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    WhitzTextField(
                        value = searchQuery,
                        onValueChange = {
                            searchQuery = it
                            if (it.isBlank()) vm.clearMemorySearch()
                        },
                        label = "RAG 语义 / 关键词检索记忆",
                        singleLine = true,
                        modifier = Modifier.weight(1f),
                    )
                    TextButton(onClick = { vm.searchMemory(searchQuery) }) {
                        Text(if (ui.memorySearching) "..." else "检索")
                    }
                }

                Spacer(modifier = Modifier.height(6.dp))
                Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                    val titleText = if (ui.memorySearchResults != null) {
                        "检索命中 (${ui.memorySearchResults!!.size})"
                    } else {
                        "已存记忆 (${filteredEntries.size})"
                    }
                    Text(titleText, fontWeight = FontWeight.SemiBold, fontSize = 14.sp, color = colors.fg)
                    Row {
                        SharedCardOriginContainer(
                            origin = SecondarySharedOrigin.MEMORY_ADD,
                            shape = RoundedCornerShape(20.dp),
                        ) { _ ->
                            TextButton(onClick = {
                                vm.clearFeedback()
                                onOpenAddMemory()
                            }) { Text("新增") }
                        }
                        if (filteredEntries.isNotEmpty()) {
                            TextButton(onClick = {
                                confirmClearTarget = activeCol?.id
                                showClearDialog = true
                            }) { Text("清空", color = colors.danger) }
                        }
                    }
                }

                LazyColumn(
                    contentPadding = PaddingValues(bottom = navBottom + 24.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                    modifier = Modifier.weight(1f),
                ) {
                    val searchHits = ui.memorySearchResults
                    if (searchHits != null) {
                        items(searchHits, key = { "hit-${it.id}" }) { hit ->
                            Row(
                                modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(colors.surface).padding(12.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Column(modifier = Modifier.weight(1f)) {
                                    Text(
                                        "${hit.collectionName.ifBlank { hit.target }} · ${String.format("%.3f", hit.score)}",
                                        fontSize = 11.sp,
                                        color = MaterialTheme.colorScheme.primary,
                                    )
                                    if (hit.title.isNotBlank()) {
                                        Text(hit.title, fontWeight = FontWeight.Medium, fontSize = 13.sp, color = colors.fg)
                                    }
                                    Text(hit.content, fontSize = 13.sp, color = colors.fg)
                                }
                                IconButton(onClick = { vm.deleteMemoryEntry(hit.id) }, modifier = Modifier.size(32.dp)) {
                                    Icon(Icons.Default.Delete, contentDescription = "删除", tint = colors.fgFaint, modifier = Modifier.size(16.dp))
                                }
                            }
                        }
                    } else {
                        items(mem.pending, key = { "p-${it.id}" }) { p ->
                            var editingPending by remember(p.id) { mutableStateOf(false) }
                            var pendingDraft by remember(p.id, p.content) { mutableStateOf(p.content) }
                            Column(
                                modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(colors.warningWeak).padding(12.dp),
                                verticalArrangement = Arrangement.spacedBy(6.dp),
                            ) {
                                Text("待确认 (${p.target ?: "memory"} · ${p.action})", fontWeight = FontWeight.SemiBold, fontSize = 12.sp, color = colors.warning)
                                if (editingPending) {
                                    WhitzTextField(
                                        value = pendingDraft,
                                        onValueChange = { pendingDraft = it },
                                        singleLine = false,
                                        maxLines = 4,
                                        modifier = Modifier.fillMaxWidth(),
                                    )
                                } else {
                                    Text(p.content, fontSize = 13.sp, color = colors.fg)
                                }
                                Row(horizontalArrangement = Arrangement.End, modifier = Modifier.fillMaxWidth()) {
                                    TextButton(onClick = { editingPending = !editingPending }) {
                                        Text(if (editingPending) "完成编辑" else "编辑")
                                    }
                                    TextButton(onClick = { vm.resolveMemoryPending(p.id, "reject") }) { Text("拒绝") }
                                    TextButton(onClick = {
                                        val edited = if (editingPending || pendingDraft != p.content) pendingDraft else null
                                        vm.resolveMemoryPending(p.id, "approve", content = edited)
                                    }) { Text("批准") }
                                }
                            }
                        }
                        items(filteredEntries, key = { it.id }) { e ->
                            val isPinning = ui.pinningMemoryId == e.id
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clip(RoundedCornerShape(14.dp))
                                    .background(colors.surface)
                                    .padding(12.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Column(
                                    modifier = Modifier.weight(1f),
                                    verticalArrangement = Arrangement.spacedBy(2.dp),
                                ) {
                                    Row(
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                                    ) {
                                        Text(
                                            e.collectionName ?: (e.target ?: "memory"),
                                            fontSize = 11.sp,
                                            color = colors.fgMuted,
                                        )
                                        if (e.isPinned) {
                                            Box(
                                                modifier = Modifier
                                                    .clip(RoundedCornerShape(6.dp))
                                                    .background(MaterialTheme.colorScheme.primary.copy(alpha = 0.14f))
                                                    .padding(horizontal = 6.dp, vertical = 1.dp),
                                            ) {
                                                Text(
                                                    text = "L0 常驻",
                                                    fontSize = 10.sp,
                                                    fontWeight = FontWeight.SemiBold,
                                                    color = MaterialTheme.colorScheme.primary,
                                                )
                                            }
                                        }
                                    }
                                    if (e.title.isNotBlank()) {
                                        Text(e.title, fontWeight = FontWeight.Medium, fontSize = 13.sp, color = colors.fg)
                                    }
                                    Text(e.content, fontSize = 13.sp, color = colors.fg)
                                    if (e.tags.isNotEmpty()) {
                                        FlowRow(
                                            horizontalArrangement = Arrangement.spacedBy(4.dp),
                                            verticalArrangement = Arrangement.spacedBy(4.dp),
                                        ) {
                                            e.tags.forEach { tag ->
                                                Surface(shape = RoundedCornerShape(6.dp), color = colors.canvas) {
                                                    Text(
                                                        text = "#$tag",
                                                        fontSize = 10.sp,
                                                        color = colors.fgMuted,
                                                        modifier = Modifier.padding(horizontal = 5.dp, vertical = 1.dp),
                                                    )
                                                }
                                            }
                                        }
                                    }
                                }
                                IconButton(onClick = { editEntryTarget = e }, modifier = Modifier.size(32.dp)) {
                                    Icon(Icons.Default.Edit, contentDescription = "编辑", tint = colors.fgFaint, modifier = Modifier.size(16.dp))
                                }
                                IconButton(
                                    onClick = { vm.togglePinMemoryEntry(e) },
                                    enabled = ui.pinningMemoryId == null,
                                    modifier = Modifier.size(32.dp),
                                ) {
                                    if (isPinning) {
                                        WhitzLoadingIndicator(size = 14.dp)
                                    } else {
                                        Icon(
                                            Icons.Default.PushPin,
                                            contentDescription = if (e.isPinned) "取消常驻核心" else "设为常驻核心",
                                            tint = if (e.isPinned) MaterialTheme.colorScheme.primary else colors.fgFaint,
                                            modifier = Modifier.size(16.dp),
                                        )
                                    }
                                }
                                IconButton(onClick = { vm.deleteMemoryEntry(e.id) }, modifier = Modifier.size(32.dp)) {
                                    Icon(Icons.Default.Delete, contentDescription = "删除", tint = colors.fgFaint, modifier = Modifier.size(16.dp))
                                }
                            }
                        }
                    }
                }
            } else if (ui.loading) {
                Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { WhitzLoadingIndicator() }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
fun AddMemoryScreen(
    vm: SettingsViewModel,
    onBack: () -> Unit,
) {
    val ui by vm.ui.collectAsState()
    val collections = ui.memory?.collections.orEmpty()
    var targetSlug by remember(ui.selectedMemoryCollection, collections) {
        mutableStateOf(ui.selectedMemoryCollection ?: collections.firstOrNull()?.slug ?: "memory")
    }
    var title by remember { mutableStateOf("") }
    var content by remember { mutableStateOf("") }
    var tagsRaw by remember { mutableStateOf("") }

    SettingsPageScaffold(
        title = "新增记忆",
        ui = ui,
        onBack = {
            vm.clearFeedback()
            onBack()
        },
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .navigationBarsPadding()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (collections.isNotEmpty()) {
                Text("目标记忆集", fontSize = 13.sp, fontWeight = FontWeight.Medium, color = LocalWhitzColors.current.fg)
                LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(collections, key = { it.id }) { col ->
                        FilterChip(
                            selected = targetSlug == col.slug,
                            onClick = { targetSlug = col.slug },
                            label = { Text(col.name) },
                        )
                    }
                }
            }
            WhitzTextField(
                value = title,
                onValueChange = { title = it },
                label = "标题（可选）",
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
            )
            WhitzTextField(
                value = content,
                onValueChange = { content = it },
                label = "记忆内容",
                singleLine = false,
                maxLines = 8,
                modifier = Modifier.fillMaxWidth(),
            )
            WhitzTextField(
                value = tagsRaw,
                onValueChange = { tagsRaw = it },
                label = "标签（可选，逗号分隔）",
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
            )
            Button(
                onClick = {
                    val tags = tagsRaw.split(",", "，").map { it.trim() }.filter { it.isNotEmpty() }.distinct()
                    vm.addMemoryEntry(content, target = targetSlug, title = title, tags = tags, onSuccess = onBack)
                },
                shapes = ButtonDefaults.shapesFor(48.dp),
                enabled = content.isNotBlank() && !ui.loading,
                modifier = Modifier.fillMaxWidth().height(48.dp),
            ) {
                Text(if (ui.loading) "保存中..." else "保存")
            }
        }
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
fun SkillsSettingsScreen(
    vm: SettingsViewModel,
    onOpenCreateSkill: () -> Unit,
    onOpenGithubInstall: () -> Unit,
    onBack: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val ui by vm.ui.collectAsState()
    val clipboard = androidx.compose.ui.platform.LocalClipboardManager.current
    val navBottom = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
    var searchQuery by remember { mutableStateOf("") }
    var sourceFilter by remember { mutableStateOf("all") }
    var viewSkillTarget by remember { mutableStateOf<com.glassous.whitz.core.model.SkillItem?>(null) }
    var deleteTarget by remember { mutableStateOf<com.glassous.whitz.core.model.SkillItem?>(null) }

    LaunchedEffect(Unit) { vm.loadSkills() }

    viewSkillTarget?.let { sk ->
        AlertDialog(
            onDismissRequest = { viewSkillTarget = null },
            containerColor = colors.canvas,
            title = { Text(sk.title ?: sk.name, fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(max = 380.dp)
                        .verticalScroll(rememberScrollState()),
                ) {
                    Text(
                        text = sk.content.orEmpty().ifBlank { sk.description.orEmpty().ifBlank { "无内容" } },
                        fontFamily = androidx.compose.ui.text.font.FontFamily.Monospace,
                        fontSize = 12.sp,
                        color = colors.fg,
                    )
                }
            },
            dismissButton = {
                TextButton(onClick = {
                    clipboard.setText(androidx.compose.ui.text.AnnotatedString(sk.content.orEmpty().ifBlank { sk.description.orEmpty() }))
                }) { Text("复制 Markdown") }
            },
            confirmButton = { TextButton(onClick = { viewSkillTarget = null }) { Text("关闭") } },
        )
    }

    deleteTarget?.let { sk ->
        AlertDialog(
            onDismissRequest = { deleteTarget = null },
            containerColor = colors.canvas,
            title = { Text("确认删除技能？", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = { Text("确定要删除「${sk.title ?: sk.name}」吗？此操作不可撤销。", color = colors.fgMuted) },
            dismissButton = { TextButton(onClick = { deleteTarget = null }) { Text("取消") } },
            confirmButton = {
                Button(
                    onClick = {
                        vm.deleteSkill(sk.name)
                        deleteTarget = null
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = colors.danger),
                ) { Text("删除") }
            },
        )
    }

    SettingsPageScaffold(
        title = "技能管理",
        ui = ui,
        onBack = {
            vm.clearFeedback()
            onBack()
        },
    ) {
        Column(modifier = Modifier.fillMaxSize().padding(horizontal = 16.dp)) {
            Spacer(modifier = Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                SharedCardOriginContainer(
                    origin = SecondarySharedOrigin.SKILLS_CREATE,
                    shape = RoundedCornerShape(20.dp),
                    modifier = Modifier.weight(1f),
                ) { titleMod ->
                    Button(
                        onClick = {
                            vm.clearFeedback()
                            onOpenCreateSkill()
                        },
                        shapes = ButtonDefaults.shapesFor(40.dp),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Icon(Icons.Default.Add, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(modifier = Modifier.width(4.dp))
                        Text("新建技能", modifier = titleMod)
                    }
                }
                SharedCardOriginContainer(
                    origin = SecondarySharedOrigin.SKILLS_GITHUB,
                    shape = RoundedCornerShape(20.dp),
                    modifier = Modifier.weight(1f),
                ) { titleMod ->
                    OutlinedButton(
                        onClick = {
                            vm.clearFeedback()
                            vm.clearGithubPreview()
                            onOpenGithubInstall()
                        },
                        shapes = ButtonDefaults.shapesFor(40.dp),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text("从 GitHub 安装", modifier = titleMod)
                    }
                }
            }
            Spacer(modifier = Modifier.height(8.dp))
            WhitzTextField(
                value = searchQuery,
                onValueChange = { searchQuery = it },
                label = "搜索技能名称或描述",
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
            )
            Spacer(modifier = Modifier.height(6.dp))
            val sourceTabs = listOf(
                "all" to "全部 (${ui.skills.size})",
                "builtin" to "内置 (${ui.skills.count { it.source == "builtin" }})",
                "custom" to "自定义 (${ui.skills.count { it.source != "builtin" && it.source != "github" }})",
                "github" to "GitHub (${ui.skills.count { it.source == "github" }})",
            )
            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(sourceTabs, key = { it.first }) { (key, label) ->
                    FilterChip(
                        selected = sourceFilter == key,
                        onClick = { sourceFilter = key },
                        label = { Text(label) },
                    )
                }
            }
            Spacer(modifier = Modifier.height(8.dp))

            val filteredSkills = remember(ui.skills, searchQuery, sourceFilter) {
                val q = searchQuery.trim().lowercase()
                ui.skills.filter { sk ->
                    val matchesSource = when (sourceFilter) {
                        "builtin" -> sk.source == "builtin"
                        "github" -> sk.source == "github"
                        "custom" -> sk.source != "builtin" && sk.source != "github"
                        else -> true
                    }
                    val matchesQuery = q.isEmpty() ||
                        sk.name.lowercase().contains(q) ||
                        (sk.title?.lowercase()?.contains(q) == true) ||
                        sk.description.lowercase().contains(q)
                    matchesSource && matchesQuery
                }
            }

            LazyColumn(
                contentPadding = PaddingValues(bottom = navBottom + 24.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.weight(1f),
            ) {
                items(ui.pendingSkills, key = { "ps-${it.id}" }) { p ->
                    Column(
                        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(colors.warningWeak).padding(12.dp),
                    ) {
                        Text("待确认技能：${p.name}", fontWeight = FontWeight.SemiBold, fontSize = 13.sp, color = colors.fg)
                        Row(horizontalArrangement = Arrangement.End, modifier = Modifier.fillMaxWidth()) {
                            TextButton(onClick = { vm.resolveSkillPending(p.id, "reject") }) { Text("拒绝") }
                            TextButton(onClick = { vm.resolveSkillPending(p.id, "approve") }) { Text("批准") }
                        }
                    }
                }
                items(filteredSkills, key = { it.name }) { sk ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(14.dp))
                            .background(colors.surface)
                            .clickable { viewSkillTarget = sk }
                            .padding(12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(sk.title ?: sk.name, fontWeight = FontWeight.Medium, fontSize = 14.sp, color = colors.fg)
                            if (sk.description.isNotBlank()) {
                                Text(sk.description, fontSize = 12.sp, color = colors.fgMuted, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            }
                        }
                        Switch(checked = sk.enabled, onCheckedChange = { vm.toggleSkill(sk.name, it) })
                        if (sk.source != "builtin") {
                            IconButton(onClick = { deleteTarget = sk }) {
                                Icon(Icons.Default.Delete, contentDescription = "删除", tint = colors.danger)
                            }
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
fun CreateSkillScreen(
    vm: SettingsViewModel,
    onBack: () -> Unit,
) {
    val ui by vm.ui.collectAsState()
    var name by remember { mutableStateOf("") }
    var desc by remember { mutableStateOf("") }
    var category by remember { mutableStateOf("") }
    var content by remember { mutableStateOf("") }
    var enabled by remember { mutableStateOf(true) }

    SettingsPageScaffold(
        title = "新建自定义技能",
        ui = ui,
        onBack = {
            vm.clearFeedback()
            onBack()
        },
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .navigationBarsPadding()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            WhitzTextField(
                value = name,
                onValueChange = { name = it },
                label = "技能名称 (英文标识)",
                modifier = Modifier.fillMaxWidth(),
            )
            WhitzTextField(
                value = desc,
                onValueChange = { desc = it },
                label = "描述",
                modifier = Modifier.fillMaxWidth(),
            )
            WhitzTextField(
                value = category,
                onValueChange = { category = it },
                label = "分类（可选）",
                modifier = Modifier.fillMaxWidth(),
            )
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text("创建后立即启用", fontSize = 14.sp, color = LocalWhitzColors.current.fg)
                Switch(checked = enabled, onCheckedChange = { enabled = it })
            }
            WhitzTextField(
                value = content,
                onValueChange = { content = it },
                label = "指令内容 (Markdown)",
                singleLine = false,
                maxLines = 12,
                modifier = Modifier.fillMaxWidth(),
            )
            Button(
                onClick = {
                    vm.createSkill(name, desc, content, category = category, enabled = enabled, onSuccess = onBack)
                },
                shapes = ButtonDefaults.shapesFor(48.dp),
                enabled = name.isNotBlank() && content.isNotBlank() && !ui.loading,
                modifier = Modifier.fillMaxWidth().height(48.dp),
            ) {
                Text(if (ui.loading) "创建中..." else "创建")
            }
        }
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
fun GithubSkillInstallScreen(
    vm: SettingsViewModel,
    onBack: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val ui by vm.ui.collectAsState()
    var repoUrl by remember { mutableStateOf("") }
    var refInput by remember { mutableStateOf("") }
    var pathInput by remember { mutableStateOf("") }
    var installName by remember(ui.githubPreview?.name) { mutableStateOf(ui.githubPreview?.name ?: "") }
    var enabled by remember { mutableStateOf(true) }

    DisposableEffect(Unit) {
        onDispose { vm.clearGithubPreview() }
    }

    SettingsPageScaffold(
        title = "从 GitHub 安装技能",
        ui = ui,
        onBack = {
            vm.clearGithubPreview()
            vm.clearFeedback()
            onBack()
        },
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .navigationBarsPadding()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                WhitzTextField(
                    value = repoUrl,
                    onValueChange = {
                        repoUrl = it
                        if (ui.githubPreview != null) vm.clearGithubPreview()
                    },
                    label = "GitHub 仓库 URL",
                    modifier = Modifier.weight(1f),
                )
                OutlinedButton(
                    onClick = { vm.previewGithubSkill(repoUrl, refInput, pathInput) },
                    shapes = ButtonDefaults.shapesFor(54.dp),
                    enabled = repoUrl.isNotBlank() && !ui.loading,
                    modifier = Modifier.height(54.dp),
                ) { Text("解析") }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                WhitzTextField(
                    value = refInput,
                    onValueChange = { refInput = it },
                    label = "分支/Tag（可选）",
                    modifier = Modifier.weight(1f),
                )
                WhitzTextField(
                    value = pathInput,
                    onValueChange = { pathInput = it },
                    label = "子路径（可选）",
                    modifier = Modifier.weight(1f),
                )
            }
            ui.githubPreview?.let { preview ->
                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(16.dp),
                    color = colors.surface,
                    border = BorderStroke(0.5.dp, colors.line),
                ) {
                    Column(
                        modifier = Modifier.padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        WhitzTextField(
                            value = installName,
                            onValueChange = { installName = it },
                            label = "技能名称",
                            modifier = Modifier.fillMaxWidth(),
                        )
                        if (preview.description.isNotBlank()) {
                            Text(
                                preview.description,
                                fontSize = 12.5.sp,
                                color = colors.fgMuted,
                                maxLines = 4,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text("安装后立即启用", fontSize = 13.sp, color = colors.fg)
                            Switch(checked = enabled, onCheckedChange = { enabled = it })
                        }
                    }
                }
            }
            Button(
                onClick = {
                    val preview = ui.githubPreview
                    vm.installGithubSkill(
                        repoUrl = repoUrl,
                        name = installName.ifBlank { preview?.name },
                        ref = preview?.ref ?: refInput,
                        path = preview?.path ?: pathInput,
                        enabled = enabled,
                        onSuccess = onBack,
                    )
                },
                shapes = ButtonDefaults.shapesFor(48.dp),
                enabled = repoUrl.isNotBlank() && ui.githubPreview != null && !ui.loading,
                modifier = Modifier.fillMaxWidth().height(48.dp),
            ) {
                Text(if (ui.loading) "安装中..." else "安装")
            }
        }
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
fun MembershipSettingsScreen(
    vm: SettingsViewModel,
    onBack: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val ui by vm.ui.collectAsState()
    var redeemInput by remember { mutableStateOf("") }

    LaunchedEffect(Unit) { vm.loadCredits() }

    SettingsPageScaffold(
        title = "会员与积分",
        ui = ui,
        onBack = {
            vm.clearFeedback()
            onBack()
        },
    ) {
        val c = ui.credits
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .navigationBarsPadding()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            if (c != null) {
                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(18.dp),
                    color = colors.surface,
                    border = BorderStroke(0.5.dp, colors.line),
                ) {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Text("当前套餐：${c.tierLabel}", fontWeight = FontWeight.Bold, fontSize = 18.sp, color = colors.fg)
                        val availablePct = c.availablePercent()
                        Text(
                            text = when {
                                c.overdrawn -> "当前可用：额度已用尽"
                                availablePct == null -> "当前可用：不限"
                                else -> "当前可用：$availablePct%"
                            },
                            fontSize = 14.sp,
                            color = if (c.overdrawn) colors.danger else colors.fgMuted,
                        )
                        if (!c.expiresAt.isNullOrBlank()) {
                            Text("到期时间：${DateTimeUtils.formatShort(c.expiresAt)}", fontSize = 12.sp, color = colors.fgFaint)
                        }

                        val weeklyPct = c.weeklyPercent()
                        Text(
                            text = weeklyPct?.let { "本周剩余：$it%" } ?: "本周剩余：不限",
                            fontSize = 12.sp,
                            color = colors.fgMuted,
                        )
                        LinearWavyProgressIndicator(
                            progress = { (weeklyPct ?: 100) / 100f },
                            modifier = Modifier.fillMaxWidth(),
                        )
                        if (weeklyPct != null && c.weekly.resetAt.isNotBlank()) {
                            Text(
                                "${DateTimeUtils.formatShort(c.weekly.resetAt)} 重置",
                                fontSize = 11.sp,
                                color = colors.fgFaint,
                            )
                        }

                        if (c.tier != "pro") {
                            val fiveHourPct = c.fiveHourPercent()
                            Text(
                                text = fiveHourPct?.let { "5 小时剩余：$it%" } ?: "5 小时剩余：不限",
                                fontSize = 12.sp,
                                color = colors.fgMuted,
                            )
                            LinearWavyProgressIndicator(
                                progress = { (fiveHourPct ?: 100) / 100f },
                                modifier = Modifier.fillMaxWidth(),
                            )
                            if (fiveHourPct != null && c.fiveHour.resetAt.isNotBlank()) {
                                Text(
                                    "${DateTimeUtils.formatShort(c.fiveHour.resetAt)} 重置",
                                    fontSize = 11.sp,
                                    color = colors.fgFaint,
                                )
                            }
                        }
                    }
                }

                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    WhitzTextField(
                        value = redeemInput,
                        onValueChange = { redeemInput = it },
                        label = "输入兑换码",
                        modifier = Modifier.weight(1f),
                    )
                    Button(
                        onClick = {
                            vm.redeemCode(redeemInput)
                            redeemInput = ""
                        },
                        shapes = ButtonDefaults.shapesFor(54.dp),
                        enabled = redeemInput.isNotBlank() && !ui.loading,
                        modifier = Modifier.height(54.dp),
                    ) { Text("兑换") }
                }

                if (c.plans.isNotEmpty()) {
                    Text("套餐方案说明", fontWeight = FontWeight.SemiBold, fontSize = 15.sp, color = colors.fg)
                    c.plans.forEach { p ->
                        val isCurrent = p.tier.equals(c.tier, ignoreCase = true)
                        Surface(
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(14.dp),
                            color = if (isCurrent) colors.active else colors.surface,
                            border = BorderStroke(if (isCurrent) 1.dp else 0.5.dp, if (isCurrent) MaterialTheme.colorScheme.primary else colors.line),
                        ) {
                            Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                                ) {
                                    Text(p.label, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, color = colors.fg)
                                    if (isCurrent) {
                                        Surface(shape = RoundedCornerShape(999.dp), color = MaterialTheme.colorScheme.primary) {
                                            Text(
                                                text = "当前",
                                                fontSize = 10.5.sp,
                                                fontWeight = FontWeight.SemiBold,
                                                color = MaterialTheme.colorScheme.onPrimary,
                                                modifier = Modifier.padding(horizontal = 7.dp, vertical = 1.dp),
                                            )
                                        }
                                    }
                                }
                                Text(p.summary, fontSize = 13.sp, color = colors.fgMuted)
                                Text(
                                    "最大并发 ${p.maxRunsPerUser} 个 · 单轮工具调用上限 ${p.maxToolIterations} 次",
                                    fontSize = 12.sp,
                                    color = colors.fgFaint,
                                )
                            }
                        }
                    }
                }
            } else {
                Box(modifier = Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
                    WhitzLoadingIndicator()
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
fun AssistantSettingsScreen(
    vm: SettingsViewModel,
    onBack: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val secondaryNav = LocalSecondaryPageNavigator.current
    val user by vm.user.collectAsState()
    val ui by vm.ui.collectAsState()
    val currentName = user?.resolvedAssistantName() ?: "Whitz"
    val assistantAvatarUrl = vm.resolveAssetUrl(user?.assistantAvatarUrl)
    var nameDraft by remember(user?.assistantName) { mutableStateOf(currentName) }
    var pendingCropUri by remember { mutableStateOf<android.net.Uri?>(null) }

    val avatarPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) pendingCropUri = uri
    }

    pendingCropUri?.let { uri ->
        AvatarCropDialog(
            imageUri = uri,
            title = "裁剪助手头像",
            onConfirm = { dataUrl ->
                pendingCropUri = null
                vm.uploadAssistantAvatarDataUrl(dataUrl)
            },
            onDismiss = { pendingCropUri = null },
        )
    }

    SettingsPageScaffold(
        title = "编辑助手",
        ui = ui,
        onBack = {
            vm.clearFeedback()
            onBack()
        },
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .navigationBarsPadding()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = colors.surface,
                border = BorderStroke(0.5.dp, colors.line),
            ) {
                Row(
                    modifier = Modifier.padding(16.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                    Box(
                        modifier = Modifier
                            .size(64.dp)
                            .clip(CircleShape)
                            .background(colors.canvas),
                        contentAlignment = Alignment.Center,
                    ) {
                        if (!assistantAvatarUrl.isNullOrBlank()) {
                            AsyncImage(
                                model = assistantAvatarUrl,
                                contentDescription = currentName,
                                contentScale = ContentScale.Crop,
                                modifier = Modifier.fillMaxSize(),
                            )
                        } else {
                            WhitzLogoMark(modifier = Modifier.size(30.dp))
                        }
                    }
                    Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("助手头像", fontSize = 14.sp, fontWeight = FontWeight.Medium, color = colors.fg)
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedButton(
                                onClick = { avatarPicker.launch("image/*") },
                                enabled = !ui.loading,
                                shapes = ButtonDefaults.shapesFor(36.dp),
                                modifier = Modifier.height(36.dp),
                                contentPadding = PaddingValues(horizontal = 14.dp),
                            ) {
                                Text("更换头像", fontSize = 13.sp)
                            }
                            if (!user?.assistantAvatarUrl.isNullOrBlank()) {
                                TextButton(
                                    onClick = { vm.deleteAssistantAvatar() },
                                    enabled = !ui.loading,
                                    modifier = Modifier.height(36.dp),
                                ) {
                                    Text("恢复默认", fontSize = 13.sp, color = colors.fgMuted)
                                }
                            }
                        }
                    }
                }
            }

            WhitzTextField(
                value = nameDraft,
                onValueChange = { if (it.length <= 80) nameDraft = it },
                label = "助手昵称",
                placeholder = "Whitz",
                modifier = Modifier.fillMaxWidth(),
            )
            Text(
                text = "留空保存将恢复默认名称「Whitz」。",
                fontSize = 12.sp,
                color = colors.fgFaint,
            )

            Button(
                onClick = { vm.updateAssistantName(nameDraft) },
                shapes = ButtonDefaults.shapesFor(48.dp),
                enabled = !ui.loading,
                modifier = Modifier.fillMaxWidth().height(48.dp),
            ) {
                Text(if (ui.loading) "保存中…" else "保存")
            }
        }
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
fun PersonaSettingsScreen(
    vm: SettingsViewModel,
    onOpenEditAssistant: () -> Unit,
    onBack: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val secondaryNav = LocalSecondaryPageNavigator.current
    val user by vm.user.collectAsState()
    val ui by vm.ui.collectAsState()
    var persona by remember(user?.id) { mutableStateOf(user?.persona ?: "") }

    val assistantNameDisplay = user?.resolvedAssistantName() ?: "Whitz"
    val assistantAvatarUrl = vm.resolveAssetUrl(user?.assistantAvatarUrl)

    SettingsPageScaffold(
        title = "专属助手",
        ui = ui,
        onBack = {
            vm.clearFeedback()
            onBack()
        },
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .navigationBarsPadding()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = colors.surface,
                border = BorderStroke(0.5.dp, colors.line),
            ) {
                Column(
                    modifier = Modifier.padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Box(
                            modifier = Modifier
                                .size(50.dp)
                                .clip(RoundedCornerShape(14.dp))
                                .background(colors.canvas),
                            contentAlignment = Alignment.Center,
                        ) {
                            if (!assistantAvatarUrl.isNullOrBlank()) {
                                AsyncImage(
                                    model = assistantAvatarUrl,
                                    contentDescription = assistantNameDisplay,
                                    contentScale = ContentScale.Crop,
                                    modifier = Modifier.fillMaxSize(),
                                )
                            } else {
                                WhitzLogoMark(modifier = Modifier.size(24.dp))
                            }
                        }
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = assistantNameDisplay,
                                fontSize = 15.5.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = colors.fg,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                            Text(
                                text = "主聊天助手头像与昵称，默认显示 Whitz 图标与名称。",
                                fontSize = 12.sp,
                                color = colors.fgMuted,
                            )
                        }
                    }
                    SharedCardOriginContainer(
                        origin = SecondarySharedOrigin.PERSONA_ASSISTANT,
                        shape = RoundedCornerShape(19.dp),
                    ) { _ ->
                        OutlinedButton(
                            onClick = {
                                vm.clearFeedback()
                                onOpenEditAssistant()
                            },
                            shapes = ButtonDefaults.shapesFor(38.dp),
                            modifier = Modifier.fillMaxWidth().height(38.dp),
                        ) {
                            Text("编辑助手头像与昵称", fontSize = 13.sp)
                        }
                    }
                }
            }

            val savedPersona = user?.persona ?: ""
            val isDirty = persona != savedPersona
            Text("自定义 AI 助理的回复风格、角色设定与偏好指令：", fontSize = 13.sp, color = colors.fgMuted)
            WhitzTextField(
                value = persona,
                onValueChange = { if (it.length <= 4000) persona = it },
                placeholder = "例如：请用简洁专业的中文回复，优先给出可执行代码...",
                singleLine = false,
                maxLines = 12,
                modifier = Modifier.fillMaxWidth(),
            )
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = "${persona.length} / 4000",
                    fontSize = 11.5.sp,
                    color = if (persona.length >= 3800) colors.warning else colors.fgFaint,
                )
                if (isDirty) {
                    TextButton(onClick = { persona = savedPersona }) {
                        Text("还原", fontSize = 12.5.sp)
                    }
                }
            }
            Button(
                onClick = { vm.updatePersona(persona) },
                shapes = ButtonDefaults.shapesFor(48.dp),
                enabled = !ui.loading,
                modifier = Modifier.fillMaxWidth().height(48.dp),
            ) {
                Text(if (ui.loading) "保存中..." else "保存人格设定")
            }
        }
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
fun DevicesSettingsScreen(
    vm: SettingsViewModel,
    onBack: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val ui by vm.ui.collectAsState()
    val navBottom = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
    var revokeTarget by remember { mutableStateOf<com.glassous.whitz.core.model.UserSessionItem?>(null) }
    var confirmRevokeOthers by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) { vm.loadSessions() }

    revokeTarget?.let { target ->
        AlertDialog(
            onDismissRequest = { revokeTarget = null },
            containerColor = colors.canvas,
            title = { Text("确认下线该设备？", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = { Text("下线后该设备需要重新登录。", color = colors.fgMuted) },
            dismissButton = { TextButton(onClick = { revokeTarget = null }) { Text("取消") } },
            confirmButton = {
                Button(
                    onClick = {
                        vm.deleteSession(target.sessionId)
                        revokeTarget = null
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = colors.danger),
                ) { Text("下线") }
            },
        )
    }

    if (confirmRevokeOthers) {
        AlertDialog(
            onDismissRequest = { confirmRevokeOthers = false },
            containerColor = colors.canvas,
            title = { Text("确认下线全部其他设备？", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = { Text("除当前设备外的所有已登录设备都将退出登录。", color = colors.fgMuted) },
            dismissButton = { TextButton(onClick = { confirmRevokeOthers = false }) { Text("取消") } },
            confirmButton = {
                Button(
                    onClick = {
                        vm.deleteOtherSessions()
                        confirmRevokeOthers = false
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = colors.danger),
                ) { Text("全部下线") }
            },
        )
    }

    SettingsPageScaffold(
        title = "登录设备 (${ui.sessions.size})",
        ui = ui,
        onBack = {
            vm.clearFeedback()
            onBack()
        },
    ) {
        Column(modifier = Modifier.fillMaxSize().padding(horizontal = 16.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                OutlinedButton(
                    onClick = { vm.loadSessions() },
                    shapes = ButtonDefaults.shapesFor(42.dp),
                ) {
                    Icon(Icons.Default.Refresh, contentDescription = null, modifier = Modifier.size(16.dp))
                    Spacer(modifier = Modifier.width(4.dp))
                    Text("刷新")
                }
                if (ui.sessions.size > 1) {
                    OutlinedButton(
                        onClick = { confirmRevokeOthers = true },
                        shapes = ButtonDefaults.shapesFor(42.dp),
                        modifier = Modifier.weight(1f),
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = colors.danger),
                    ) {
                        Text("下线全部其他设备")
                    }
                }
            }
            Spacer(modifier = Modifier.height(10.dp))

            if (ui.loading && ui.sessions.isEmpty()) {
                Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { WhitzLoadingIndicator() }
            } else {
                LazyColumn(
                    contentPadding = PaddingValues(top = 4.dp, bottom = navBottom + 24.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    items(ui.sessions, key = { it.sessionId }) { s ->
                        val parsedDevice = remember(s.userAgent) { parseUserAgentLabel(s.userAgent) }
                        Row(
                            modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(colors.surface).padding(12.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                Text(
                                    text = parsedDevice + if (s.isCurrent) "（当前设备）" else "",
                                    fontWeight = FontWeight.Medium,
                                    fontSize = 14.sp,
                                    color = colors.fg,
                                    maxLines = 2,
                                    overflow = TextOverflow.Ellipsis,
                                )
                                Text(
                                    "IP: ${s.clientIp ?: "-"} · 最近活跃: ${DateTimeUtils.formatShort(s.lastUsedAt ?: s.createdAt)}",
                                    fontSize = 12.sp,
                                    color = colors.fgFaint,
                                )
                                if (!s.createdAt.isNullOrBlank()) {
                                    Text(
                                        "登录时间: ${DateTimeUtils.formatShort(s.createdAt)}",
                                        fontSize = 11.sp,
                                        color = colors.fgFaint,
                                    )
                                }
                            }
                            if (!s.isCurrent) {
                                TextButton(onClick = { revokeTarget = s }) {
                                    Text("下线", color = colors.danger)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

private fun parseUserAgentLabel(ua: String?): String {
    val raw = ua?.trim().orEmpty()
    if (raw.isEmpty()) return "未知设备"
    val lower = raw.lowercase()
    val os = when {
        "android" in lower -> "Android"
        "iphone" in lower -> "iPhone"
        "ipad" in lower -> "iPad"
        "windows" in lower -> "Windows"
        "mac os" in lower || "macintosh" in lower -> "macOS"
        "linux" in lower -> "Linux"
        else -> "未知系统"
    }
    val client = when {
        "whitz" in lower -> "Whitz 客户端"
        "edg/" in lower -> "Edge"
        "chrome/" in lower && "edg/" !in lower -> "Chrome"
        "safari/" in lower && "chrome/" !in lower -> "Safari"
        "firefox/" in lower -> "Firefox"
        else -> "浏览器"
    }
    return "$os · $client"
}

private val FEEDBACK_RATINGS = listOf(
    Triple(1, "😞", "很不满意"),
    Triple(2, "😕", "有待改善"),
    Triple(3, "😐", "一般般"),
    Triple(4, "😊", "比较满意"),
    Triple(5, "🥰", "非常棒"),
)

private val FEEDBACK_CATEGORIES = listOf(
    "general" to "整体体验",
    "quality" to "回答质量",
    "speed" to "响应速度",
    "ui" to "界面交互",
    "feature" to "功能建议",
    "bug" to "问题反馈",
)

@OptIn(ExperimentalMaterial3ExpressiveApi::class, ExperimentalLayoutApi::class)
@Composable
fun FeedbackSettingsScreen(
    vm: SettingsViewModel,
    onBack: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val secondaryNav = LocalSecondaryPageNavigator.current
    val user by vm.user.collectAsState()
    val ui by vm.ui.collectAsState()
    val navBottom = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()

    var rating by remember { mutableStateOf(5) }
    var category by remember { mutableStateOf("general") }
    var content by remember { mutableStateOf("") }

    LaunchedEffect(Unit) { vm.loadFeedbacks() }

    SettingsPageScaffold(
        title = "反馈与评价",
        ui = ui,
        onBack = {
            vm.clearFeedback()
            onBack()
        },
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp, vertical = 12.dp)
                .padding(bottom = navBottom + 24.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            // AI Positive Reaction Toggle
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = colors.surface,
                border = BorderStroke(0.5.dp, colors.line),
            ) {
                Row(
                    modifier = Modifier.padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Text("AI 正向互动点赞", fontWeight = FontWeight.SemiBold, fontSize = 15.sp, color = colors.fg)
                            Surface(
                                shape = RoundedCornerShape(999.dp),
                                color = MaterialTheme.colorScheme.primary.copy(alpha = 0.14f),
                            ) {
                                Text(
                                    text = "仅正向激励",
                                    fontSize = 11.sp,
                                    color = MaterialTheme.colorScheme.primary,
                                    modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp),
                                )
                            }
                        }
                        Spacer(modifier = Modifier.height(4.dp))
                        Text(
                            text = "开启后，助手可能会对你的精彩见解或清晰提问送上 👍、❤️、✨ 或 💡 等正向鼓励（永不出现负面评价）。",
                            fontSize = 12.5.sp,
                            color = colors.fgMuted,
                            lineHeight = 18.sp,
                        )
                    }
                    Spacer(modifier = Modifier.width(10.dp))
                    Switch(
                        checked = user?.aiReactionsEnabled ?: true,
                        enabled = !ui.aiReactionSaving,
                        onCheckedChange = { vm.toggleAiReactions(it) },
                    )
                }
            }

            // AI Daily Private Posts Preference
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = colors.surface,
                border = BorderStroke(0.5.dp, colors.line),
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(16.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(
                        modifier = Modifier.weight(1f),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Text("AI 每日联网动态", fontWeight = FontWeight.SemiBold, fontSize = 15.sp, color = colors.fg)
                            Surface(
                                shape = RoundedCornerShape(999.dp),
                                color = colors.warningWeak,
                            ) {
                                Text(
                                    text = "消耗积分",
                                    fontSize = 11.sp,
                                    color = colors.warning,
                                    modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp),
                                )
                            }
                        }
                        Text(
                            text = "开启后，助手将每日根据你的长期记忆与联网搜索结果生成仅自己可见的专属动态，并在你发帖或评论后间隔一段时间来点赞与回复。正常计入积分消耗，记忆为 0 或额度不足时自动跳过。",
                            fontSize = 12.5.sp,
                            lineHeight = 18.sp,
                            color = colors.fgMuted,
                        )
                    }
                    Spacer(modifier = Modifier.width(10.dp))
                    Switch(
                        checked = user?.aiPostsEnabled ?: false,
                        enabled = !ui.aiPostsSaving,
                        onCheckedChange = { vm.toggleAiPosts(it) },
                    )
                }
            }

            // Submit Feedback Form
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = colors.surface,
                border = BorderStroke(0.5.dp, colors.line),
            ) {
                Column(
                    modifier = Modifier.padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Column {
                        Text("提交产品评价与建议", fontWeight = FontWeight.SemiBold, fontSize = 15.sp, color = colors.fg)
                        Spacer(modifier = Modifier.height(2.dp))
                        Text("你的评分与建议将直接进入后台量化分析看板，帮助持续优化产品。", fontSize = 12.5.sp, color = colors.fgMuted)
                    }

                    Text("整体满意度", fontSize = 12.5.sp, fontWeight = FontWeight.Medium, color = colors.fgMuted)
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        FEEDBACK_RATINGS.forEach { (valNum, emoji, label) ->
                            val selected = rating == valNum
                            Surface(
                                modifier = Modifier
                                    .weight(1f)
                                    .clip(RoundedCornerShape(14.dp))
                                    .clickable { rating = valNum },
                                shape = RoundedCornerShape(14.dp),
                                color = if (selected) MaterialTheme.colorScheme.primary.copy(alpha = 0.14f) else colors.canvas,
                                border = BorderStroke(
                                    1.dp,
                                    if (selected) MaterialTheme.colorScheme.primary else colors.line,
                                ),
                            ) {
                                Column(
                                    modifier = Modifier.padding(vertical = 8.dp, horizontal = 2.dp),
                                    horizontalAlignment = Alignment.CenterHorizontally,
                                ) {
                                    Text(emoji, fontSize = 18.sp)
                                    Spacer(modifier = Modifier.height(2.dp))
                                    Text(label, fontSize = 10.5.sp, color = if (selected) colors.fg else colors.fgMuted, maxLines = 1)
                                }
                            }
                        }
                    }

                    Text("反馈分类", fontSize = 12.5.sp, fontWeight = FontWeight.Medium, color = colors.fgMuted)
                    androidx.compose.foundation.layout.FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        FEEDBACK_CATEGORIES.forEach { (key, label) ->
                            val selected = category == key
                            Surface(
                                modifier = Modifier
                                    .clip(RoundedCornerShape(999.dp))
                                    .clickable { category = key },
                                shape = RoundedCornerShape(999.dp),
                                color = if (selected) MaterialTheme.colorScheme.primary else colors.canvas,
                                border = BorderStroke(0.8.dp, if (selected) MaterialTheme.colorScheme.primary else colors.line),
                            ) {
                                Text(
                                    text = label,
                                    fontSize = 12.5.sp,
                                    fontWeight = FontWeight.Medium,
                                    color = if (selected) MaterialTheme.colorScheme.onPrimary else colors.fgMuted,
                                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
                                )
                            }
                        }
                    }

                    WhitzTextField(
                        value = content,
                        onValueChange = { content = it },
                        placeholder = "告诉我们你最喜欢的功能、遇到的问题或建议…",
                        singleLine = false,
                        maxLines = 6,
                        modifier = Modifier.fillMaxWidth(),
                    )

                    Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                        Button(
                            onClick = {
                                vm.submitFeedback(rating, category, content) {
                                    content = ""
                                    rating = 5
                                }
                            },
                            enabled = content.isNotBlank() && !ui.feedbackSubmitting,
                            shapes = ButtonDefaults.shapesFor(40.dp),
                        ) {
                            Text(if (ui.feedbackSubmitting) "提交中…" else "提交评价反馈")
                        }
                    }
                }
            }

            // History
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = colors.surface,
                border = BorderStroke(0.5.dp, colors.line),
            ) {
                Column(
                    modifier = Modifier.padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text("我的反馈记录", fontWeight = FontWeight.SemiBold, fontSize = 15.sp, color = colors.fg)
                        Text("共 ${ui.feedbacks.size} 条", fontSize = 12.sp, color = colors.fgFaint)
                    }
                    if (ui.feedbacks.isEmpty()) {
                        Text(
                            text = "还没有提交过产品评价，欢迎随时分享你的体验。",
                            fontSize = 13.sp,
                            color = colors.fgFaint,
                            modifier = Modifier.padding(vertical = 8.dp),
                        )
                    } else {
                        ui.feedbacks.forEach { item ->
                            val ratingEmoji = FEEDBACK_RATINGS.firstOrNull { it.first == item.rating }?.second ?: "😊"
                            val catLabel = FEEDBACK_CATEGORIES.firstOrNull { it.first == item.category }?.second ?: item.category
                            val statusText = when (item.status) {
                                "resolved" -> "已解决"
                                "reviewed" -> "已查看"
                                else -> "待处理"
                            }
                            Surface(
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(14.dp),
                                color = colors.canvas,
                                border = BorderStroke(0.5.dp, colors.line),
                            ) {
                                Column(modifier = Modifier.padding(12.dp)) {
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.SpaceBetween,
                                        verticalAlignment = Alignment.CenterVertically,
                                    ) {
                                        Text(
                                            text = "$ratingEmoji ${item.rating}/5 · $catLabel · $statusText",
                                            fontSize = 12.5.sp,
                                            fontWeight = FontWeight.Medium,
                                            color = colors.fg,
                                        )
                                        Text(
                                            text = DateTimeUtils.formatShort(item.createdAt),
                                            fontSize = 11.5.sp,
                                            color = colors.fgFaint,
                                        )
                                    }
                                    Spacer(modifier = Modifier.height(6.dp))
                                    Text(item.content, fontSize = 13.5.sp, color = colors.fg, lineHeight = 19.sp)
                                    if (!item.adminNote.isNullOrBlank()) {
                                        Spacer(modifier = Modifier.height(6.dp))
                                        Surface(
                                            shape = RoundedCornerShape(10.dp),
                                            color = colors.surface,
                                        ) {
                                            Text(
                                                text = "官方回复：${item.adminNote}",
                                                fontSize = 12.sp,
                                                color = colors.fgMuted,
                                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                                            )
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
