package com.glassous.whitz.feature.chat

import android.webkit.WebView
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import com.glassous.whitz.ui.theme.ContentCopy
import com.glassous.whitz.ui.theme.History
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.glassous.whitz.core.model.CanvasDocumentItem
import com.glassous.whitz.ui.theme.FloatingBottomSheet
import com.glassous.whitz.ui.theme.LocalWhitzColors
import com.glassous.whitz.ui.theme.WhitzLoadingIndicator
import com.glassous.whitz.ui.theme.rememberFloatingBottomSheetState

@OptIn(ExperimentalMaterial3Api::class, ExperimentalMaterial3ExpressiveApi::class)
@Composable
fun CanvasSheet(
    canvases: List<CanvasDocumentItem>,
    activeCanvas: CanvasDocumentItem?,
    loading: Boolean,
    saving: Boolean,
    error: String?,
    onSelectCanvas: (String) -> Unit,
    onSave: (canvasId: String, title: String, content: String, baseVersion: Int) -> Unit,
    onRevert: (canvasId: String, version: Int) -> Unit,
    onAiRewrite: (canvasId: String, title: String, version: Int, selectedText: String, instruction: String) -> Unit,
    onDismiss: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val clipboard = LocalClipboardManager.current
    val sheetState = rememberFloatingBottomSheetState(skipPartiallyExpanded = true)

    var mode by remember { mutableStateOf("preview") } // "preview" | "edit"
    var showHistory by remember { mutableStateOf(false) }
    var titleDraft by remember { mutableStateOf("") }
    var editorValue by remember { mutableStateOf(TextFieldValue("")) }
    var dirty by remember { mutableStateOf(false) }
    var customInstruction by remember { mutableStateOf("") }
    var copiedNotice by remember { mutableStateOf(false) }

    LaunchedEffect(activeCanvas?.id, activeCanvas?.version, activeCanvas?.content) {
        if (activeCanvas != null) {
            titleDraft = activeCanvas.title
            editorValue = TextFieldValue(activeCanvas.content)
            dirty = false
        }
    }

    val selectedSnippet = remember(editorValue) {
        val sel = editorValue.selection
        if (!sel.collapsed && sel.min >= 0 && sel.max <= editorValue.text.length) {
            editorValue.text.substring(sel.min, sel.max).trim()
        } else {
            ""
        }
    }

    FloatingBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        containerColor = colors.canvas,
        contentColor = colors.fg,
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .height(620.dp)
                .navigationBarsPadding()
                .imePadding()
                .padding(top = handleTopInset, start = 14.dp, end = 14.dp, bottom = 12.dp),
        ) {
            // Header
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = activeCanvas?.title ?: "协同画布",
                        fontSize = 16.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = colors.fg,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    if (activeCanvas != null) {
                        Text(
                            text = "v${activeCanvas.version} · ${activeCanvas.kind}",
                            fontSize = 11.5.sp,
                            color = colors.fgMuted,
                        )
                    }
                }
                if (dirty && activeCanvas != null) {
                    Button(
                        onClick = {
                            onSave(
                                activeCanvas.id,
                                titleDraft.ifBlank { activeCanvas.title },
                                editorValue.text,
                                activeCanvas.version,
                            )
                        },
                        enabled = !saving,
                        shapes = ButtonDefaults.shapesFor(34.dp),
                    ) {
                        Text(if (saving) "保存中…" else "保存", fontSize = 12.sp)
                    }
                    Spacer(Modifier.width(6.dp))
                }
                IconButton(onClick = { showHistory = !showHistory }) {
                    Icon(Icons.Default.History, contentDescription = "版本历史", tint = colors.fgMuted)
                }
                IconButton(
                    onClick = {
                        clipboard.setText(AnnotatedString(editorValue.text))
                        copiedNotice = true
                    },
                ) {
                    Icon(Icons.Default.ContentCopy, contentDescription = "复制", tint = colors.fgMuted)
                }
                IconButton(onClick = onDismiss) {
                    Icon(Icons.Default.Close, contentDescription = "关闭", tint = colors.fgMuted)
                }
            }

            // Canvas switcher + mode chips
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState())
                    .padding(vertical = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                FilterChip(
                    selected = mode == "preview",
                    onClick = { mode = "preview" },
                    label = { Text("预览", fontSize = 12.sp) },
                )
                FilterChip(
                    selected = mode == "edit",
                    onClick = { mode = "edit" },
                    label = { Text("协同编辑", fontSize = 12.sp) },
                )
                if (canvases.size > 1) {
                    canvases.forEach { item ->
                        FilterChip(
                            selected = item.id == activeCanvas?.id,
                            onClick = { onSelectCanvas(item.id) },
                            label = {
                                Text(
                                    item.title.take(12),
                                    fontSize = 12.sp,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            },
                        )
                    }
                }
            }

            if (copiedNotice) {
                Text(
                    text = "已复制画布内容到剪贴板",
                    fontSize = 11.5.sp,
                    color = MaterialTheme.colorScheme.primary,
                    modifier = Modifier.padding(bottom = 4.dp),
                )
            }
            if (!error.isNullOrBlank()) {
                Text(
                    text = error,
                    fontSize = 12.sp,
                    color = colors.danger,
                    modifier = Modifier.padding(bottom = 4.dp),
                )
            }

            // Version history collapsible list
            if (showHistory && activeCanvas != null && activeCanvas.revisions.isNotEmpty()) {
                Surface(
                    shape = RoundedCornerShape(14.dp),
                    color = colors.surface,
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 4.dp),
                ) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(10.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Text("版本历史", fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold, color = colors.fg)
                        activeCanvas.revisions.take(6).forEach { rev ->
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.SpaceBetween,
                            ) {
                                Text(
                                    text = "v${rev.version} · ${if (rev.author == "agent") "AI" else "我"} · ${rev.summary}",
                                    fontSize = 12.sp,
                                    color = colors.fgMuted,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                    modifier = Modifier.weight(1f),
                                )
                                if (rev.version != activeCanvas.version) {
                                    TextButton(onClick = { onRevert(activeCanvas.id, rev.version) }) {
                                        Text("回滚", fontSize = 12.sp)
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // Inline selection AI rewrite bar (when editing and text is selected)
            if (mode == "edit" && selectedSnippet.isNotBlank() && activeCanvas != null) {
                Surface(
                    shape = RoundedCornerShape(14.dp),
                    color = MaterialTheme.colorScheme.primary.copy(alpha = 0.08f),
                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.25f)),
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 4.dp),
                ) {
                    Column(modifier = Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(
                            text = "已选中 ${selectedSnippet.length} 字 · AI 局部改写",
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Medium,
                            color = colors.fg,
                        )
                        Row(
                            modifier = Modifier.horizontalScroll(rememberScrollState()),
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                        ) {
                            listOf(
                                "润色" to "润色这段文字，使其更专业流畅",
                                "精简" to "精简压缩这段内容，保留核心要点",
                                "扩写" to "扩写补充细节与示例",
                                "修复" to "检查并修复这段代码或逻辑中的问题",
                            ).forEach { (label, prompt) ->
                                FilledTonalButton(
                                    onClick = {
                                        onAiRewrite(
                                            activeCanvas.id,
                                            activeCanvas.title,
                                            activeCanvas.version,
                                            selectedSnippet,
                                            prompt,
                                        )
                                    },
                                    shapes = ButtonDefaults.shapesFor(32.dp),
                                ) {
                                    Text(label, fontSize = 12.sp)
                                }
                            }
                        }
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            OutlinedTextField(
                                value = customInstruction,
                                onValueChange = { customInstruction = it },
                                placeholder = { Text("自定义局部改写指令…", fontSize = 12.sp) },
                                singleLine = true,
                                modifier = Modifier.weight(1f),
                            )
                            Button(
                                onClick = {
                                    if (customInstruction.isNotBlank()) {
                                        onAiRewrite(
                                            activeCanvas.id,
                                            activeCanvas.title,
                                            activeCanvas.version,
                                            selectedSnippet,
                                            customInstruction.trim(),
                                        )
                                        customInstruction = ""
                                    }
                                },
                                enabled = customInstruction.isNotBlank(),
                                shapes = ButtonDefaults.shapesFor(36.dp),
                            ) {
                                Text("改写", fontSize = 12.sp)
                            }
                        }
                    }
                }
            }

            HorizontalDivider(color = colors.line, modifier = Modifier.padding(vertical = 4.dp))

            // Main Canvas Body
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .weight(1f),
            ) {
                when {
                    loading -> {
                        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                            WhitzLoadingIndicator()
                        }
                    }
                    activeCanvas == null -> {
                        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                            Text("等待助理生成画布内容…", fontSize = 13.sp, color = colors.fgMuted)
                        }
                    }
                    mode == "edit" -> {
                        Column(modifier = Modifier.fillMaxSize()) {
                            OutlinedTextField(
                                value = titleDraft,
                                onValueChange = {
                                    titleDraft = it
                                    dirty = true
                                },
                                label = { Text("标题", fontSize = 12.sp) },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth(),
                            )
                            Spacer(Modifier.height(8.dp))
                            OutlinedTextField(
                                value = editorValue,
                                onValueChange = {
                                    editorValue = it
                                    dirty = true
                                },
                                textStyle = MaterialTheme.typography.bodySmall.copy(
                                    fontFamily = FontFamily.Monospace,
                                    fontSize = 13.sp,
                                    lineHeight = 19.sp,
                                ),
                                placeholder = { Text("在此编辑内容，长按选中片段即可触发 AI 局部改写…") },
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .weight(1f),
                            )
                        }
                    }
                    activeCanvas.kind == "html" || activeCanvas.kind == "svg" -> {
                        val htmlDoc = remember(editorValue.text, activeCanvas.kind) {
                            if (activeCanvas.kind == "svg") {
                                "<!doctype html><html><body style='margin:0;display:flex;align-items:center;justify-content:center;min-height:100vh;'>${editorValue.text}</body></html>"
                            } else {
                                editorValue.text
                            }
                        }
                        AndroidView(
                            factory = { ctx ->
                                WebView(ctx).apply {
                                    settings.javaScriptEnabled = true
                                    settings.allowFileAccess = false
                                    settings.allowContentAccess = false
                                }
                            },
                            update = { wv ->
                                wv.loadDataWithBaseURL(null, htmlDoc, "text/html", "utf-8", null)
                            },
                            modifier = Modifier
                                .fillMaxSize()
                                .clip(RoundedCornerShape(12.dp)),
                        )
                    }
                    else -> {
                        val previewMd = remember(editorValue.text, activeCanvas.kind, activeCanvas.language) {
                            when (activeCanvas.kind) {
                                "mermaid" -> "```mermaid\n${editorValue.text}\n```"
                                "code", "json", "csv" -> "```${activeCanvas.language.ifBlank { activeCanvas.kind }}\n${editorValue.text}\n```"
                                else -> editorValue.text
                            }
                        }
                        Column(
                            modifier = Modifier
                                .fillMaxSize()
                                .verticalScroll(rememberScrollState())
                                .padding(4.dp),
                        ) {
                            MarkdownText(markdown = previewMd)
                        }
                    }
                }
            }
        }
    }
}
