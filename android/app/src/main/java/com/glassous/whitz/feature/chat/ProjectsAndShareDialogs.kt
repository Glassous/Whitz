@file:OptIn(ExperimentalMaterial3Api::class, ExperimentalMaterial3ExpressiveApi::class)

package com.glassous.whitz.feature.chat

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.glassous.whitz.core.model.ConversationFile
import com.glassous.whitz.core.model.ConversationShare
import com.glassous.whitz.core.model.Message
import com.glassous.whitz.core.model.MessageQuote
import com.glassous.whitz.core.model.Project
import com.glassous.whitz.core.model.PublicModelItem
import com.glassous.whitz.core.model.ShareSensitiveCheckResult
import com.glassous.whitz.ui.theme.LocalWhitzColors
import kotlinx.coroutines.launch

@Composable
fun ProjectEditorDialog(
    project: Project?,
    models: List<PublicModelItem>,
    libraryFiles: List<ConversationFile>,
    onLoadDetail: suspend (String) -> Set<String>,
    onSave: suspend (
        editingId: String?,
        name: String,
        icon: String,
        description: String,
        systemPrompt: String,
        memoryMode: String,
        defaultModelId: String?,
        selectedFileIds: List<String>,
        existingFileIds: Set<String>,
    ) -> Project,
    onDelete: suspend (String) -> Unit,
    onDismiss: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val scope = rememberCoroutineScope()
    val isEdit = project != null

    var name by remember(project?.id) { mutableStateOf(project?.name ?: "") }
    var icon by remember(project?.id) { mutableStateOf(project?.icon?.ifBlank { "📁" } ?: "📁") }
    var description by remember(project?.id) { mutableStateOf(project?.description ?: "") }
    var systemPrompt by remember(project?.id) { mutableStateOf(project?.systemPrompt ?: "") }
    var memoryMode by remember(project?.id) { mutableStateOf(project?.memoryMode ?: "inherit") }
    var defaultModelId by remember(project?.id) { mutableStateOf(project?.defaultModelId) }
    var existingFileIds by remember(project?.id) { mutableStateOf<Set<String>>(emptySet()) }
    var selectedFileIds by remember(project?.id) { mutableStateOf<List<String>>(emptyList()) }
    var saving by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(project?.id) {
        if (project != null) {
            try {
                val ids = onLoadDetail(project.id)
                existingFileIds = ids
                selectedFileIds = ids.toList()
            } catch (_: Throwable) {
            }
        }
    }

    AlertDialog(
        onDismissRequest = { if (!saving && !deleting) onDismiss() },
        containerColor = colors.canvas,
        title = {
            Text(
                if (isEdit) "编辑项目空间" else "新建项目空间",
                fontWeight = FontWeight.SemiBold,
                color = colors.fg,
            )
        },
        text = {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(max = 440.dp)
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = icon,
                        onValueChange = { if (it.length <= 4) icon = it },
                        label = { Text("图标") },
                        singleLine = true,
                        modifier = Modifier.width(72.dp),
                    )
                    OutlinedTextField(
                        value = name,
                        onValueChange = { name = it },
                        label = { Text("项目名称") },
                        singleLine = true,
                        modifier = Modifier.weight(1f),
                    )
                }
                OutlinedTextField(
                    value = description,
                    onValueChange = { description = it },
                    label = { Text("项目简介（可选）") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = systemPrompt,
                    onValueChange = { systemPrompt = it },
                    label = { Text("专属系统提示词") },
                    minLines = 2,
                    maxLines = 4,
                    modifier = Modifier.fillMaxWidth(),
                )

                Text("记忆隔离模式", fontSize = 12.sp, fontWeight = FontWeight.Medium, color = colors.fgMuted)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterChip(
                        selected = memoryMode == "inherit",
                        onClick = { memoryMode = "inherit" },
                        label = { Text("继承全局记忆", fontSize = 12.sp) },
                    )
                    FilterChip(
                        selected = memoryMode == "isolated",
                        onClick = { memoryMode = "isolated" },
                        label = { Text("仅项目内隔离", fontSize = 12.sp) },
                    )
                }

                if (models.isNotEmpty()) {
                    Text("默认模型（可选）", fontSize = 12.sp, fontWeight = FontWeight.Medium, color = colors.fgMuted)
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        FilterChip(
                            selected = defaultModelId == null,
                            onClick = { defaultModelId = null },
                            label = { Text("跟随全局", fontSize = 11.sp) },
                        )
                        models.take(3).forEach { m ->
                            FilterChip(
                                selected = defaultModelId == m.id,
                                onClick = { defaultModelId = m.id },
                                label = { Text(m.displayName, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                            )
                        }
                    }
                }

                if (libraryFiles.isNotEmpty()) {
                    Text(
                        "绑定项目知识库文件（已选 ${selectedFileIds.size}）",
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Medium,
                        color = colors.fgMuted,
                    )
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .background(colors.surface)
                            .padding(6.dp),
                    ) {
                        libraryFiles.take(15).forEach { f ->
                            val checked = f.id in selectedFileIds
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable {
                                        selectedFileIds = if (checked) {
                                            selectedFileIds - f.id
                                        } else {
                                            selectedFileIds + f.id
                                        }
                                    }
                                    .padding(vertical = 2.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Checkbox(
                                    checked = checked,
                                    onCheckedChange = {
                                        selectedFileIds = if (checked) selectedFileIds - f.id else selectedFileIds + f.id
                                    },
                                )
                                Text(
                                    f.filename,
                                    fontSize = 12.sp,
                                    color = colors.fg,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                        }
                    }
                }

                error?.let {
                    Text(it, fontSize = 12.sp, color = colors.danger)
                }
            }
        },
        dismissButton = {
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                if (isEdit && project != null) {
                    TextButton(
                        enabled = !saving && !deleting,
                        onClick = {
                            deleting = true
                            scope.launch {
                                try {
                                    onDelete(project.id)
                                    onDismiss()
                                } catch (t: Throwable) {
                                    error = t.message ?: "删除失败"
                                } finally {
                                    deleting = false
                                }
                            }
                        },
                    ) { Text("删除", color = colors.danger) }
                }
                TextButton(enabled = !saving && !deleting, onClick = onDismiss) { Text("取消") }
            }
        },
        confirmButton = {
            Button(
                enabled = !saving && !deleting,
                onClick = {
                    if (name.isBlank()) {
                        error = "请输入项目名称"
                        return@Button
                    }
                    saving = true
                    error = null
                    scope.launch {
                        try {
                            onSave(
                                project?.id,
                                name,
                                icon,
                                description,
                                systemPrompt,
                                memoryMode,
                                defaultModelId,
                                selectedFileIds,
                                existingFileIds,
                            )
                            onDismiss()
                        } catch (t: Throwable) {
                            error = t.message ?: "保存失败"
                        } finally {
                            saving = false
                        }
                    }
                },
                shapes = ButtonDefaults.shapesFor(36.dp),
            ) {
                if (saving) CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp)
                else Text("保存")
            }
        },
    )
}

