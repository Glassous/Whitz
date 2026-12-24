package com.glassous.whitz.feature.chat

import android.content.Context
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.glassous.whitz.core.model.InteractiveBlock
import com.glassous.whitz.core.model.InteractiveResponse
import com.glassous.whitz.core.model.Message
import com.glassous.whitz.ui.theme.LocalWhitzColors
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.*
import java.text.DecimalFormat
import kotlin.math.abs
import kotlin.math.roundToInt

private val fence = Regex("(?ms)^```whitz-ui[ \\t]*\\r?\\n.*?(?:^```[ \\t]*\\r?$|\\z)")
private val statuses = mapOf(
    "queued" to "已排队", "starting" to "准备执行", "streaming" to "正在处理",
    "completed" to "已完成", "waiting" to "等待答复", "failed" to "执行失败",
    "blocked" to "模型或额度不可用", "cancelled" to "已停止", "sent" to "已提交",
)

@Composable
internal fun InteractiveReply(
    vm: ChatViewModel, cid: String, message: Message, live: Boolean,
    markdown: @Composable (String, Boolean) -> Unit,
) {
    val user by vm.user.collectAsState()
    val account = user?.id ?: return
    val refresh by vm.cardRefresh.collectAsState()
    val scope = rememberCoroutineScope()
    val matches = remember(message.content) { fence.findAll(message.content).toList() }
    val complete = matches.count { it.value.trimEnd().endsWith("```") }
    var cards by remember(message.id) { mutableStateOf<Map<Int, InteractiveResponse>>(emptyMap()) }
    var retry by remember { mutableIntStateOf(0) }
    var busy by remember { mutableStateOf(false) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf("") }
    LaunchedEffect(cid, message.id, complete, refresh, retry, live, busy) {
        if (complete == 0) {
            loading = live
            return@LaunchedEffect
        }
        if (busy) return@LaunchedEffect
        try {
            do {
                cards = vm.loadCards(cid, message.id).associateBy { it.index }
                loading = false
                if (cards.values.none { it.submission?.status in listOf("queued", "starting", "streaming", "waiting") }) break
                delay(4000)
            } while (true)
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            error = "暂时无法刷新交互内容"
        } finally {
            loading = false
        }
    }
    var pos = 0
    matches.forEachIndexed { index, match ->
        if (match.range.first > pos) markdown(message.content.substring(pos, match.range.first), false)
        val item = cards[index]
        if (item == null) {
            Text(if ((index >= complete && live) || loading) "正在准备交互内容…" else "交互内容不可用，请参考文字说明。")
        } else key(item.revision) {
            InteractivePanel(item, "$account:$cid:${message.id}:${item.revision}", busy) { values ->
                if (!busy) {
                    busy = true
                    error = ""
                    scope.launch {
                        try {
                            vm.changeCard(cid, message.id, item, values)
                        } catch (e: CancellationException) {
                            throw e
                        } catch (_: Exception) {
                            error = "操作未确认，请查看最新状态后重试"
                        } finally {
                            busy = false
                        }
                    }
                }
            }
        }
        pos = match.range.last + 1
    }
    if (pos < message.content.length) markdown(message.content.substring(pos), true)
    if (error.isNotEmpty()) TextButton(onClick = { error = ""; retry++ }) { Text("$error · 刷新") }
}

internal fun initialValues(blocks: List<InteractiveBlock>) = buildJsonObject {
    blocks.forEachIndexed { i, b ->
        val name = b.key ?: "#$i"
        when (b.type) {
            "range" -> put(name, b.value)
            "text" -> put(name, b.initial)
            "select", "steps" -> put(name, b.options.first())
            "multi" -> put(name, JsonArray(emptyList()))
            "diff" -> put(name, "after")
            "chart" -> put(name, 0)
        }
    }
}

