package com.glassous.whitz.feature.settings

import com.glassous.glescompose.glass.LiquidGlassSwitch

import com.glassous.glescompose.dialog.LiquidGlassAlertDialog

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.glassous.whitz.core.model.McpServerItem
import com.glassous.whitz.ui.theme.AutoAwesome
import com.glassous.whitz.ui.theme.LocalWhitzColors
import com.glassous.whitz.ui.theme.ModelProviderIcon
import com.glassous.glescompose.topbar.CollapsibleTopBar
import com.glassous.whitz.ui.theme.WhitzLoadingIndicator
import com.glassous.whitz.ui.theme.WhitzOneHandedBackDock
import com.glassous.whitz.ui.theme.WhitzTextField

@OptIn(ExperimentalMaterial3ExpressiveApi::class, ExperimentalLayoutApi::class)
@Composable
fun ModelSelectionSettingsScreen(
    vm: SettingsViewModel,
    onOpenMembership: () -> Unit,
    onBack: () -> Unit,
) {
    val ui by vm.ui.collectAsState()
    val colors = LocalWhitzColors.current

    LaunchedEffect(Unit) {
        vm.clearFeedback()
        vm.loadModels()
    }

    CollapsibleTopBar(
        title = "模型",
        onBack = onBack,
        applyImePadding = true,
        actions = {
            IconButton(onClick = { vm.loadModels() }) {
                Icon(Icons.Default.Refresh, contentDescription = "刷新模型列表", tint = colors.fgMuted)
            }
        },
        overlay = { WhitzOneHandedBackDock(onBack = onBack) },
    ) { topPadding ->
        Column(
            modifier = Modifier
                .widthIn(max = 840.dp)
                .fillMaxSize()
                .padding(top = topPadding)
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (!ui.error.isNullOrBlank()) {
                Surface(shape = RoundedCornerShape(12.dp), color = colors.dangerWeak, modifier = Modifier.fillMaxWidth()) {
                    Text(ui.error!!, color = colors.danger, fontSize = 13.sp, modifier = Modifier.padding(12.dp))
                }
            }
            if (!ui.message.isNullOrBlank()) {
                Surface(shape = RoundedCornerShape(12.dp), color = colors.active, modifier = Modifier.fillMaxWidth()) {
                    Text(ui.message!!, color = colors.fg, fontSize = 13.sp, modifier = Modifier.padding(12.dp))
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text("当前会员等级：${ui.modelsTier.uppercase()}", fontSize = 13.sp, color = colors.fgMuted)
                TextButton(onClick = onOpenMembership) { Text("查看会员方案", fontSize = 12.5.sp) }
            }

            // Auto 智能路由选项
            val isAuto = ui.selectedModelId == null
            Surface(
                shape = RoundedCornerShape(16.dp),
                color = if (isAuto) colors.active else colors.surface,
                border = BorderStroke(1.dp, if (isAuto) MaterialTheme.colorScheme.primary else colors.line),
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(16.dp))
                    .clickable { vm.selectMainModel(null) },
            ) {
                Row(
                    modifier = Modifier.padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    RadioButton(selected = isAuto, onClick = { vm.selectMainModel(null) })
                    Spacer(modifier = Modifier.width(6.dp))
                    Icon(
                        imageVector = Icons.Default.AutoAwesome,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.size(20.dp),
                    )
                    Spacer(modifier = Modifier.width(10.dp))
                    Column(modifier = Modifier.weight(1f)) {
                        Text("Auto 智能路由", fontWeight = FontWeight.SemiBold, fontSize = 15.sp, color = colors.fg)
                        Text("在当前会员可用模型内按任务自动选择最优模型", fontSize = 12.5.sp, color = colors.fgMuted)
                    }
                    if (isAuto) {
                        Icon(Icons.Default.Check, contentDescription = null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(18.dp))
                    }
                }
            }

            if (ui.modelsLoading && ui.models.isEmpty()) {
                Box(modifier = Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
                    WhitzLoadingIndicator()
                }
            } else {
                ui.models.forEach { m ->
                    val selected = ui.selectedModelId == m.id
                    val multText = "${((m.creditMultiplier * 100).toInt() / 100.0).let { if (it % 1.0 == 0.0) it.toInt().toString() else it.toString() }}x"
                    val tierTag = when (m.minTier.lowercase()) {
                        "pro" -> "Pro 专属"
                        "plus" -> "Plus 专属"
                        else -> null
                    }
                    Surface(
                        shape = RoundedCornerShape(16.dp),
                        color = if (selected) colors.active else colors.surface,
                        border = BorderStroke(1.dp, if (selected) MaterialTheme.colorScheme.primary else colors.line),
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(16.dp))
                            .clickable { vm.selectMainModel(m.id) },
                    ) {
                        Row(
                            modifier = Modifier.padding(14.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            RadioButton(
                                selected = selected,
                                enabled = m.accessible,
                                onClick = { vm.selectMainModel(m.id) },
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            ModelProviderIcon(
                                iconName = m.icon,
                                fallbackText = m.providerName.ifBlank { m.displayName },
                                size = 24.dp,
                            )
                            Spacer(modifier = Modifier.width(10.dp))
                            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                FlowRow(
                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                    verticalArrangement = Arrangement.spacedBy(4.dp),
                                ) {
                                    Text(
                                        text = m.displayName,
                                        fontWeight = FontWeight.SemiBold,
                                        fontSize = 14.5.sp,
                                        color = if (m.accessible) colors.fg else colors.fgMuted,
                                    )
                                    Surface(shape = RoundedCornerShape(6.dp), color = colors.canvas) {
                                        Text(
                                            text = multText,
                                            fontSize = 11.sp,
                                            color = colors.fgMuted,
                                            modifier = Modifier.padding(horizontal = 6.dp, vertical = 1.dp),
                                        )
                                    }
                                    if (tierTag != null) {
                                        Surface(
                                            shape = RoundedCornerShape(999.dp),
                                            color = if (m.accessible) colors.canvas else colors.dangerWeak,
                                        ) {
                                            Text(
                                                text = if (m.accessible) m.minTier.uppercase() else "🔒 $tierTag",
                                                fontSize = 10.5.sp,
                                                color = if (m.accessible) colors.fgMuted else colors.danger,
                                                modifier = Modifier.padding(horizontal = 7.dp, vertical = 1.dp),
                                            )
                                        }
                                    }
                                }
                                if (m.description.isNotBlank() || m.providerName.isNotBlank()) {
                                    Text(
                                        text = m.description.ifBlank { m.providerName },
                                        fontSize = 12.sp,
                                        color = colors.fgFaint,
                                        maxLines = 2,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                }
                            }
                            if (selected) {
                                Icon(Icons.Default.Check, contentDescription = null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(18.dp))
                            }
                        }
                    }
                }
            }
            Spacer(modifier = Modifier.height(6.dp))
            HorizontalDivider(color = colors.line)
            Spacer(modifier = Modifier.height(4.dp))
            Text("生图模型（内置绘图与改图）", fontWeight = FontWeight.SemiBold, fontSize = 15.sp, color = colors.fg)
            Text(
                "对话中触发图片生成或修改工作区图片时将使用此处选定的模型，主页无需额外选择。",
                fontSize = 12.5.sp,
                color = colors.fgMuted,
            )

            val isDefaultImg = ui.selectedImageModelId.isNullOrBlank()
            Surface(
                shape = RoundedCornerShape(16.dp),
                color = if (isDefaultImg) colors.active else colors.surface,
                border = BorderStroke(1.dp, if (isDefaultImg) MaterialTheme.colorScheme.primary else colors.line),
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(16.dp))
                    .clickable(enabled = !ui.savingImageModel) { vm.selectImageModel(null) },
            ) {
                Row(
                    modifier = Modifier.padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    RadioButton(
                        selected = isDefaultImg,
                        enabled = !ui.savingImageModel,
                        onClick = { vm.selectImageModel(null) },
                    )
                    Spacer(modifier = Modifier.width(6.dp))
                    Column(modifier = Modifier.weight(1f)) {
                        Text("跟随系统默认", fontWeight = FontWeight.SemiBold, fontSize = 15.sp, color = colors.fg)
                        Text("使用当前会员档位下管理员指定的默认生图模型", fontSize = 12.5.sp, color = colors.fgMuted)
                    }
                    if (isDefaultImg) {
                        Icon(Icons.Default.Check, contentDescription = null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(18.dp))
                    }
                }
            }

            if (ui.imageModelsLoading && ui.imageModels.isEmpty()) {
                Box(modifier = Modifier.fillMaxWidth().padding(24.dp), contentAlignment = Alignment.Center) {
                    WhitzLoadingIndicator()
                }
            } else {
                ui.imageModels.forEach { m ->
                    val selected = ui.selectedImageModelId == m.id
                    val creditsText = "${if (m.creditsPerImage % 1.0 == 0.0) m.creditsPerImage.toInt() else m.creditsPerImage} 积分/次"
                    val tierTag = when (m.minTier.lowercase()) {
                        "pro" -> "Pro 专属"
                        "plus" -> "Plus 专属"
                        else -> null
                    }
                    Surface(
                        shape = RoundedCornerShape(16.dp),
                        color = if (selected) colors.active else colors.surface,
                        border = BorderStroke(1.dp, if (selected) MaterialTheme.colorScheme.primary else colors.line),
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(16.dp))
                            .clickable(enabled = !ui.savingImageModel) { vm.selectImageModel(m.id) },
                    ) {
                        Row(
                            modifier = Modifier.padding(14.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            RadioButton(
                                selected = selected,
                                enabled = m.accessible && !ui.savingImageModel,
                                onClick = { vm.selectImageModel(m.id) },
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            ModelProviderIcon(
                                iconName = m.icon,
                                fallbackText = m.providerName.ifBlank { m.displayName },
                                size = 24.dp,
                            )
                            Spacer(modifier = Modifier.width(10.dp))
                            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                FlowRow(
                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                    verticalArrangement = Arrangement.spacedBy(4.dp),
                                ) {
                                    Text(
                                        text = m.displayName,
                                        fontWeight = FontWeight.SemiBold,
                                        fontSize = 14.5.sp,
                                        color = if (m.accessible) colors.fg else colors.fgMuted,
                                    )
                                    Surface(shape = RoundedCornerShape(6.dp), color = colors.canvas) {
                                        Text(
                                            text = creditsText,
                                            fontSize = 11.sp,
                                            color = colors.fgMuted,
                                            modifier = Modifier.padding(horizontal = 6.dp, vertical = 1.dp),
                                        )
                                    }
                                    if (m.supportsEdits) {
                                        Surface(shape = RoundedCornerShape(6.dp), color = colors.canvas) {
                                            Text(
                                                text = "支持改图",
                                                fontSize = 11.sp,
                                                color = colors.fgMuted,
                                                modifier = Modifier.padding(horizontal = 6.dp, vertical = 1.dp),
                                            )
                                        }
                                    }
                                    if (tierTag != null) {
                                        Surface(
                                            shape = RoundedCornerShape(999.dp),
                                            color = if (m.accessible) colors.canvas else colors.dangerWeak,
                                        ) {
                                            Text(
                                                text = if (m.accessible) m.minTier.uppercase() else "🔒 $tierTag",
                                                fontSize = 10.5.sp,
                                                color = if (m.accessible) colors.fgMuted else colors.danger,
                                                modifier = Modifier.padding(horizontal = 7.dp, vertical = 1.dp),
                                            )
                                        }
                                    }
                                }
                                Text(
                                    text = m.description.ifBlank { "支持比例：${m.supportedRatios.joinToString(" / ")}" },
                                    fontSize = 12.sp,
                                    color = colors.fgFaint,
                                    maxLines = 2,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                            if (selected) {
                                Icon(Icons.Default.Check, contentDescription = null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(18.dp))
                            }
                        }
                    }
                }
            }
            Spacer(modifier = Modifier.height(64.dp))
        }
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class, ExperimentalLayoutApi::class)
@Composable
fun McpServersSettingsScreen(
    vm: SettingsViewModel,
    onBack: () -> Unit,
) {
    val ui by vm.ui.collectAsState()
    val colors = LocalWhitzColors.current
    var editorOpen by remember { mutableStateOf(false) }
    var editingServer by remember { mutableStateOf<McpServerItem?>(null) }
    var deleteTarget by remember { mutableStateOf<McpServerItem?>(null) }
    var jsonImportOpen by remember { mutableStateOf(false) }
    var jsonRawInput by remember { mutableStateOf("") }

    LaunchedEffect(Unit) {
        vm.clearFeedback()
        vm.loadMcpServers()
    }

    CollapsibleTopBar(
        title = "外部 MCP 服务",
        onBack = onBack,
        applyImePadding = true,
        actions = {
            IconButton(onClick = { vm.loadMcpServers() }) {
                Icon(Icons.Default.Refresh, contentDescription = "刷新", tint = colors.fgMuted)
            }
            IconButton(onClick = {
                editingServer = null
                vm.clearMcpProbe()
                editorOpen = true
            }) {
                Icon(Icons.Default.Add, contentDescription = "接入 MCP", tint = colors.fg)
            }
        },
        overlay = { WhitzOneHandedBackDock(onBack = onBack) },
    ) { topPadding ->
        Column(
            modifier = Modifier
                .widthIn(max = 840.dp)
                .fillMaxSize()
                .padding(top = topPadding)
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (!ui.error.isNullOrBlank()) {
                Surface(shape = RoundedCornerShape(12.dp), color = colors.dangerWeak, modifier = Modifier.fillMaxWidth()) {
                    Text(ui.error!!, color = colors.danger, fontSize = 13.sp, modifier = Modifier.padding(12.dp))
                }
            }
            if (!ui.message.isNullOrBlank()) {
                Surface(shape = RoundedCornerShape(12.dp), color = colors.active, modifier = Modifier.fillMaxWidth()) {
                    Text(ui.message!!, color = colors.fg, fontSize = 13.sp, modifier = Modifier.padding(12.dp))
                }
            }

            Text(
                text = "接入支持 Streamable HTTP 或 SSE 的外部 MCP 服务器，支持精选免 OAuth 模板、JSON 一键导入与单工具策略。",
                fontSize = 13.sp,
                color = colors.fgMuted,
            )

            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(
                    onClick = { jsonImportOpen = true },
                    shapes = ButtonDefaults.shapesFor(36.dp),
                ) {
                    Text("粘贴 JSON 导入", fontSize = 12.5.sp)
                }
            }

            if (ui.mcpTemplates.isNotEmpty()) {
                Surface(
                    shape = RoundedCornerShape(16.dp),
                    color = colors.surface,
                    border = BorderStroke(0.5.dp, colors.line),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column(
                        modifier = Modifier.padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Text(
                            text = "精选免 OAuth MCP 模板（一键接入）",
                            fontSize = 13.5.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = colors.fg,
                        )
                        ui.mcpTemplates.forEach { tpl ->
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                Column(modifier = Modifier.weight(1f)) {
                                    Text(tpl.name, fontSize = 13.sp, fontWeight = FontWeight.Medium, color = colors.fg)
                                    Text(
                                        tpl.description,
                                        fontSize = 11.5.sp,
                                        color = colors.fgMuted,
                                        maxLines = 2,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                }
                                TextButton(
                                    onClick = {
                                        if (tpl.authType == "none") {
                                            vm.saveMcpServer(
                                                editingId = null,
                                                name = tpl.name,
                                                slug = tpl.slug,
                                                description = tpl.description,
                                                transport = tpl.transport,
                                                url = tpl.url,
                                                authType = "none",
                                                token = null,
                                                headers = null,
                                                enabled = true,
                                            )
                                        } else {
                                            jsonRawInput = """
                                                {
                                                  "mcpServers": {
                                                    "${tpl.slug}": {
                                                      "url": "${tpl.url}",
                                                      "headers": {
                                                        "${if (tpl.authType == "bearer") "Authorization" else (tpl.headerKey ?: "x-api-key")}": "${if (tpl.authType == "bearer") "Bearer YOUR_API_KEY" else "YOUR_API_KEY"}"
                                                      }
                                                    }
                                                  }
                                                }
                                            """.trimIndent()
                                            jsonImportOpen = true
                                        }
                                    },
                                ) {
                                    Text(if (tpl.authType == "none") "一键接入" else "填入 Key", fontSize = 12.sp)
                                }
                            }
                        }
                    }
                }
            }

            if (ui.mcpLoading && ui.mcpServers.isEmpty()) {
                Box(modifier = Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
                    WhitzLoadingIndicator()
                }
            } else if (ui.mcpServers.isEmpty()) {
                Surface(
                    shape = RoundedCornerShape(16.dp),
                    color = colors.surface,
                    border = BorderStroke(0.5.dp, colors.line),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column(
                        modifier = Modifier.padding(24.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        Text("暂未接入任何外部 MCP 服务", fontSize = 14.sp, color = colors.fgMuted)
                        Button(
                            onClick = {
                                editingServer = null
                                vm.clearMcpProbe()
                                editorOpen = true
                            },
                            shapes = ButtonDefaults.shapesFor(38.dp),
                        ) {
                            Icon(Icons.Default.Add, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(modifier = Modifier.width(6.dp))
                            Text("接入第一个 MCP")
                        }
                    }
                }
            } else {
                ui.mcpServers.forEach { srv ->
                    Surface(
                        shape = RoundedCornerShape(16.dp),
                        color = colors.surface,
                        border = BorderStroke(0.5.dp, colors.line),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Column(
                            modifier = Modifier.padding(14.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Column(modifier = Modifier.weight(1f)) {
                                    Row(
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                                    ) {
                                        Text(srv.name, fontWeight = FontWeight.SemiBold, fontSize = 15.sp, color = colors.fg)
                                        Surface(
                                            shape = RoundedCornerShape(999.dp),
                                            color = when (srv.lastStatus) {
                                                "connected" -> colors.active
                                                "failed" -> colors.dangerWeak
                                                else -> colors.canvas
                                            },
                                        ) {
                                            Text(
                                                text = when (srv.lastStatus) {
                                                    "connected" -> "已连接"
                                                    "failed" -> "异常"
                                                    else -> "已配置"
                                                },
                                                fontSize = 10.5.sp,
                                                color = if (srv.lastStatus == "failed") colors.danger else colors.fgMuted,
                                                modifier = Modifier.padding(horizontal = 7.dp, vertical = 2.dp),
                                            )
                                        }
                                    }
                                    Text(
                                        text = "${srv.transport} · ${srv.url}",
                                        fontSize = 12.sp,
                                        color = colors.fgFaint,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                }
                                LiquidGlassSwitch(
                                    checked = srv.enabled,
                                    onCheckedChange = { vm.toggleMcpServerEnabled(srv) },
                                )
                            }

                            if (!srv.lastError.isNullOrBlank()) {
                                Text(srv.lastError!!, fontSize = 12.sp, color = colors.danger)
                            }

                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                OutlinedButton(
                                    onClick = { vm.syncMcpServer(srv) },
                                    enabled = ui.mcpSyncingId != srv.id,
                                    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp),
                                    modifier = Modifier.height(32.dp),
                                ) {
                                    Text(if (ui.mcpSyncingId == srv.id) "同步中..." else "同步工具 (${srv.tools.size})", fontSize = 12.sp)
                                }
                                OutlinedButton(
                                    onClick = {
                                        editingServer = srv
                                        vm.clearMcpProbe()
                                        editorOpen = true
                                    },
                                    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp),
                                    modifier = Modifier.height(32.dp),
                                ) {
                                    Icon(Icons.Default.Edit, contentDescription = null, modifier = Modifier.size(13.dp))
                                    Spacer(modifier = Modifier.width(4.dp))
                                    Text("编辑", fontSize = 12.sp)
                                }
                                IconButton(
                                    onClick = { deleteTarget = srv },
                                    modifier = Modifier.size(32.dp),
                                ) {
                                    Icon(Icons.Default.Delete, contentDescription = "删除", tint = colors.danger, modifier = Modifier.size(16.dp))
                                }
                            }

                            if (srv.tools.isNotEmpty()) {
                                HorizontalDivider(color = colors.line)
                                srv.tools.forEach { tool ->
                                    val isDisabled = tool.name in srv.disabledTools
                                    val isHitl = tool.name in srv.hitlTools
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        verticalAlignment = Alignment.CenterVertically,
                                    ) {
                                        Column(modifier = Modifier.weight(1f)) {
                                            Text(tool.name, fontSize = 13.sp, fontWeight = FontWeight.Medium, color = colors.fg)
                                            if (tool.description.isNotBlank()) {
                                                Text(
                                                    tool.description,
                                                    fontSize = 11.5.sp,
                                                    color = colors.fgFaint,
                                                    maxLines = 2,
                                                    overflow = TextOverflow.Ellipsis,
                                                )
                                            }
                                        }
                                        TextButton(
                                            onClick = { vm.toggleMcpToolHitl(srv, tool.name) },
                                            contentPadding = PaddingValues(horizontal = 6.dp),
                                        ) {
                                            Text(
                                                text = if (isHitl) "需确认" else "自动",
                                                fontSize = 11.5.sp,
                                                color = if (isHitl) colors.warning else colors.fgMuted,
                                            )
                                        }
                                        LiquidGlassSwitch(
                                            checked = !isDisabled,
                                            onCheckedChange = { vm.toggleMcpToolDisabled(srv, tool.name) },
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Spacer(modifier = Modifier.height(6.dp))
            HorizontalDivider(color = colors.line)
            Spacer(modifier = Modifier.height(4.dp))
            Text("生图模型（内置绘图与改图）", fontWeight = FontWeight.SemiBold, fontSize = 15.sp, color = colors.fg)
            Text(
                "对话中触发图片生成或修改工作区图片时将使用此处选定的模型，主页无需额外选择。",
                fontSize = 12.5.sp,
                color = colors.fgMuted,
            )

            val isDefaultImg = ui.selectedImageModelId.isNullOrBlank()
            Surface(
                shape = RoundedCornerShape(16.dp),
                color = if (isDefaultImg) colors.active else colors.surface,
                border = BorderStroke(1.dp, if (isDefaultImg) MaterialTheme.colorScheme.primary else colors.line),
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(16.dp))
                    .clickable(enabled = !ui.savingImageModel) { vm.selectImageModel(null) },
            ) {
                Row(
                    modifier = Modifier.padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    RadioButton(
                        selected = isDefaultImg,
                        enabled = !ui.savingImageModel,
                        onClick = { vm.selectImageModel(null) },
                    )
                    Spacer(modifier = Modifier.width(6.dp))
                    Column(modifier = Modifier.weight(1f)) {
                        Text("跟随系统默认", fontWeight = FontWeight.SemiBold, fontSize = 15.sp, color = colors.fg)
                        Text("使用当前会员档位下管理员指定的默认生图模型", fontSize = 12.5.sp, color = colors.fgMuted)
                    }
                    if (isDefaultImg) {
                        Icon(Icons.Default.Check, contentDescription = null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(18.dp))
                    }
                }
            }

            if (ui.imageModelsLoading && ui.imageModels.isEmpty()) {
                Box(modifier = Modifier.fillMaxWidth().padding(24.dp), contentAlignment = Alignment.Center) {
                    WhitzLoadingIndicator()
                }
            } else {
                ui.imageModels.forEach { m ->
                    val selected = ui.selectedImageModelId == m.id
                    val creditsText = "${if (m.creditsPerImage % 1.0 == 0.0) m.creditsPerImage.toInt() else m.creditsPerImage} 积分/次"
                    val tierTag = when (m.minTier.lowercase()) {
                        "pro" -> "Pro 专属"
                        "plus" -> "Plus 专属"
                        else -> null
                    }
                    Surface(
                        shape = RoundedCornerShape(16.dp),
                        color = if (selected) colors.active else colors.surface,
                        border = BorderStroke(1.dp, if (selected) MaterialTheme.colorScheme.primary else colors.line),
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(16.dp))
                            .clickable(enabled = !ui.savingImageModel) { vm.selectImageModel(m.id) },
                    ) {
                        Row(
                            modifier = Modifier.padding(14.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            RadioButton(
                                selected = selected,
                                enabled = m.accessible && !ui.savingImageModel,
                                onClick = { vm.selectImageModel(m.id) },
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            ModelProviderIcon(
                                iconName = m.icon,
                                fallbackText = m.providerName.ifBlank { m.displayName },
                                size = 24.dp,
                            )
                            Spacer(modifier = Modifier.width(10.dp))
                            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                FlowRow(
                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                    verticalArrangement = Arrangement.spacedBy(4.dp),
                                ) {
                                    Text(
                                        text = m.displayName,
                                        fontWeight = FontWeight.SemiBold,
                                        fontSize = 14.5.sp,
                                        color = if (m.accessible) colors.fg else colors.fgMuted,
                                    )
                                    Surface(shape = RoundedCornerShape(6.dp), color = colors.canvas) {
                                        Text(
                                            text = creditsText,
                                            fontSize = 11.sp,
                                            color = colors.fgMuted,
                                            modifier = Modifier.padding(horizontal = 6.dp, vertical = 1.dp),
                                        )
                                    }
                                    if (m.supportsEdits) {
                                        Surface(shape = RoundedCornerShape(6.dp), color = colors.canvas) {
                                            Text(
                                                text = "支持改图",
                                                fontSize = 11.sp,
                                                color = colors.fgMuted,
                                                modifier = Modifier.padding(horizontal = 6.dp, vertical = 1.dp),
                                            )
                                        }
                                    }
                                    if (tierTag != null) {
                                        Surface(
                                            shape = RoundedCornerShape(999.dp),
                                            color = if (m.accessible) colors.canvas else colors.dangerWeak,
                                        ) {
                                            Text(
                                                text = if (m.accessible) m.minTier.uppercase() else "🔒 $tierTag",
                                                fontSize = 10.5.sp,
                                                color = if (m.accessible) colors.fgMuted else colors.danger,
                                                modifier = Modifier.padding(horizontal = 7.dp, vertical = 1.dp),
                                            )
                                        }
                                    }
                                }
                                Text(
                                    text = m.description.ifBlank { "支持比例：${m.supportedRatios.joinToString(" / ")}" },
                                    fontSize = 12.sp,
                                    color = colors.fgFaint,
                                    maxLines = 2,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                            if (selected) {
                                Icon(Icons.Default.Check, contentDescription = null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(18.dp))
                            }
                        }
                    }
                }
            }
            Spacer(modifier = Modifier.height(64.dp))
        }
    }

    if (editorOpen) {
        McpServerEditorDialog(
            initial = editingServer,
            saving = ui.mcpSaving,
            probing = ui.mcpProbing,
            probeResult = ui.mcpProbeResult,
            onProbe = { transport, url, authType, token, headers ->
                vm.probeMcpServer(transport, url, authType, token, headers)
            },
            onSave = { name, slug, desc, transport, url, authType, token, headers, enabled ->
                vm.saveMcpServer(
                    editingId = editingServer?.id,
                    name = name,
                    slug = slug,
                    description = desc,
                    transport = transport,
                    url = url,
                    authType = authType,
                    token = token,
                    headers = headers,
                    enabled = enabled,
                    onSuccess = { editorOpen = false },
                )
            },
            onDismiss = { if (!ui.mcpSaving) editorOpen = false },
        )
    }

    if (jsonImportOpen) {
        LiquidGlassAlertDialog(
            onDismissRequest = { if (!ui.mcpSaving) jsonImportOpen = false },
            title = { Text("粘贴 JSON 一键导入 MCP", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        "粘贴 Claude Desktop / Cursor 风格的 mcpServers JSON 配置片段（仅支持远程 HTTP/SSE URL）。",
                        fontSize = 12.sp,
                        color = colors.fgMuted,
                    )
                    OutlinedTextField(
                        value = jsonRawInput,
                        onValueChange = { jsonRawInput = it },
                        minLines = 6,
                        maxLines = 12,
                        placeholder = { Text("{\"mcpServers\":{\"context7\":{\"url\":\"https://mcp.context7.com/mcp\"}}}") },
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
            },
            dismissButton = {
                TextButton(enabled = !ui.mcpSaving, onClick = { jsonImportOpen = false }) { Text("取消") }
            },
            confirmButton = {
                Button(
                    enabled = !ui.mcpSaving && jsonRawInput.isNotBlank(),
                    shapes = ButtonDefaults.shapesFor(36.dp),
                    onClick = {
                        vm.importMcpJson(jsonRawInput) {
                            jsonImportOpen = false
                            jsonRawInput = ""
                        }
                    },
                ) {
                    Text(if (ui.mcpSaving) "导入中…" else "解析并导入")
                }
            },
        )
    }

    deleteTarget?.let { srv ->
        LiquidGlassAlertDialog(
            onDismissRequest = { deleteTarget = null },
            title = { Text("删除外部 MCP", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = { Text("确定要删除「${srv.name}」吗？删除后对话将无法调用该服务的工具。", color = colors.fgMuted) },
            dismissButton = { TextButton(onClick = { deleteTarget = null }) { Text("取消") } },
            confirmButton = {
                Button(
                    onClick = {
                        vm.deleteMcpServer(srv.id)
                        deleteTarget = null
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = colors.danger),
                ) { Text("删除") }
            },
        )
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
private fun McpServerEditorDialog(
    initial: McpServerItem?,
    saving: Boolean,
    probing: Boolean,
    probeResult: com.glassous.whitz.core.model.McpProbeResult?,
    onProbe: (transport: String, url: String, authType: String, token: String?, headers: Map<String, String>?) -> Unit,
    onSave: (
        name: String,
        slug: String?,
        desc: String,
        transport: String,
        url: String,
        authType: String,
        token: String?,
        headers: Map<String, String>?,
        enabled: Boolean,
    ) -> Unit,
    onDismiss: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    var name by remember(initial?.id) { mutableStateOf(initial?.name ?: "") }
    var slug by remember(initial?.id) { mutableStateOf(initial?.slug ?: "") }
    var desc by remember(initial?.id) { mutableStateOf(initial?.description ?: "") }
    var transport by remember(initial?.id) { mutableStateOf(initial?.transport ?: "streamable_http") }
    var url by remember(initial?.id) { mutableStateOf(initial?.url ?: "") }
    var authType by remember(initial?.id) { mutableStateOf(initial?.authType ?: "none") }
    var token by remember(initial?.id) { mutableStateOf("") }
    var headersRaw by remember(initial?.id) { mutableStateOf("") }
    var enabled by remember(initial?.id) { mutableStateOf(initial?.enabled ?: true) }

    fun parseHeaders(): Map<String, String>? {
        val map = linkedMapOf<String, String>()
        headersRaw.lines().forEach { line ->
            val idx = line.indexOf(':')
            if (idx > 0) {
                val k = line.substring(0, idx).trim()
                val v = line.substring(idx + 1).trim()
                if (k.isNotEmpty()) map[k] = v
            }
        }
        return map.takeIf { it.isNotEmpty() }
    }

    LiquidGlassAlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(if (initial == null) "接入外部 MCP" else "编辑 MCP 服务", fontWeight = FontWeight.SemiBold, color = colors.fg) },
        text = {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(max = 420.dp)
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                WhitzTextField(value = name, onValueChange = { name = it }, placeholder = "服务名称（必填）", modifier = Modifier.fillMaxWidth())
                if (initial == null) {
                    WhitzTextField(value = slug, onValueChange = { slug = it }, placeholder = "英文标识 slug（可选）", modifier = Modifier.fillMaxWidth())
                }
                WhitzTextField(value = desc, onValueChange = { desc = it }, placeholder = "简介（可选）", modifier = Modifier.fillMaxWidth())
                WhitzTextField(value = url, onValueChange = { url = it }, placeholder = "服务端 URL（https://...）", modifier = Modifier.fillMaxWidth())

                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("streamable_http" to "Streamable HTTP", "sse" to "SSE").forEach { (key, label) ->
                        val active = transport == key
                        Surface(
                            shape = RoundedCornerShape(999.dp),
                            color = if (active) MaterialTheme.colorScheme.primary else colors.surface,
                            modifier = Modifier.clip(RoundedCornerShape(999.dp)).clickable { transport = key },
                        ) {
                            Text(
                                text = label,
                                fontSize = 11.5.sp,
                                color = if (active) MaterialTheme.colorScheme.onPrimary else colors.fgMuted,
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                            )
                        }
                    }
                }

                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("none" to "无鉴权", "bearer" to "Bearer", "headers" to "Headers").forEach { (key, label) ->
                        val active = authType == key
                        Surface(
                            shape = RoundedCornerShape(999.dp),
                            color = if (active) MaterialTheme.colorScheme.primary else colors.surface,
                            modifier = Modifier.clip(RoundedCornerShape(999.dp)).clickable { authType = key },
                        ) {
                            Text(
                                text = label,
                                fontSize = 11.5.sp,
                                color = if (active) MaterialTheme.colorScheme.onPrimary else colors.fgMuted,
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                            )
                        }
                    }
                }

                if (authType == "bearer") {
                    WhitzTextField(
                        value = token,
                        onValueChange = { token = it },
                        placeholder = if (initial?.hasCredentials == true) "留空则保留原 Token" else "输入 Bearer Token",
                        modifier = Modifier.fillMaxWidth(),
                    )
                } else if (authType == "headers") {
                    WhitzTextField(
                        value = headersRaw,
                        onValueChange = { headersRaw = it },
                        placeholder = "每行一个 Header，格式：Key: Value",
                        singleLine = false,
                        modifier = Modifier.fillMaxWidth(),
                    )
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text("启用该服务", fontSize = 13.sp, color = colors.fg)
                    LiquidGlassSwitch(checked = enabled, onCheckedChange = { enabled = it })
                }

                OutlinedButton(
                    onClick = { onProbe(transport, url, authType, token, parseHeaders()) },
                    enabled = !probing && url.isNotBlank(),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text(if (probing) "正在测试连通性..." else "测试连接并探测工具")
                }

                probeResult?.let { res ->
                    Surface(
                        shape = RoundedCornerShape(10.dp),
                        color = if (res.ok) colors.active else colors.dangerWeak,
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text(
                            text = if (res.ok) "连接成功，发现 ${res.tools.size} 个工具" else (res.error ?: "连接失败"),
                            fontSize = 12.sp,
                            color = if (res.ok) colors.fg else colors.danger,
                            modifier = Modifier.padding(10.dp),
                        )
                    }
                }
            }
        },
        dismissButton = { TextButton(enabled = !saving, onClick = onDismiss) { Text("取消") } },
        confirmButton = {
            Button(
                enabled = !saving && name.isNotBlank() && url.isNotBlank(),
                shapes = ButtonDefaults.shapesFor(36.dp),
                onClick = { onSave(name, slug, desc, transport, url, authType, token, parseHeaders(), enabled) },
            ) {
                Text(if (saving) "保存中..." else "保存")
            }
        },
    )
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class, ExperimentalLayoutApi::class)
@Composable
fun ProactiveSettingsScreen(
    vm: SettingsViewModel,
    onBack: () -> Unit,
) {
    val ui by vm.ui.collectAsState()
    val colors = LocalWhitzColors.current

    var enabled by remember { mutableStateOf(true) }
    var frequency by remember { mutableStateOf("medium") }
    var preferenceChosen by remember { mutableStateOf(false) }
    var quietStart by remember { mutableStateOf("22:30") }
    var quietEnd by remember { mutableStateOf("08:00") }
    var weeklyLimit by remember { mutableStateOf(2) }
    var avatarBlendConsent by remember { mutableStateOf(true) }
    var categories by remember {
        mutableStateOf(
            mapOf(
                "festival" to true,
                "milestone" to true,
                "campaign" to true,
                "reactivation" to false,
                "checkin" to true,
            ),
        )
    }
    var topics by remember { mutableStateOf(listOf("checkin", "todo_reminder", "feed_digest", "care_followup")) }

    var chName by remember { mutableStateOf("") }
    var chType by remember { mutableStateOf("bark") }
    var chUrl by remember { mutableStateOf("") }
    var chEmail by remember { mutableStateOf("") }

    LaunchedEffect(Unit) {
        vm.clearFeedback()
        vm.loadProactive()
    }

    LaunchedEffect(ui.proactiveSettings) {
        val s = ui.proactiveSettings
        enabled = s.enabled
        frequency = s.frequency
        preferenceChosen = false
        quietStart = s.quietHoursStart
        quietEnd = s.quietHoursEnd
        weeklyLimit = s.weeklyCampaignLimit
        avatarBlendConsent = s.avatarBlendConsent
        categories = categories + s.categories
        topics = s.topics
    }

    CollapsibleTopBar(
        title = "主动触达与通知",
        onBack = onBack,
        applyImePadding = true,
        actions = {
            IconButton(onClick = { vm.loadProactive() }) {
                Icon(Icons.Default.Refresh, contentDescription = "刷新", tint = colors.fgMuted)
            }
        },
        overlay = { WhitzOneHandedBackDock(onBack = onBack) },
    ) { topPadding ->
        Column(
            modifier = Modifier
                .widthIn(max = 840.dp)
                .fillMaxSize()
                .padding(top = topPadding)
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (!ui.error.isNullOrBlank()) {
                Surface(shape = RoundedCornerShape(12.dp), color = colors.dangerWeak, modifier = Modifier.fillMaxWidth()) {
                    Text(ui.error!!, color = colors.danger, fontSize = 13.sp, modifier = Modifier.padding(12.dp))
                }
            }
            if (!ui.message.isNullOrBlank()) {
                Surface(shape = RoundedCornerShape(12.dp), color = colors.active, modifier = Modifier.fillMaxWidth()) {
                    Text(ui.message!!, color = colors.fg, fontSize = 13.sp, modifier = Modifier.padding(12.dp))
                }
            }

            if (ui.proactiveLoading) {
                Box(modifier = Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
                    WhitzLoadingIndicator()
                }
            } else {
                // Proactive settings card
                Surface(
                    shape = RoundedCornerShape(18.dp),
                    color = colors.surface,
                    border = BorderStroke(0.5.dp, colors.line),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text("启用助理主动消息", fontSize = 14.5.sp, fontWeight = FontWeight.SemiBold, color = colors.fg)
                                Text("在合适时机向主对话主动问候、提醒待办或跟进话题", fontSize = 12.sp, color = colors.fgMuted)
                            }
                            LiquidGlassSwitch(checked = enabled, onCheckedChange = { enabled = it })
                        }

                        Text("日常主动程度", fontSize = 12.5.sp, color = colors.fgMuted)
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            listOf("off" to "关闭", "low" to "克制", "medium" to "自然", "high" to "热情")
                                .forEach { (k, label) ->
                                    FilterChip(
                                        selected = frequency == k,
                                        onClick = { frequency = k; preferenceChosen = true },
                                        label = { Text(label, fontSize = 12.sp) },
                                    )
                                }
                        }

                        Text(
                            when (frequency) {
                                "off" -> "暂停日常联系，生日和纪念日可单独设置。"
                                "low" -> "只有明确值得跟进的事情才会联系你。"
                                "high" -> "更愿意分享和跟进，你忙时也会减少联系。"
                                else -> "跟随你们的聊天节奏，选择合适的时机。"
                            },
                            fontSize = 12.sp, color = colors.fgMuted,
                        )
                        if (frequency != "off") {
                            Text("长期没有互动时会逐渐减少直至暂停，重新聊天后逐步恢复。", fontSize = 12.sp, color = colors.fgMuted)
                        }
                        if (ui.proactiveSettings.legacyLimits && !preferenceChosen) {
                            Text("仍保留原有次数和间隔限制。重新选择档位并保存后改用自适应设置。", fontSize = 12.sp, color = colors.fgMuted)
                        }

                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                            OutlinedTextField(
                                value = quietStart,
                                onValueChange = { quietStart = it },
                                label = { Text("免打扰开始 (HH:MM)") },
                                singleLine = true,
                                modifier = Modifier.weight(1f),
                            )
                            OutlinedTextField(
                                value = quietEnd,
                                onValueChange = { quietEnd = it },
                                label = { Text("免打扰结束 (HH:MM)") },
                                singleLine = true,
                                modifier = Modifier.weight(1f),
                            )
                        }

                        Text("消息分类开关", fontSize = 12.5.sp, color = colors.fgMuted)
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            listOf(
                                "festival" to "节日祝福",
                                "milestone" to "生日与周年",
                                "campaign" to "特别活动",
                                "reactivation" to "久别问候",
                                "checkin" to "日常问候",
                            ).forEach { (k, label) ->
                                val selected = categories[k] == true
                                FilterChip(
                                    selected = selected,
                                    onClick = { categories = categories + (k to !selected) },
                                    label = { Text(label, fontSize = 12.sp) },
                                )
                            }
                        }

                        Text("每周彩蛋上限", fontSize = 12.5.sp, color = colors.fgMuted)
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            listOf(0 to "关闭", 1 to "1条/周", 2 to "2条/周", 3 to "3条/周").forEach { (n, label) ->
                                FilterChip(
                                    selected = weeklyLimit == n,
                                    onClick = { weeklyLimit = n },
                                    label = { Text(label, fontSize = 12.sp) },
                                )
                            }
                        }

                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text("融合我的头像生成贺卡（Pro）", fontSize = 13.5.sp, fontWeight = FontWeight.Medium, color = colors.fg)
                                Text("关闭后仍可收到无头像融合的节日配图", fontSize = 11.5.sp, color = colors.fgMuted)
                            }
                            LiquidGlassSwitch(checked = avatarBlendConsent, onCheckedChange = { avatarBlendConsent = it })
                        }

                        Text("允许话题", fontSize = 12.5.sp, color = colors.fgMuted)
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            listOf(
                                "checkin" to "日常问候",
                                "todo_reminder" to "待办提醒",
                                "feed_digest" to "订阅精选",
                                "care_followup" to "话题跟进",
                            ).forEach { (k, label) ->
                                val selected = k in topics
                                FilterChip(
                                    selected = selected,
                                    onClick = {
                                        topics = if (selected) topics - k else topics + k
                                    },
                                    label = { Text(label, fontSize = 12.sp) },
                                )
                            }
                        }

                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            Button(
                                onClick = {
                                    vm.updateProactive(
                                        com.glassous.whitz.core.network.ProactiveSettingsUpdateRequest(
                                            enabled = enabled.takeIf { it != ui.proactiveSettings.enabled },
                                            frequency = frequency.takeIf { preferenceChosen },
                                            quietHoursStart = quietStart.takeIf { it != ui.proactiveSettings.quietHoursStart },
                                            quietHoursEnd = quietEnd.takeIf { it != ui.proactiveSettings.quietHoursEnd },
                                            weeklyCampaignLimit = weeklyLimit.takeIf { it != ui.proactiveSettings.weeklyCampaignLimit },
                                            avatarBlendConsent = avatarBlendConsent.takeIf { it != ui.proactiveSettings.avatarBlendConsent },
                                            categories = categories.filter { (key, value) ->
                                                ui.proactiveSettings.categories[key] != value
                                            }.takeIf { it.isNotEmpty() },
                                            topics = topics.takeIf { it != ui.proactiveSettings.topics },
                                        ),
                                    )
                                },
                                enabled = !ui.proactiveSaving,
                                shapes = ButtonDefaults.shapesFor(38.dp),
                            ) {
                                Text(if (ui.proactiveSaving) "保存中…" else "保存设置")
                            }
                            OutlinedButton(
                                onClick = { vm.triggerProactiveTest() },
                                enabled = !ui.proactiveTesting,
                                shapes = ButtonDefaults.shapesFor(38.dp),
                            ) {
                                Text(if (ui.proactiveTesting) "发送中…" else "仅向主对话试发")
                            }
                        }
                    }
                }

                // Zero-OAuth External Notification Channels
                Surface(
                    shape = RoundedCornerShape(18.dp),
                    color = colors.surface,
                    border = BorderStroke(0.5.dp, colors.line),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text("外部通知渠道（免 OAuth）", fontSize = 14.5.sp, fontWeight = FontWeight.SemiBold, color = colors.fg)
                        Text(
                            "支持 Bark、飞书/钉钉/企业微信 Webhook 或邮件，主动消息将同步推送。",
                            fontSize = 12.sp,
                            color = colors.fgMuted,
                        )
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            listOf("bark" to "Bark", "feishu" to "飞书", "dingtalk" to "钉钉", "wecom" to "企微", "webhook" to "Webhook", "email" to "邮件")
                                .forEach { (k, label) ->
                                    FilterChip(
                                        selected = chType == k,
                                        onClick = { chType = k },
                                        label = { Text(label, fontSize = 11.5.sp) },
                                    )
                                }
                        }
                        OutlinedTextField(
                            value = chName,
                            onValueChange = { chName = it },
                            label = { Text("渠道名称") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth(),
                        )
                        if (chType == "email") {
                            OutlinedTextField(
                                value = chEmail,
                                onValueChange = { chEmail = it },
                                label = { Text("收件邮箱") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth(),
                            )
                        } else {
                            OutlinedTextField(
                                value = chUrl,
                                onValueChange = { chUrl = it },
                                label = { Text("Bark / Webhook URL") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth(),
                            )
                        }
                        Button(
                            onClick = {
                                vm.addNotificationChannel(chName, chType, chUrl, chEmail) {
                                    chName = ""
                                    chUrl = ""
                                    chEmail = ""
                                }
                            },
                            enabled = !ui.addingChannel && chName.isNotBlank(),
                            shapes = ButtonDefaults.shapesFor(38.dp),
                        ) {
                            Text(if (ui.addingChannel) "添加中…" else "添加通知渠道")
                        }

                        ui.notificationChannels.forEach { ch ->
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                Column(modifier = Modifier.weight(1f)) {
                                    Text("${ch.name} (${ch.channelType})", fontSize = 13.sp, fontWeight = FontWeight.Medium, color = colors.fg)
                                    if (!ch.configHint.isNullOrBlank()) {
                                        Text(ch.configHint, fontSize = 11.sp, color = colors.fgMuted, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    }
                                }
                                TextButton(onClick = { vm.testNotificationChannel(ch.id, ch.name) }) {
                                    Text("测试", fontSize = 12.sp)
                                }
                                TextButton(onClick = { vm.deleteNotificationChannel(ch.id) }) {
                                    Text("删除", fontSize = 12.sp, color = colors.danger)
                                }
                            }
                        }
                    }
                }
            }
            Spacer(Modifier.height(72.dp))
        }
    }
}