@Composable
fun ShareConversationDialog(
    conversationId: String,
    conversationTitle: String,
    isMain: Boolean,
    initialMessages: List<Message>,
    shareSensitiveCheckEnabled: Boolean,
    webBaseUrl: String,
    onLoadMessages: suspend (String) -> List<Message>,
    onLoadShares: suspend (String) -> List<ConversationShare>,
    onCheckSensitive: suspend (String, List<String>, Boolean, Boolean) -> ShareSensitiveCheckResult,
    onCreateShare: suspend (String, String?, List<String>, Boolean, Int?, Boolean) -> ConversationShare,
    onRevokeShare: suspend (String) -> Unit,
    onDismiss: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val scope = rememberCoroutineScope()
    val clipboard = LocalClipboardManager.current

    var messages by remember(conversationId) { mutableStateOf(initialMessages) }
    val selectable = remember(messages) {
        messages.filter { (it.role == "user" || it.role == "assistant") && it.status == "completed" }
    }
    var selectedIds by remember(conversationId) {
        mutableStateOf<List<String>>(
            if (isMain) emptyList() else selectable.map { it.id },
        )
    }
    var title by remember(conversationId) { mutableStateOf(conversationTitle.ifBlank { "分享的对话" }) }
    var expiresHours by remember { mutableStateOf<Int?>(null) }
    var includeReasoning by remember { mutableStateOf(false) }
    var existingShares by remember { mutableStateOf<List<ConversationShare>>(emptyList()) }
    var checking by remember { mutableStateOf(false) }
    var creating by remember { mutableStateOf(false) }
    var riskResult by remember { mutableStateOf<ShareSensitiveCheckResult?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var copiedToken by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(conversationId) {
        if (initialMessages.isEmpty()) {
            try {
                val loaded = onLoadMessages(conversationId)
                messages = loaded
                if (!isMain) {
                    selectedIds = loaded
                        .filter { (it.role == "user" || it.role == "assistant") && it.status == "completed" }
                        .map { it.id }
                }
            } catch (_: Throwable) {
            }
        }
        try {
            existingShares = onLoadShares(conversationId)
        } catch (_: Throwable) {
        }
    }

    val isAllSelectedSide = !isMain && selectable.isNotEmpty() && selectedIds.size == selectable.size

    fun buildShareUrl(token: String): String {
        val base = webBaseUrl.trimEnd('/')
        return "$base/share/$token"
    }

    fun submit(bypassCheck: Boolean) {
        error = null
        if (selectedIds.isEmpty()) {
            error = if (isMain) "主聊天仅支持手动勾选指定消息分享，请至少勾选一条消息" else "请至少勾选一条消息"
            return
        }
        scope.launch {
            if (shareSensitiveCheckEnabled && !bypassCheck) {
                checking = true
                try {
                    val res = onCheckSensitive(conversationId, selectedIds, isAllSelectedSide, includeReasoning)
                    if (res.hasRisk) {
                        riskResult = res
                        checking = false
                        return@launch
                    }
                } catch (t: Throwable) {
                    error = t.message ?: "敏感信息检测失败"
                    checking = false
                    return@launch
                }
                checking = false
            }
            creating = true
            try {
                val created = onCreateShare(
                    conversationId,
                    title,
                    selectedIds,
                    isAllSelectedSide,
                    expiresHours,
                    includeReasoning,
                )
                existingShares = listOf(created) + existingShares
                riskResult = null
                clipboard.setText(AnnotatedString(buildShareUrl(created.token)))
                copiedToken = created.token
            } catch (t: Throwable) {
                error = t.message ?: "生成分享链接失败"
            } finally {
                creating = false
            }
        }
    }

    AlertDialog(
        onDismissRequest = { if (!checking && !creating) onDismiss() },
        containerColor = colors.canvas,
        title = { Text("分享只读对话链接", fontWeight = FontWeight.SemiBold, color = colors.fg) },
        text = {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(max = 460.dp)
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                OutlinedTextField(
                    value = title,
                    onValueChange = { title = it },
                    label = { Text("分享标题") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )

                Text("有效期", fontSize = 12.sp, fontWeight = FontWeight.Medium, color = colors.fgMuted)
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    listOf(null to "永久", 24 to "24h", 168 to "7天", 720 to "30天").forEach { (h, label) ->
                        FilterChip(
                            selected = expiresHours == h,
                            onClick = { expiresHours = h },
                            label = { Text(label, fontSize = 11.sp) },
                        )
                    }
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Text("包含思考与工具过程", fontSize = 13.sp, color = colors.fg)
                    Switch(checked = includeReasoning, onCheckedChange = { includeReasoning = it })
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        "勾选消息 (${selectedIds.size}/${selectable.size})",
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Medium,
                        color = colors.fg,
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        if (!isMain) {
                            Text(
                                "全选",
                                fontSize = 12.sp,
                                color = MaterialTheme.colorScheme.primary,
                                modifier = Modifier.clickable {
                                    riskResult = null
                                    selectedIds = selectable.map { it.id }
                                },
                            )
                        } else {
                            Text("主聊天不支持全选", fontSize = 11.sp, color = colors.fgFaint)
                        }
                        Text(
                            "清空",
                            fontSize = 12.sp,
                            color = colors.fgMuted,
                            modifier = Modifier.clickable {
                                riskResult = null
                                selectedIds = emptyList()
                            },
                        )
                    }
                }

                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(max = 170.dp)
                        .clip(RoundedCornerShape(10.dp))
                        .background(colors.surface)
                        .verticalScroll(rememberScrollState())
                        .padding(6.dp),
                ) {
                    if (selectable.isEmpty()) {
                        Text("暂无可分享的已完成消息", fontSize = 12.sp, color = colors.fgFaint, modifier = Modifier.padding(12.dp))
                    } else {
                        selectable.forEach { m ->
                            val checked = m.id in selectedIds
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable {
                                        riskResult = null
                                        selectedIds = if (checked) selectedIds - m.id else selectedIds + m.id
                                    }
                                    .padding(vertical = 2.dp),
                                verticalAlignment = Alignment.Top,
                            ) {
                                Checkbox(
                                    checked = checked,
                                    onCheckedChange = {
                                        riskResult = null
                                        selectedIds = if (checked) selectedIds - m.id else selectedIds + m.id
                                    },
                                )
                                Column(modifier = Modifier.padding(top = 10.dp)) {
                                    Text(
                                        text = "${if (m.role == "user") "用户" else "助手"}：${m.content.ifBlank { "[附件消息]" }}",
                                        fontSize = 12.sp,
                                        color = colors.fg,
                                        maxLines = 2,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                }
                            }
                        }
                    }
                }

                riskResult?.takeIf { it.hasRisk }?.let { risk ->
                    Surface(
                        shape = RoundedCornerShape(12.dp),
                        color = colors.surface,
                        border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Column(modifier = Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Text(
                                "AI 敏感信息检测提示（风险：${risk.riskLevel} · 消耗 ${risk.billedTokens} Tokens）",
                                fontSize = 12.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = colors.fg,
                            )
                            Text(risk.summary, fontSize = 12.sp, color = colors.fgMuted)
                            risk.findings.take(4).forEach { f ->
                                Text(
                                    "• [${f.category}] ${f.excerpt} — ${f.reason}",
                                    fontSize = 11.sp,
                                    color = colors.fgMuted,
                                )
                            }
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                OutlinedButton(onClick = { riskResult = null }) {
                                    Text("调整勾选", fontSize = 12.sp)
                                }
                                Button(
                                    onClick = { submit(bypassCheck = true) },
                                    shapes = ButtonDefaults.shapesFor(34.dp),
                                ) {
                                    Text("确认仍然分享", fontSize = 12.sp)
                                }
                            }
                        }
                    }
                }

                error?.let { Text(it, fontSize = 12.sp, color = colors.danger) }

                if (existingShares.isNotEmpty()) {
                    Text("已创建的分享", fontSize = 12.sp, fontWeight = FontWeight.Medium, color = colors.fgMuted)
                    existingShares.forEach { s ->
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(10.dp))
                                .background(colors.surface)
                                .padding(horizontal = 10.dp, vertical = 6.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(s.title, fontSize = 12.sp, fontWeight = FontWeight.Medium, color = colors.fg, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                Text(
                                    if (s.isRevoked) "已撤销" else "${s.messageCount} 条 · 浏览 ${s.viewCount} 次",
                                    fontSize = 11.sp,
                                    color = colors.fgFaint,
                                )
                            }
                            if (!s.isRevoked) {
                                IconButton(
                                    onClick = {
                                        clipboard.setText(AnnotatedString(buildShareUrl(s.token)))
                                        copiedToken = s.token
                                    },
                                ) {
                                    Icon(
                                        if (copiedToken == s.token) Icons.Default.Check else Icons.Default.Share,
                                        contentDescription = "复制链接",
                                        modifier = Modifier.size(16.dp),
                                    )
                                }
                                IconButton(
                                    onClick = {
                                        scope.launch {
                                            onRevokeShare(s.id)
                                            existingShares = existingShares.map {
                                                if (it.id == s.id) it.copy(isRevoked = true) else it
                                            }
                                        }
                                    },
                                ) {
                                    Icon(Icons.Default.Delete, contentDescription = "撤销", modifier = Modifier.size(16.dp), tint = colors.danger)
                                }
                            }
                        }
                    }
                }
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("关闭") } },
        confirmButton = {
            if (riskResult == null) {
                Button(
                    enabled = !checking && !creating,
                    onClick = { submit(bypassCheck = false) },
                    shapes = ButtonDefaults.shapesFor(36.dp),
                ) {
                    if (checking || creating) {
                        CircularProgressIndicator(modifier = Modifier.size(15.dp), strokeWidth = 2.dp)
                        Spacer(Modifier.width(6.dp))
                    }
                    Text(if (checking) "检测中…" else "生成并复制链接")
                }
            }
        },
    )
}

@Composable
fun PartialQuoteDialog(
    message: Message,
    onAddQuote: (MessageQuote) -> Unit,
    onDismiss: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    var excerpt by remember(message.id) { mutableStateOf(message.content.take(2000)) }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = colors.canvas,
        title = { Text("局部引用回复", fontWeight = FontWeight.SemiBold, color = colors.fg) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    "可删减保留需要追问的局部片段（最多支持同时引用 5 段）",
                    fontSize = 12.sp,
                    color = colors.fgMuted,
                )
                OutlinedTextField(
                    value = excerpt,
                    onValueChange = { if (it.length <= 2000) excerpt = it },
                    minLines = 3,
                    maxLines = 8,
                    modifier = Modifier.fillMaxWidth(),
                )
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("取消") } },
        confirmButton = {
            Button(
                enabled = excerpt.isNotBlank(),
                onClick = {
                    onAddQuote(
                        MessageQuote(
                            messageId = message.id,
                            role = if (message.role == "user") "user" else "assistant",
                            text = excerpt.trim(),
                        )
                    )
                    onDismiss()
                },
                shapes = ButtonDefaults.shapesFor(36.dp),
            ) { Text("+ 添加引用") }
        },
    )
}