internal fun InteractiveBlock.visibleIndices(values: JsonObject): List<Int> {
    val chosen = filter?.let { values[it]?.jsonArray }
    return labels.indices.filter { chosen.isNullOrEmpty() || JsonPrimitive(labels[it]) in chosen }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun InteractivePanel(item: InteractiveResponse, draft: String, busy: Boolean, submit: (JsonObject) -> Unit) {
    val colors = LocalWhitzColors.current
    val context = LocalContext.current
    val store = remember(context) { context.getSharedPreferences("whitz_ui_drafts", Context.MODE_PRIVATE) }
    val saved = item.submission
    val enabled = saved == null && !busy
    val blocks = item.card.blocks
    val format = remember { DecimalFormat("#,##0.####") }
    var values by remember(draft, saved?.id) {
        val local = store.getString(draft, null)?.let { raw ->
            runCatching { Json.parseToJsonElement(raw).jsonObject }.getOrNull()
        }
        mutableStateOf(saved?.values ?: local ?: initialValues(blocks))
    }
    LaunchedEffect(saved?.id) {
        if (saved != null) store.edit().remove(draft).apply()
    }
    fun change(name: String, value: JsonElement) {
        if (!enabled) return
        var next = JsonObject(values + (name to value))
        blocks.forEachIndexed { i, block ->
            if (block.filter == name) {
                val visible = block.visibleIndices(next)
                if (next["#$i"]?.jsonPrimitive?.int !in visible) {
                    next = JsonObject(next + ("#$i" to JsonPrimitive(visible.first())))
                }
            }
        }
        values = next
        store.edit().putString(draft, values.toString()).apply()
    }
    Surface(
        modifier = Modifier.fillMaxWidth().padding(vertical = 10.dp),
        shape = RoundedCornerShape(18.dp), color = colors.surface, contentColor = colors.fg,
        border = BorderStroke(1.dp, colors.lineStrong),
    ) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(item.card.title, fontWeight = FontWeight.SemiBold, fontSize = 16.sp)
            blocks.forEachIndexed { i, b ->
                val k = b.key ?: "#$i"
                val value = values[k]
                val factor = b.from?.let { values[it]?.jsonPrimitive?.doubleOrNull } ?: 1.0
                when (b.type) {
                    "range" -> {
                        val n = value!!.jsonPrimitive.int
                        Text("${b.label} · $n")
                        NumberSlider(n, b.min, b.max, enabled) { change(k, JsonPrimitive(it)) }
                    }
                    "metric" -> Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text(b.label, Modifier.weight(1f), color = colors.fgMuted)
                        Text(format.format(b.base + b.rate * factor) + b.unit, fontWeight = FontWeight.Bold)
                    }
                    "text" -> OutlinedTextField(
                        value = value!!.jsonPrimitive.content, label = { Text(b.label) },
                        onValueChange = { if (it.length <= 2000) change(k, JsonPrimitive(it)) },
                        readOnly = !enabled, modifier = Modifier.fillMaxWidth(),
                    )
                    "multi", "select", "steps", "diff" -> {
                        Text(b.label)
                        val multi = b.type == "multi"
                        val picks = if (multi) value!!.jsonArray.toList() else listOfNotNull(value)
                        val opts = if (b.type == "diff") listOf("before", "after") else b.options
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            opts.forEachIndexed { j, opt ->
                                val tag = JsonPrimitive(opt)
                                val selected = tag in picks
                                val label = when (b.type) {
                                    "diff" -> if (j == 0) "原文" else "修改版"
                                    "steps" -> "${j + 1}. $opt"
                                    else -> opt
                                }
                                FilterChip(selected = selected, enabled = enabled,
                                    label = { Text((if (selected) "✓ " else "") + label) },
                                    onClick = {
                                        change(k, if (!multi) tag else JsonArray(if (selected) picks - tag else picks + tag))
                                    })
                            }
                        }
                        val details = if (b.type == "diff") listOf(b.before, b.after) else b.details
                        details.forEachIndexed { j, detail ->
                            if (JsonPrimitive(opts[j]) in picks) Text(detail, color = colors.fgMuted)
                        }
                    }
                    "chart" -> {
                        val index = value!!.jsonPrimitive.int
                        val indices = b.visibleIndices(values)
                        val data = b.values.map { it * factor }
                        Text("${b.label} · ${b.labels[index]}  ${format.format(data[index])}", fontWeight = FontWeight.Medium)
                        val cursor = indices.indexOf(index).coerceAtLeast(0)
                        DataPlot(indices.map { data[it] }, b.style, cursor, enabled) { change(k, JsonPrimitive(indices[it])) }
                        Row(Modifier.fillMaxWidth()) {
                            indices.forEachIndexed { j, original ->
                                Text(if (indices.size <= 5 || j == 0 || j == indices.lastIndex) b.labels[original] else "",
                                    modifier = Modifier.weight(1f), maxLines = 1, fontSize = 12.sp,
                                    textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                                    overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis)
                            }
                        }
                        if (indices.size > 1) NumberSlider(cursor, 0, indices.lastIndex, enabled) {
                            change(k, JsonPrimitive(indices[it]))
                        }
                    }
                }
            }
            HorizontalDivider(color = colors.line)
            FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
                itemVerticalAlignment = Alignment.CenterVertically) {
                Text(if (saved == null) "提交前仅保存在本机" else statuses[saved.status] ?: "已提交",
                    color = colors.fgMuted, fontSize = 12.sp)
                if (saved == null || saved.status == "queued") {
                    Button(enabled = !busy, onClick = { submit(values) }) {
                        Text(if (saved != null) "取消排队" else item.card.action + " →")
                    }
                }
            }
        }
    }
}

@Composable
private fun NumberSlider(value: Int, min: Int, max: Int, enabled: Boolean, change: (Int) -> Unit) {
    key(min, max) {
        val state = rememberSliderState(value.toFloat(), trackRange = min.toFloat()..max.toFloat())
        LaunchedEffect(value) { state.value = value.toFloat() }
        Slider(state, { state.value = it; change(it.roundToInt()) }, enabled = enabled)
    }
}

@Composable
private fun DataPlot(data: List<Double>, style: String, selected: Int, enabled: Boolean, select: (Int) -> Unit) {
    val ink = LocalWhitzColors.current.fg
    val pick by rememberUpdatedState(select)
    Canvas(Modifier.fillMaxWidth().height(126.dp).pointerInput(data.size, enabled) {
        if (enabled) detectTapGestures { pick((it.x * data.size / size.width).toInt().coerceIn(data.indices)) }
    }) {
        val lo = minOf(data.min(), 0.0)
        val hi = maxOf(data.max(), 0.0)
        val step = size.width / data.size
        val pad = 6.dp.toPx()
        fun y(v: Double) = pad + ((hi - v) / (if (hi == lo) 1.0 else hi - lo) * (size.height - pad * 2)).toFloat()
        val zero = y(0.0)
        drawLine(ink.copy(alpha = .2f), Offset(0f, zero), Offset(size.width, zero))
        data.forEachIndexed { j, n ->
            val x = (j + .5f) * step
            val color = if (j == selected) ink else ink.copy(alpha = .48f)
            if (style == "line") {
                if (j > 0) drawLine(ink, Offset(x - step, y(data[j-1])), Offset(x, y(n)), 2.dp.toPx())
                drawCircle(color, (if (j == selected) 5 else 3).dp.toPx(), Offset(x, y(n)))
            } else {
                drawRect(color, Offset(x - step / 3, minOf(y(n), zero)), Size(step * 2 / 3, maxOf(1f, abs(y(n) - zero))))
            }
        }
    }
}
