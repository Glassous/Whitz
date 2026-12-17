package com.glassous.whitz.feature.chat

import androidx.activity.BackEventCompat
import androidx.activity.compose.BackHandler
import androidx.activity.compose.PredictiveBackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.BoundsTransform
import androidx.compose.animation.ExperimentalSharedTransitionApi
import androidx.compose.animation.SharedTransitionLayout
import androidx.compose.animation.SharedTransitionScope
import androidx.compose.animation.SizeTransform
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.content.ReceiveContentListener
import androidx.compose.foundation.content.consume
import androidx.compose.foundation.content.contentReceiver
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.waitForUpOrCancellation
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import com.glassous.whitz.ui.theme.Description
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import com.glassous.whitz.ui.theme.NoteAdd
import androidx.compose.material.icons.filled.Add
import com.glassous.whitz.ui.theme.AttachFile
import com.glassous.whitz.ui.theme.AutoAwesome
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import com.glassous.whitz.ui.theme.CloseFullscreen
import com.glassous.whitz.ui.theme.ContentCopy
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import com.glassous.whitz.ui.theme.FolderOpen
import com.glassous.whitz.ui.theme.Image
import com.glassous.whitz.ui.theme.MyLocation
import com.glassous.whitz.ui.theme.OpenInFull
import com.glassous.whitz.ui.theme.PushPin
import androidx.compose.material.icons.filled.Refresh
import com.glassous.whitz.ui.theme.Schedule
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Share
import com.glassous.whitz.ui.theme.SelectAll
import com.glassous.whitz.ui.theme.Stop
import com.glassous.whitz.ui.theme.UploadFile
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearWavyProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.material3.pulltorefresh.PullToRefreshDefaults
import androidx.compose.material3.pulltorefresh.rememberPullToRefreshState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.TransformOrigin
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.LayoutCoordinates
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.OffsetMapping
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.input.TransformedText
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import coil3.compose.AsyncImage
import com.glassous.whitz.R
import com.glassous.whitz.core.files.INLINE_FILE_TOKEN_REGEX
import com.glassous.whitz.core.files.extractInlineFileIds
import com.glassous.whitz.core.files.isConversationImageFile
import com.glassous.whitz.core.files.serializeFileToken
import com.glassous.whitz.core.model.CitationItem
import com.glassous.whitz.core.model.Conversation
import com.glassous.whitz.core.model.ConversationFile
import com.glassous.whitz.core.model.Message
import com.glassous.whitz.core.model.Project
import com.glassous.whitz.core.model.OneHandedSide
import com.glassous.whitz.core.model.PublicModelItem
import com.glassous.whitz.core.model.SkillItem
import com.glassous.whitz.core.model.UploadTaskStatus
import com.glassous.whitz.core.model.User
import com.glassous.whitz.core.model.displaySideTitle
import com.glassous.whitz.core.model.isScheduledSide
import com.glassous.whitz.core.model.quotaPercentLabel
import com.glassous.whitz.core.model.resolvedAssistantName
import com.glassous.whitz.core.util.DateTimeUtils
import com.glassous.whitz.ui.theme.AppMotion
import com.glassous.whitz.ui.theme.FloatingBottomSheet
import com.glassous.whitz.ui.theme.FloatingSheetSectionPosition
import com.glassous.whitz.ui.theme.GaussianDrawerLayout
import com.glassous.whitz.ui.theme.LocalOneHandedConfig
import com.glassous.whitz.ui.theme.LocalWhitzColors
import com.glassous.whitz.ui.theme.ModelProviderIcon
import com.glassous.whitz.ui.theme.SecondarySharedOrigin
import com.glassous.whitz.ui.theme.SharedCardOriginContainer
import com.glassous.whitz.ui.theme.WhitzBrandMark
import com.glassous.whitz.ui.theme.pressClickable
import com.glassous.whitz.ui.theme.rememberFloatingBottomSheetState
import com.glassous.whitz.ui.theme.rememberGaussianDrawerState
import com.glassous.whitz.ui.theme.WhitzGlassCircleButton
import com.glassous.whitz.ui.theme.WhitzLoadingIndicator
import com.glassous.whitz.ui.theme.WhitzLogoMark
import com.glassous.whitz.ui.theme.WhitzOneHandedActionButton
import com.glassous.whitz.ui.theme.WhitzOneHandedActionDock
import com.glassous.whitz.ui.theme.WhitzProgressiveBlurBottom
import com.glassous.whitz.ui.theme.WhitzProgressiveBlurTop
import com.glassous.whitz.ui.theme.WhitzTextField
import dev.chrisbanes.haze.hazeSource
import dev.chrisbanes.haze.rememberHazeState
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.coroutines.cancellation.CancellationException
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import java.time.ZonedDateTime
import java.util.Calendar
import kotlin.math.roundToInt

private fun currentGreeting(): String {
    val h = Calendar.getInstance().get(Calendar.HOUR_OF_DAY)
    return when {
        h < 5 -> "夜深了"
        h < 12 -> "早上好"
        h < 14 -> "中午好"
        h < 18 -> "下午好"
        else -> "晚上好"
    }
}

internal const val SHARED_KEY_ASSISTANT_AVATAR = "main_assistant_avatar"
internal const val SHARED_KEY_ASSISTANT_NAME = "main_assistant_name"

@OptIn(ExperimentalSharedTransitionApi::class)
internal val MainAssistantBoundsTransform = BoundsTransform { _, _ ->
    tween(durationMillis = 360, easing = FastOutSlowInEasing)
}

private data class MentionQueryMatch(
    val start: Int,
    val end: Int,
    val query: String,
)

private val MENTION_AT_REGEX = Regex("""(?:^|[\s\n])@([^\s@\n]{0,40})$""")

private fun findMentionQueryMatch(value: TextFieldValue): MentionQueryMatch? {
    val cursor = value.selection.start.coerceIn(0, value.text.length)
    val before = value.text.substring(0, cursor)
    val m = MENTION_AT_REGEX.find(before) ?: return null
    val atPos = before.lastIndexOf('@')
    if (atPos < 0) return null
    return MentionQueryMatch(start = atPos, end = cursor, query = m.groupValues[1])
}

private fun insertStringAtSelection(current: TextFieldValue, insert: String): TextFieldValue {
    val start = current.selection.min.coerceIn(0, current.text.length)
    val end = current.selection.max.coerceIn(0, current.text.length)
    val nextText = buildString {
        append(current.text, 0, start)
        append(insert)
        append(current.text, end, current.text.length)
    }
    val nextCursor = start + insert.length
    return TextFieldValue(text = nextText, selection = TextRange(nextCursor))
}

private class FileTokenVisualTransformation(
    private val pillBg: Color,
    private val pillFg: Color,
) : VisualTransformation {
    private data class SpanMap(
        val rStart: Int,
        val rEnd: Int,
        val tStart: Int,
        val tEnd: Int,
    )

    override fun filter(text: AnnotatedString): TransformedText {
        val raw = text.text
        val matches = INLINE_FILE_TOKEN_REGEX.findAll(raw).toList()
        if (matches.isEmpty()) {
            return TransformedText(text, OffsetMapping.Identity)
        }

        val spans = mutableListOf<SpanMap>()
        val annotated = buildAnnotatedString {
            var rCursor = 0
            for (m in matches) {
                val rStart = m.range.first
                val rEnd = m.range.last + 1
                if (rStart > rCursor) {
                    append(raw.substring(rCursor, rStart))
                }
                val tStart = length
                val name = m.groupValues.getOrNull(2)?.trim().orEmpty().ifEmpty { "文件" }
                val label = "「$name」"
                pushStyle(
                    SpanStyle(
                        color = pillFg,
                        background = pillBg,
                        fontWeight = FontWeight.Medium,
                    )
                )
                append(label)
                pop()
                val tEnd = length
                spans += SpanMap(rStart = rStart, rEnd = rEnd, tStart = tStart, tEnd = tEnd)
                rCursor = rEnd
            }
            if (rCursor < raw.length) {
                append(raw.substring(rCursor))
            }
        }

        val transformedLen = annotated.length
        val origLen = raw.length

        val mapping = object : OffsetMapping {
            override fun originalToTransformed(offset: Int): Int {
                var delta = 0
                for (s in spans) {
                    if (offset <= s.rStart) {
                        return (offset + delta).coerceIn(0, transformedLen)
                    }
                    if (offset < s.rEnd) {
                        return s.tEnd.coerceIn(0, transformedLen)
                    }
                    delta += (s.tEnd - s.tStart) - (s.rEnd - s.rStart)
                }
                return (offset + delta).coerceIn(0, transformedLen)
            }

            override fun transformedToOriginal(offset: Int): Int {
                var delta = 0
                for (s in spans) {
                    if (offset <= s.tStart) {
                        return (offset - delta).coerceIn(0, origLen)
                    }
                    if (offset < s.tEnd) {
                        return s.rEnd.coerceIn(0, origLen)
                    }
                    delta += (s.tEnd - s.tStart) - (s.rEnd - s.rStart)
                }
                return (offset - delta).coerceIn(0, origLen)
            }
        }
        return TransformedText(annotated, mapping)
    }
}

@OptIn(
    ExperimentalMaterial3ExpressiveApi::class,
    ExperimentalLayoutApi::class,
    ExperimentalSharedTransitionApi::class,
    ExperimentalFoundationApi::class,
)
@Composable
fun ChatScreen(
    vm: ChatViewModel,
    retainSidebar: Boolean = false,
    onOpenSettings: () -> Unit,
    onOpenSettingsWithOrigin: (SecondarySharedOrigin?) -> Unit = { onOpenSettings() },
    onOpenSettingsRoute: (String) -> Unit = {},
    onOpenLibrary: () -> Unit,
    onOpenLibraryWithOrigin: (SecondarySharedOrigin?) -> Unit = { onOpenLibrary() },
    onOpenSchedules: () -> Unit,
    onOpenSchedulesWithOrigin: (SecondarySharedOrigin?) -> Unit = { onOpenSchedules() },
    onOpenPosts: () -> Unit,
    onOpenPostsWithOrigin: (SecondarySharedOrigin?) -> Unit = { onOpenPosts() },
    onOpenTaskDetails: (Int) -> Unit,
) {
    val ui by vm.ui.collectAsState()
    val postsUi by vm.posts.ui.collectAsState()
    val libraryUi by vm.library.ui.collectAsState()
    val user by vm.user.collectAsState()
    val authReady by vm.authReady.collectAsState()
    val colors = LocalWhitzColors.current
    val oneHanded = LocalOneHandedConfig.current
    val drawerState = rememberGaussianDrawerState(initialOpen = retainSidebar)
    val scope = rememberCoroutineScope()
    val conversationScrollKey = ui.currentConvId ?: "local-new"
    val listState = rememberSaveable(conversationScrollKey, saver = LazyListState.Saver) {
        LazyListState()
    }
    val snackbarHostState = remember { SnackbarHostState() }
    val density = LocalDensity.current
    val focusManager = LocalFocusManager.current
    val clipboard = LocalClipboardManager.current
    val uriHandler = androidx.compose.ui.platform.LocalUriHandler.current
    val appContext = androidx.compose.ui.platform.LocalContext.current
    val inputFocusRequester = remember { FocusRequester() }
    var showAssistantQuickRename by remember { mutableStateOf(false) }
    var assistantQuickNameDraft by remember { mutableStateOf("") }
    var assistantQuickError by remember { mutableStateOf<String?>(null) }
    var pendingAssistantCropUri by remember { mutableStateOf<android.net.Uri?>(null) }
    val assistantQuickAvatarLauncher = rememberLauncherForActivityResult(
        contract = androidx.activity.result.contract.ActivityResultContracts.GetContent(),
    ) { uri ->
        if (uri != null) pendingAssistantCropUri = uri
    }
    val headerHazeState = rememberHazeState()

    var inputValue by remember { mutableStateOf(TextFieldValue("")) }
    var queuedSend by remember { mutableStateOf(false) }
    var isInputFocused by remember { mutableStateOf(false) }
    var composerExpanded by remember { mutableStateOf(false) }
    var plusMenuExpanded by remember { mutableStateOf(false) }
    var showSearch by remember { mutableStateOf(false) }
    var showLibraryPicker by remember { mutableStateOf(false) }
    var showCreateFile by remember { mutableStateOf(false) }
    var fileRenameTarget by remember { mutableStateOf<ConversationFile?>(null) }
    var desktopSidebarCollapsed by rememberSaveable { mutableStateOf(false) }
    var mainPanelOpen by rememberSaveable { mutableStateOf(false) }
    var editingMessage by remember { mutableStateOf<Message?>(null) }
    var savedDraftBeforeEdit by remember { mutableStateOf<String?>(null) }
    var selectingTextMessageId by remember { mutableStateOf<String?>(null) }
    var highlightedMessageId by remember { mutableStateOf<String?>(null) }
    var dislikeReasonMessageId by remember { mutableStateOf<String?>(null) }
    var messageMenuVisible by remember { mutableStateOf(false) }
    var messageMenuTarget by remember { mutableStateOf<MessageMenuTarget?>(null) }

    val cancelEdit = {
        editingMessage = null
        savedDraftBeforeEdit?.let { inputValue = TextFieldValue(it, TextRange(it.length)) }
        savedDraftBeforeEdit = null
    }

    LaunchedEffect(conversationScrollKey) {
        editingMessage = null
        savedDraftBeforeEdit = null
        selectingTextMessageId = null
        dislikeReasonMessageId = null
        messageMenuVisible = false
    }

    LaunchedEffect(ui.isMainChat) {
        if (!ui.isMainChat) mainPanelOpen = false
    }

    val assistantName = user?.resolvedAssistantName() ?: "Whitz"
    val lifecycleOwner = LocalLifecycleOwner.current
    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                vm.recoverIfNeeded()
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    var renameTarget by remember { mutableStateOf<Conversation?>(null) }
    var deleteTarget by remember { mutableStateOf<Conversation?>(null) }
    var projectDialogOpen by remember { mutableStateOf(false) }
    var editingProject by remember { mutableStateOf<Project?>(null) }
    var shareTargetConv by remember { mutableStateOf<Conversation?>(null) }
    var partialQuoteTarget by remember { mutableStateOf<Message?>(null) }
    var moveProjectTargetConv by remember { mutableStateOf<Conversation?>(null) }
    val currentProject = remember(ui.currentProjectId, ui.activeProjectId, ui.projects) {
        val pid = ui.currentProjectId ?: ui.activeProjectId
        if (pid == null) null else ui.projects.firstOrNull { it.id == pid }
    }
    var bottomOverlayHeightPx by remember { mutableIntStateOf(0) }
    var bottomBlurHeightPx by remember { mutableIntStateOf(0) }
    var chatAreaHeightPx by remember { mutableIntStateOf(0) }
    var stageCoords by remember { mutableStateOf<LayoutCoordinates?>(null) }
    var chatAreaCoords by remember { mutableStateOf<LayoutCoordinates?>(null) }
    var composerRowCoords by remember { mutableStateOf<LayoutCoordinates?>(null) }

    val refreshBottomBlurHeight = {
        val chat = chatAreaCoords
        val row = composerRowCoords
        if (chat != null && row != null && chat.isAttached && row.isAttached) {
            val rowRect = chat.localBoundingBoxOf(row, clipBounds = false)
            val rowMidY = (rowRect.top + rowRect.bottom) / 2f
            bottomBlurHeightPx = (chat.size.height - rowMidY).roundToInt().coerceAtLeast(0)
        }
    }
    val dismissPlusMenu = {
        plusMenuExpanded = false
    }

    val filePickerLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenMultipleDocuments()
    ) { uris ->
        if (uris.isNotEmpty()) {
            vm.enqueuePickedUris(uris)
        }
    }

    val receiveContentListener = remember(vm) {
        ReceiveContentListener { transferableContent ->
            val clipData = transferableContent.clipEntry.clipData
            val uris = (0 until clipData.itemCount).mapNotNull { idx ->
                clipData.getItemAt(idx)?.uri
            }
            if (uris.isNotEmpty()) {
                vm.enqueuePickedUris(uris, insertIntoInputOnComplete = true)
                transferableContent.consume { item -> item.uri != null }
            } else {
                transferableContent
            }
        }
    }

    LaunchedEffect(Unit) {
        vm.loadInitialData()
    }

    val imeVisible = WindowInsets.ime.getBottom(density) > 0
    var wasImeVisible by remember { mutableStateOf(false) }
    LaunchedEffect(imeVisible) {
        if (wasImeVisible && !imeVisible && isInputFocused) {
            focusManager.clearFocus()
        }
        wasImeVisible = imeVisible
    }

    LaunchedEffect(ui.hasActiveUploads) {
        if (!ui.hasActiveUploads && queuedSend) {
            queuedSend = false
            val trimmed = inputValue.text.trim()
            if ((trimmed.isNotEmpty() || ui.attachedIds.isNotEmpty()) && !ui.streaming && !ui.sendingMessage) {
                inputValue = TextFieldValue("")
                composerExpanded = false
                dismissPlusMenu()
                vm.sendMessage(trimmed)
            }
        }
    }

    LaunchedEffect(ui.pendingInputInsertion) {
        val pending = ui.pendingInputInsertion ?: return@LaunchedEffect
        val token = serializeFileToken(pending.file.id, pending.file.filename) + " "
        inputValue = insertStringAtSelection(inputValue, token)
        mainPanelOpen = false
        vm.consumePendingInputInsertion()
        runCatching { inputFocusRequester.requestFocus() }
    }

    val visibleMessages = remember(ui.messages) { filterVisibleMessages(ui.messages) }
    val activeAssistantHasContent = remember(visibleMessages, ui.activeAssistantId) {
        val asstId = ui.activeAssistantId
        if (asstId == null) false
        else visibleMessages.lastOrNull { it.id == asstId }?.content?.isNotBlank() == true
    }
    val runningToolName = remember(ui.messages, ui.reasoning, ui.streaming) {
        if (ui.streaming) computeRunningTool(ui.messages, ui.reasoning) else null
    }
    val currentStepInfo = remember(ui.plan, ui.streaming) {
        if (ui.streaming) computeCurrentStep(ui.plan) else null
    }
    val liveStepLabel = remember(
        currentStepInfo,
        runningToolName,
        ui.plan,
        ui.streaming,
        ui.stopping,
        ui.reconnecting,
        ui.waitingFirstByte,
        ui.ragPrefetching,
        ui.pendingControl,
        activeAssistantHasContent,
    ) {
        if (ui.streaming) {
            computeLiveStepLabel(
                currentStep = currentStepInfo,
                runningTool = runningToolName,
                plan = ui.plan,
                stopping = ui.stopping,
                reconnecting = ui.reconnecting,
                waitingFirstByte = ui.waitingFirstByte,
                pendingControlKind = ui.pendingControl?.kind,
                hasContent = activeAssistantHasContent,
                ragPrefetching = ui.ragPrefetching,
            )
        } else null
    }
    val resolvedTurn = remember(
        ui.messages,
        ui.selectedTurnId,
        ui.activeAssistantId,
        ui.streaming,
        ui.plan,
        ui.reasoning,
        ui.citations,
    ) {
        resolveTurnDetails(
            messages = ui.messages,
            selectedTurnId = ui.selectedTurnId,
            activeAssistantId = ui.activeAssistantId,
            streaming = ui.streaming,
            livePlan = ui.plan,
            liveReasoning = ui.reasoning,
            liveCitations = ui.citations,
        )
    }

    val statusTopDp = WindowInsets.statusBars.asPaddingValues().calculateTopPadding()
    val navBottomDp = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
    val composerOverlayDp = with(density) { bottomOverlayHeightPx.toDp() }
    val listTopPadding = statusTopDp + if (ui.isMainChat) 130.dp else 68.dp
    val listBottomPadding = (if (composerOverlayDp > 0.dp) composerOverlayDp else 108.dp + navBottomDp) + 16.dp
    val listTopPaddingPx = with(density) { listTopPadding.roundToPx() }
    val listBottomPaddingPx = with(density) { listBottomPadding.roundToPx() }
    val viewportUsableHeightPx = (chatAreaHeightPx - listTopPaddingPx - listBottomPaddingPx).coerceAtLeast(0)
    val locateBreathingPx = with(density) { 12.dp.roundToPx() }

    val latestUserIndex = remember(visibleMessages) {
        visibleMessages.indexOfLast { it.role == "user" }
    }
    val latestUserKey = remember(visibleMessages, latestUserIndex, ui.stableKeys) {
        visibleMessages.getOrNull(latestUserIndex)?.let { ui.stableKeys[it.id] ?: it.id }
    }

    val scrollController = rememberChatScrollController(
        listState = listState,
        conversationKey = conversationScrollKey,
        streaming = ui.streaming,
        hasMessages = visibleMessages.isNotEmpty(),
        latestUserKey = latestUserKey,
        viewportUsableHeightPx = viewportUsableHeightPx,
        bottomOverlayHeightPx = bottomOverlayHeightPx,
    )

    var revealedConversationKey by rememberSaveable { mutableStateOf<String?>(null) }
    var handledTurnTriggerSeq by rememberSaveable { mutableLongStateOf(ui.latestTurnTriggerSeq) }
    val haptic = LocalHapticFeedback.current

    // Initial jump to bottom when entering a conversation; returning from Settings/TaskDetails
    // preserves the user's exact scroll position.
    LaunchedEffect(conversationScrollKey, visibleMessages.isNotEmpty()) {
        if (visibleMessages.isEmpty()) {
            revealedConversationKey = null
            scrollController.resetForConversation()
            return@LaunchedEffect
        }
        if (revealedConversationKey != conversationScrollKey) {
            revealedConversationKey = conversationScrollKey
            handledTurnTriggerSeq = ui.latestTurnTriggerSeq
            scrollController.resetForConversation()
            scrollController.jumpToBottomImmediate(totalItemsCount = visibleMessages.size + 1)
        }
    }

    // Explicit user turn start (send / regenerate / edit-resend): anchor the new user prompt
    // below the floating header with a monotonic turn-reveal spacer and enable smooth auto-follow.
    LaunchedEffect(ui.latestTurnTriggerSeq) {
        val seq = ui.latestTurnTriggerSeq
        if (seq > 0L && seq != handledTurnTriggerSeq) {
            handledTurnTriggerSeq = seq
            revealedConversationKey = conversationScrollKey
            if (visibleMessages.isNotEmpty()) {
                haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                scrollController.onNewTurnStarted(
                    latestUserIndex = latestUserIndex,
                    latestUserKey = latestUserKey,
                    viewportUsableHeightPx = viewportUsableHeightPx,
                    hasPreviousMessages = latestUserIndex > 0,
                    totalItemsCount = visibleMessages.size + 1,
                )
            }
        }
    }

    val locateMessage: (String) -> Unit = { msgId ->
        val idx = visibleMessages.indexOfFirst { it.id == msgId }
        if (idx >= 0) {
            scope.launch {
                scrollController.locateMessage(idx, locateBreathingPx)
            }
        }
    }

    LaunchedEffect(ui.pendingFocusMessageId, visibleMessages.size, ui.switchingConversation) {
        val targetId = ui.pendingFocusMessageId ?: return@LaunchedEffect
        if (ui.switchingConversation) return@LaunchedEffect
        val idx = visibleMessages.indexOfFirst { it.id == targetId }
        if (idx >= 0) {
            mainPanelOpen = false
            scrollController.locateMessage(idx, locateBreathingPx)
            highlightedMessageId = targetId
            vm.consumePendingFocusMessage()
            delay(2200)
            if (highlightedMessageId == targetId) {
                highlightedMessageId = null
            }
        } else if (visibleMessages.isNotEmpty()) {
            vm.consumePendingFocusMessage()
        }
    }

    // 注册在预览和弹窗之前，让它们优先消费返回事件。
    val taskMotion = rememberTaskPanelMotion(
        open = mainPanelOpen && ui.isMainChat,
        onDismiss = { mainPanelOpen = false },
    )

    // Back key handling: overlays & drawer close before exiting
    BackHandler(enabled = ui.deliverablePreview != null) { vm.closeDeliverable() }
    BackHandler(enabled = ui.imageLightbox != null) { vm.closeImageLightbox() }
    BackHandler(enabled = ui.previewTarget != null) { vm.closeFilePreview() }
    BackHandler(enabled = showCreateFile) { showCreateFile = false }
    BackHandler(enabled = fileRenameTarget != null) { fileRenameTarget = null }
    BackHandler(enabled = messageMenuVisible) { messageMenuVisible = false }
    BackHandler(enabled = selectingTextMessageId != null) { selectingTextMessageId = null }
    BackHandler(enabled = editingMessage != null) { cancelEdit() }
    BackHandler(enabled = showSearch) { showSearch = false }
    BackHandler(enabled = showLibraryPicker) { showLibraryPicker = false }
    BackHandler(enabled = composerExpanded) { composerExpanded = false }

    BoxWithConstraints(modifier = Modifier.fillMaxSize().background(colors.canvas)) {
        val isExpandedScreen = maxWidth >= 840.dp

        val mainStage: @Composable () -> Unit = {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .onGloballyPositioned { coords ->
                        stageCoords = coords
                    },
            ) {
                Row(modifier = Modifier.fillMaxSize()) {
                // Expanded screen: persistent collapsible sidebar
                if (isExpandedScreen) {
                    val railWidth by animateDpAsState(
                        targetValue = if (desktopSidebarCollapsed) 68.dp else 320.dp,
                        animationSpec = MaterialTheme.motionScheme.defaultSpatialSpec(),
                        label = "sidebarWidth",
                    )
                    Surface(
                        color = colors.sidebar,
                        border = BorderStroke(0.5.dp, colors.line),
                        modifier = Modifier
                            .width(railWidth)
                            .fillMaxHeight(),
                    ) {
                        SidebarContent(
                            ui = ui,
                            user = user,
                            authReady = authReady,
                            collapsed = desktopSidebarCollapsed,
                            showCloseButton = false,
                            resolveAssetUrl = { vm.resolveAssetUrl(it) },
                            onCloseDrawer = {},
                            onSelectMain = { vm.openMainConversation() },
                            onCreateSide = { vm.createSideConversation() },
                            onOpenLibrary = {
                                onOpenLibraryWithOrigin(
                                    if (desktopSidebarCollapsed) null else SecondarySharedOrigin.SIDEBAR_LIBRARY
                                )
                            },
                            onOpenSchedules = {
                                onOpenSchedulesWithOrigin(
                                    if (desktopSidebarCollapsed) null else SecondarySharedOrigin.SIDEBAR_SCHEDULES
                                )
                            },
                            onOpenPosts = {
                                vm.posts.markRead()
                                onOpenPostsWithOrigin(
                                    if (desktopSidebarCollapsed) null else SecondarySharedOrigin.SIDEBAR_POSTS
                                )
                            },
                            hasUnreadPosts = postsUi.hasUnread,
                            onOpenSearch = { showSearch = true },
                            onRefreshConversations = { vm.refreshConversations() },
                            onSelectConv = { vm.openConversation(it) },
                            onTogglePin = { id, pin -> vm.togglePin(id, pin) },
                            onRename = { renameTarget = it },
                            onDelete = { deleteTarget = it },
                            onCreateProject = {
                                editingProject = null
                                projectDialogOpen = true
                            },
                            onEditProject = { proj ->
                                editingProject = proj
                                projectDialogOpen = true
                            },
                            onCreateInProject = { pid ->
                                vm.setActiveProject(pid)
                                vm.createSideConversation()
                            },
                            onSelectProject = { pid -> vm.setActiveProject(pid) },
                            onShareConv = { shareTargetConv = it },
                            onMoveToProject = { moveProjectTargetConv = it },
                            onOpenSettings = {
                                onOpenSettingsWithOrigin(
                                    if (desktopSidebarCollapsed) null else SecondarySharedOrigin.SIDEBAR_SETTINGS
                                )
                            },
                            useSharedOrigin = !desktopSidebarCollapsed,
                        )
                    }
                }

                // Center Chat Area (100% edge-to-edge)
                SharedTransitionLayout(
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxHeight(),
                ) {
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .onGloballyPositioned { coords ->
                                chatAreaCoords = coords
                                chatAreaHeightPx = coords.size.height
                                refreshBottomBlurHeight()
                            },
                    ) {
                        val statusTop = statusTopDp
                        val navBottom = navBottomDp

                    // 共享元素在 SharedTransitionLayout 的上层绘制，只对下方聊天内容采样。
                    Box(modifier = Modifier.fillMaxSize().taskPanelBackdrop(taskMotion)) {
                    // 1. Messages or Empty State (also the blur source for the floating header)
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .hazeSource(headerHazeState)
                            .pointerInput(isInputFocused) {
                                if (!isInputFocused) return@pointerInput
                                awaitEachGesture {
                                    awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
                                    val up = waitForUpOrCancellation(pass = PointerEventPass.Initial)
                                    if (up != null) {
                                        focusManager.clearFocus()
                                    }
                                }
                            },
                    ) {
                        if (ui.switchingConversation && visibleMessages.isEmpty()) {
                            Box(modifier = Modifier.fillMaxSize())
                        } else if (visibleMessages.isEmpty()) {
                            Column(
                                modifier = Modifier
                                    .fillMaxSize()
                                    .padding(
                                        start = 24.dp,
                                        end = 24.dp,
                                        top = listTopPadding,
                                        bottom = listBottomPadding,
                                    ),
                                verticalArrangement = Arrangement.Center,
                                horizontalAlignment = Alignment.CenterHorizontally,
                            ) {
                                val greeting = remember { currentGreeting() }
                                val name = user?.displayName?.trim().orEmpty()
                                Text(
                                    text = if (name.isNotEmpty()) "$greeting，$name" else greeting,
                                    fontSize = if (isExpandedScreen) 36.sp else 30.sp,
                                    fontWeight = FontWeight.SemiBold,
                                    letterSpacing = (-0.6).sp,
                                    color = colors.fg,
                                    textAlign = TextAlign.Center,
                                )
                                Spacer(modifier = Modifier.height(10.dp))
                                Text(
                                    text = if (ui.isMainChat) {
                                        "我是你的专属助手 $assistantName，随时关联你的所有旁聊与资料库。今天想做点什么？"
                                    } else {
                                        "新建旁聊专注讨论单个主题；发送的文件会自动沉淀到全局资料库。"
                                    },
                                    fontSize = 14.sp,
                                    lineHeight = 20.sp,
                                    color = colors.fgMuted,
                                    textAlign = TextAlign.Center,
                                    modifier = Modifier.widthIn(max = 460.dp),
                                )
                            }
                        } else {
                            var nowZdt by remember { mutableStateOf(ZonedDateTime.now()) }
                            LaunchedEffect(Unit) {
                                while (true) {
                                    delay(60_000L)
                                    nowZdt = ZonedDateTime.now()
                                }
                            }
                            key(conversationScrollKey) {
                                LazyColumn(
                                    state = listState,
                                    modifier = Modifier
                                        .fillMaxSize()
                                        .nestedScroll(scrollController.nestedScrollConnection)
                                        .then(scrollController.touchObserverModifier),
                                    contentPadding = PaddingValues(
                                        start = if (isExpandedScreen) 32.dp else 16.dp,
                                        end = if (isExpandedScreen) 32.dp else 16.dp,
                                        top = listTopPadding,
                                        bottom = listBottomPadding,
                                    ),
                                    verticalArrangement = Arrangement.spacedBy(16.dp),
                                ) {
                                    itemsIndexed(
                                        items = visibleMessages,
                                        key = { _, msg -> ui.stableKeys[msg.id] ?: msg.id },
                                    ) { index, msg ->
                                        val isActiveStreamingItem = ui.streaming && msg.id == ui.activeAssistantId
                                        val prevMsg = if (index > 0) visibleMessages[index - 1] else null
                                        val dividerLabel = remember(msg.id, msg.createdAt, prevMsg?.createdAt, nowZdt) {
                                            if (DateTimeUtils.shouldShowChatTimeDivider(prevMsg?.createdAt, msg.createdAt)) {
                                                DateTimeUtils.formatChatDivider(msg.createdAt, nowZdt).ifBlank { null }
                                            } else {
                                                null
                                            }
                                        }
                                        Box(
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .then(
                                                    if (isActiveStreamingItem) {
                                                        Modifier
                                                    } else {
                                                        Modifier.animateItem(fadeOutSpec = null)
                                                    },
                                                ),
                                            contentAlignment = Alignment.Center,
                                        ) {
                                            Column(modifier = Modifier.widthIn(max = 780.dp).fillMaxWidth()) {
                                                if (dividerLabel != null) {
                                                    ChatTimeDivider(
                                                        label = dividerLabel,
                                                        modifier = Modifier.padding(top = 4.dp, bottom = 14.dp),
                                                    )
                                                }
                                                val isSelected = msg.id == resolvedTurn.turnId
                                                MessageBubble(
                                                    message = msg,
                                                    streaming = ui.streaming,
                                                    hasActiveUploads = ui.hasActiveUploads,
                                                    reconnecting = ui.reconnecting,
                                                    waitingFirstByte = ui.waitingFirstByte,
                                                    ragPrefetching = ui.ragPrefetching && msg.id == ui.activeAssistantId,
                                                    isActiveTurn = msg.id == ui.activeAssistantId,
                                                    isSelectedTurn = isSelected,
                                                    isHighlighted = msg.id == highlightedMessageId,
                                                    isEditing = msg.id == editingMessage?.id,
                                                    isSelectingText = msg.id == selectingTextMessageId,
                                                    showDislikeReasons = msg.id == dislikeReasonMessageId,
                                                    liveLabel = if (msg.id == ui.activeAssistantId && ui.streaming) liveStepLabel else null,
                                                    pendingControl = if (msg.id == ui.activeAssistantId) ui.pendingControl else null,
                                                    turnPlan = if (isSelected) resolvedTurn.plan else null,
                                                    turnReasoning = if (isSelected) resolvedTurn.reasoning else null,
                                                    turnCitations = if (msg.id == ui.activeAssistantId) ui.citations else null,
                                                    convFiles = ui.files,
                                                    assistantName = user?.resolvedAssistantName() ?: "Whitz",
                                                    downloadingFileId = ui.downloadingFileId,
                                                    onRegenerate = { vm.regenerate(it) },
                                                    onExitTextSelection = {
                                                        if (selectingTextMessageId == msg.id) {
                                                            selectingTextMessageId = null
                                                        }
                                                    },
                                                    onDismissDislikeReasons = {
                                                        if (dislikeReasonMessageId == msg.id) {
                                                            dislikeReasonMessageId = null
                                                        }
                                                    },
                                                    onLongPress = { windowOffset ->
                                                        val stage = stageCoords
                                                        if (stage != null && stage.isAttached) {
                                                            focusManager.clearFocus()
                                                            dismissPlusMenu()
                                                            selectingTextMessageId = null
                                                            messageMenuTarget = MessageMenuTarget(
                                                                message = msg,
                                                                anchorInStage = stage.windowToLocal(windowOffset),
                                                            )
                                                            messageMenuVisible = true
                                                        }
                                                    },
                                                    onOpenTurnDetails = { id ->
                                                        vm.selectTurn(id)
                                                        if (ui.isMainChat) {
                                                            mainPanelOpen = true
                                                        } else {
                                                            onOpenTaskDetails(0)
                                                        }
                                                    },
                                                    onOpenFile = { f -> vm.openFileSmart(f) },
                                                    onDownloadFile = { f ->
                                                        vm.downloadFile(f) { url -> uriHandler.openUri(url) }
                                                    },
                                                    onOpenDeliverable = { t -> vm.openDeliverable(t) },
                                                    onJumpToMessage = { locateMessage(it) },
                                                    onOpenCitation = { cite: CitationItem ->
                                                        val meta = cite.metadata
                                                        val metaConvId = (meta?.get("conversation_id") as? JsonPrimitive)?.contentOrNull
                                                        val metaMsgId = (meta?.get("message_id") as? JsonPrimitive)?.contentOrNull
                                                            ?: (meta?.get("start_msg_id") as? JsonPrimitive)?.contentOrNull
                                                        when (cite.sourceType) {
                                                            "file" -> {
                                                                vm.openFileById(
                                                                    fileId = cite.sourceId,
                                                                    filename = cite.title,
                                                                    conversationId = metaConvId,
                                                                )
                                                            }
                                                            "chat_digest", "chat_turn" -> {
                                                                val targetConv = metaConvId ?: cite.sourceId
                                                                if (targetConv.isNotBlank()) {
                                                                    vm.openConversationAndFocus(targetConv, metaMsgId)
                                                                }
                                                            }
                                                            else -> Unit
                                                        }
                                                    },
                                                    onOpenLightbox = { f, pool -> vm.openImageLightbox(f, pool) },
                                                    onReact = { msgId, reaction, reasonCode ->
                                                        vm.reactToMessage(msgId, reaction, reasonCode)
                                                    },
                                                )
                                            }
                                        }
                                    }

                                    item(key = CHAT_BOTTOM_ANCHOR_KEY) {
                                        val spacerDp = with(density) { scrollController.turnRevealSpacerPx.toDp() }
                                        Spacer(
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .height(spacerDp + 1.dp),
                                        )
                                    }
                                }
                            }
                        }
                    }

                    // 2a. Top gradient scrim
                    if (statusTop > 0.dp || ui.isMainChat) {
                        WhitzProgressiveBlurTop(
                            modifier = Modifier
                                .align(Alignment.TopCenter)
                                .fillMaxWidth()
                                .height(statusTop + if (ui.isMainChat) 122.dp else 12.dp),
                            maxAlpha = 0.85f,
                        )
                    }

                    // 2b. Floating Header:
                    // - Main Chat: left sidebar button + enlarged centered Assistant Avatar & 80%-opaque capsule Nickname (shared element -> task panel), right toggle hidden
                    // - Side Chat: left sidebar button + right task panel toggle (unchanged)
                    // - In One-Handed Mode: corner action buttons move into the thumb-zone vertical dock; Main Chat keeps centered identity header
                    Box(
                        modifier = Modifier
                            .align(Alignment.TopCenter)
                            .fillMaxWidth()
                            .statusBarsPadding()
                            .padding(horizontal = 10.dp, vertical = 10.dp),
                    ) {
                        if (!oneHanded.enabled) {
                            WhitzGlassCircleButton(
                                hazeState = headerHazeState,
                                showBorder = visibleMessages.isNotEmpty(),
                                modifier = Modifier.align(Alignment.TopStart),
                                onClick = {
                                    if (isExpandedScreen) {
                                        desktopSidebarCollapsed = !desktopSidebarCollapsed
                                    } else {
                                        scope.launch { drawerState.open() }
                                    }
                                },
                            ) {
                                Icon(
                                    painter = painterResource(R.drawable.ic_sidebar_toggle),
                                    contentDescription = "切换侧栏",
                                    tint = colors.fgMuted,
                                    modifier = Modifier.size(23.dp),
                                )
                            }
                        }

                        if (ui.isMainChat) {
                            val mainAvatarUrl = vm.resolveAssetUrl(user?.assistantAvatarUrl)
                            taskMotion.transition.AnimatedVisibility(
                                visible = { !it },
                                enter = androidx.compose.animation.EnterTransition.None,
                                exit = androidx.compose.animation.ExitTransition.None,
                                modifier = Modifier.align(Alignment.TopCenter),
                            ) {
                                val avatarSharedModifier = with(this@SharedTransitionLayout) {
                                    Modifier.sharedElement(
                                        sharedContentState = rememberSharedContentState(key = SHARED_KEY_ASSISTANT_AVATAR),
                                        animatedVisibilityScope = this@AnimatedVisibility,
                                        boundsTransform = MainAssistantBoundsTransform,
                                        zIndexInOverlay = 2f,
                                    )
                                }
                                val nameSharedModifier = with(this@SharedTransitionLayout) {
                                    Modifier.sharedBounds(
                                        sharedContentState = rememberSharedContentState(key = SHARED_KEY_ASSISTANT_NAME),
                                        animatedVisibilityScope = this@AnimatedVisibility,
                                        boundsTransform = MainAssistantBoundsTransform,
                                        resizeMode = SharedTransitionScope.ResizeMode.scaleToBounds(),
                                        zIndexInOverlay = 2f,
                                    )
                                }
                                Column(
                                    modifier = Modifier
                                        .clip(RoundedCornerShape(24.dp))
                                        .clickable(
                                            interactionSource = remember { MutableInteractionSource() },
                                            indication = null,
                                        ) {
                                            focusManager.clearFocus()
                                            mainPanelOpen = true
                                        }
                                        .padding(horizontal = 16.dp, vertical = 2.dp),
                                    horizontalAlignment = Alignment.CenterHorizontally,
                                ) {
                                    Box(
                                        modifier = avatarSharedModifier
                                            .size(60.dp)
                                            .clip(CircleShape)
                                            .background(colors.surface)
                                            .border(1.dp, colors.line, CircleShape),
                                        contentAlignment = Alignment.Center,
                                    ) {
                                        if (!mainAvatarUrl.isNullOrBlank()) {
                                            AsyncImage(
                                                model = mainAvatarUrl,
                                                contentDescription = assistantName,
                                                contentScale = ContentScale.Crop,
                                                modifier = Modifier.fillMaxSize(),
                                            )
                                        } else {
                                            WhitzLogoMark(modifier = Modifier.size(30.dp))
                                        }
                                    }
                                    Spacer(modifier = Modifier.height(6.dp))
                                    Surface(
                                        modifier = nameSharedModifier,
                                        shape = CircleShape,
                                        color = colors.surface.copy(alpha = 0.80f),
                                        border = BorderStroke(0.5.dp, colors.line.copy(alpha = 0.65f)),
                                    ) {
                                        Text(
                                            text = assistantName,
                                            fontSize = 15.5.sp,
                                            fontWeight = FontWeight.SemiBold,
                                            color = colors.fg,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis,
                                            modifier = Modifier
                                                .padding(horizontal = 14.dp, vertical = 4.dp)
                                                .widthIn(max = 200.dp),
                                        )
                                    }
                                }
                            }
                        } else if (!oneHanded.enabled) {
                            Row(
                                modifier = Modifier.align(Alignment.TopEnd),
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                currentProject?.let { proj ->
                                    Surface(
                                        shape = RoundedCornerShape(999.dp),
                                        color = colors.surface.copy(alpha = 0.88f),
                                        border = BorderStroke(0.5.dp, colors.line),
                                        modifier = Modifier.clickable {
                                            editingProject = proj
                                            projectDialogOpen = true
                                        },
                                    ) {
                                        Text(
                                            text = "${proj.icon.ifBlank { "📁" }} ${proj.name}",
                                            fontSize = 11.5.sp,
                                            color = colors.fg,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis,
                                            modifier = Modifier
                                                .widthIn(max = 110.dp)
                                                .padding(horizontal = 10.dp, vertical = 5.dp),
                                        )
                                    }
                                }
                                if (ui.forkedFromConversationId != null) {
                                    Surface(
                                        shape = RoundedCornerShape(999.dp),
                                        color = colors.surface.copy(alpha = 0.88f),
                                        border = BorderStroke(0.5.dp, colors.line),
                                        modifier = Modifier.clickable {
                                            vm.openConversation(ui.forkedFromConversationId!!)
                                        },
                                    ) {
                                        Text(
                                            text = "分支自：${ui.forkedFromTitle ?: "原对话"}",
                                            fontSize = 11.sp,
                                            color = colors.fgMuted,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis,
                                            modifier = Modifier
                                                .widthIn(max = 120.dp)
                                                .padding(horizontal = 8.dp, vertical = 5.dp),
                                        )
                                    }
                                }
                                androidx.compose.animation.AnimatedVisibility(
                                    visible = ui.currentConvId != null && ui.canvases.isNotEmpty(),
                                    enter = fadeIn(animationSpec = MaterialTheme.motionScheme.fastEffectsSpec()),
                                    exit = fadeOut(animationSpec = MaterialTheme.motionScheme.fastEffectsSpec()),
                                ) {
                                    Box {
                                        WhitzGlassCircleButton(
                                            hazeState = headerHazeState,
                                            showBorder = true,
                                            onClick = { vm.toggleCanvas() },
                                        ) {
                                            Icon(
                                                imageVector = Icons.Default.Description,
                                                contentDescription = "协同画布",
                                                tint = if (ui.canvasOpen) MaterialTheme.colorScheme.primary else colors.fgMuted,
                                                modifier = Modifier.size(19.dp),
                                            )
                                        }
                                        if (ui.canvases.isNotEmpty()) {
                                            Box(
                                                modifier = Modifier
                                                    .align(Alignment.TopEnd)
                                                    .padding(top = 6.dp, end = 6.dp)
                                                    .size(7.dp)
                                                    .clip(CircleShape)
                                                    .background(MaterialTheme.colorScheme.primary),
                                            )
                                        }
                                    }
                                }
                                androidx.compose.animation.AnimatedVisibility(
                                    visible = ui.currentConvId != null && visibleMessages.isNotEmpty(),
                                    enter = fadeIn(animationSpec = MaterialTheme.motionScheme.fastEffectsSpec()),
                                    exit = fadeOut(animationSpec = MaterialTheme.motionScheme.fastEffectsSpec()),
                                ) {
                                    WhitzGlassCircleButton(
                                        hazeState = headerHazeState,
                                        showBorder = true,
                                        onClick = {
                                            val conv = ui.conversations.firstOrNull { it.id == ui.currentConvId }
                                            if (conv != null) shareTargetConv = conv
                                        },
                                    ) {
                                        Icon(
                                            imageVector = Icons.Default.Share,
                                            contentDescription = "分享对话",
                                            tint = colors.fgMuted,
                                            modifier = Modifier.size(19.dp),
                                        )
                                    }
                                }
                                androidx.compose.animation.AnimatedVisibility(
                                    visible = visibleMessages.isNotEmpty(),
                                    enter = fadeIn(animationSpec = MaterialTheme.motionScheme.fastEffectsSpec()),
                                    exit = fadeOut(animationSpec = MaterialTheme.motionScheme.fastEffectsSpec()),
                                ) {
                                    Box {
                                        WhitzGlassCircleButton(
                                            hazeState = headerHazeState,
                                            showBorder = visibleMessages.isNotEmpty(),
                                            onClick = { onOpenTaskDetails(0) },
                                        ) {
                                            Icon(
                                                painter = painterResource(R.drawable.ic_task_panel),
                                                contentDescription = "步骤与文件",
                                                tint = colors.fgMuted,
                                                modifier = Modifier.size(22.dp),
                                            )
                                        }
                                        if (ui.files.isNotEmpty()) {
                                            Box(
                                                modifier = Modifier
                                                    .align(Alignment.TopEnd)
                                                    .padding(top = 6.dp, end = 6.dp)
                                                    .size(7.dp)
                                                    .clip(CircleShape)
                                                    .background(colors.fg),
                                            )
                                        }
                                    }
                                }
                            }
                        }
                    }

                    // 2b-OH. One-Handed Mode vertical floating dock positioned in thumb arc above composer
                    val oneHandedChatBottom = maxOf(
                        if (composerOverlayDp > 0.dp) composerOverlayDp + 16.dp else navBottom + 124.dp,
                        navBottom + 124.dp,
                    )
                    WhitzOneHandedActionDock(
                        visible = oneHanded.enabled && !mainPanelOpen,
                        bottomOffset = oneHandedChatBottom,
                        applyImePadding = false,
                    ) {
                        if (ui.isMainChat || visibleMessages.isNotEmpty()) {
                            WhitzOneHandedActionButton(
                                hazeState = headerHazeState,
                                showBadge = !ui.isMainChat && ui.files.isNotEmpty(),
                                onClick = {
                                    focusManager.clearFocus()
                                    if (ui.isMainChat) {
                                        mainPanelOpen = true
                                    } else {
                                        onOpenTaskDetails(0)
                                    }
                                },
                            ) {
                                Icon(
                                    painter = painterResource(R.drawable.ic_task_panel),
                                    contentDescription = "步骤与文件",
                                    tint = colors.fgMuted,
                                    modifier = Modifier.size(22.dp),
                                )
                            }
                        }
                        WhitzOneHandedActionButton(
                            hazeState = headerHazeState,
                            onClick = {
                                if (isExpandedScreen) {
                                    desktopSidebarCollapsed = !desktopSidebarCollapsed
                                } else {
                                    scope.launch { drawerState.open() }
                                }
                            },
                        ) {
                            Icon(
                                painter = painterResource(R.drawable.ic_sidebar_toggle),
                                contentDescription = "切换侧栏",
                                tint = colors.fgMuted,
                                modifier = Modifier.size(23.dp),
                            )
                        }
                    }

                    // 2c. Subtle background sync transition pill when showing cached homepage data
                    androidx.compose.animation.AnimatedVisibility(
                        visible = ui.initialRefreshing && ui.isMainChat && !mainPanelOpen,
                        enter = fadeIn(tween(220)) + slideInVertically(tween(260)) { -it / 2 },
                        exit = fadeOut(tween(280)) + slideOutVertically(tween(240)) { -it / 2 },
                        modifier = Modifier
                            .align(Alignment.TopCenter)
                            .padding(top = statusTop + 124.dp),
                    ) {
                        Surface(
                            shape = CircleShape,
                            color = colors.surface.copy(alpha = 0.92f),
                            border = BorderStroke(0.5.dp, colors.line),
                            shadowElevation = 2.dp,
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 5.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(6.dp),
                            ) {
                                WhitzLoadingIndicator(size = 14.dp)
                                Text(
                                    text = if (ui.showingCachedData) "正在同步最新对话…" else "加载中…",
                                    fontSize = 11.5.sp,
                                    color = colors.fgMuted,
                                )
                            }
                        }
                    }

                    // 2d. Conversation switching loading indicator
                    androidx.compose.animation.AnimatedVisibility(
                        visible = ui.switchingConversation && !mainPanelOpen,
                        enter = fadeIn(tween(180)) + scaleIn(
                            initialScale = 0.90f,
                            animationSpec = tween(220, easing = FastOutSlowInEasing),
                        ),
                        exit = fadeOut(tween(160)) + scaleOut(
                            targetScale = 0.94f,
                            animationSpec = tween(160, easing = FastOutSlowInEasing),
                        ),
                        modifier = Modifier.align(Alignment.Center),
                    ) {
                        Surface(
                            shape = RoundedCornerShape(20.dp),
                            color = colors.surface.copy(alpha = 0.95f),
                            border = BorderStroke(0.5.dp, colors.line),
                            shadowElevation = 8.dp,
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 18.dp, vertical = 12.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(10.dp),
                            ) {
                                WhitzLoadingIndicator(size = 20.dp)
                                Text(
                                    text = "正在加载对话…",
                                    fontSize = 13.5.sp,
                                    fontWeight = FontWeight.Medium,
                                    color = colors.fg,
                                )
                            }
                        }
                    }

                    // 3. Bottom Gradient Scrim + Floating Composer & Pending Cards
                    val bottomBlurHeightDp = if (bottomBlurHeightPx > 0) {
                        with(density) { bottomBlurHeightPx.toDp() }
                    } else {
                        56.dp + navBottom
                    }
                    WhitzProgressiveBlurBottom(
                        modifier = Modifier
                            .align(Alignment.BottomCenter)
                            .fillMaxWidth()
                            .height(bottomBlurHeightDp),
                    )

                    val inlineIdsInInput = remember(inputValue.text) { extractInlineFileIds(inputValue.text) }
                    val hasAttachmentsOrSkills = ui.uploads.isNotEmpty() ||
                        ui.attachedIds.isNotEmpty() ||
                        inlineIdsInInput.isNotEmpty() ||
                        ui.selectedSkillNames.isNotEmpty() ||
                        editingMessage != null
                    val isComposerActive = isInputFocused || inputValue.text.isNotEmpty() || hasAttachmentsOrSkills

                    val composerBottomPadding by animateDpAsState(
                        targetValue = if (isComposerActive) 10.dp else 24.dp,
                        animationSpec = MaterialTheme.motionScheme.defaultSpatialSpec(),
                        label = "composerBottomPadding",
                    )
                    val composerHorizontalInset by animateDpAsState(
                        targetValue = if (isComposerActive) 0.dp else if (isExpandedScreen) 64.dp else 18.dp,
                        animationSpec = MaterialTheme.motionScheme.defaultEffectsSpec(),
                        label = "composerHorizontalInset",
                    )
                    val composerCapsuleMinHeight by animateDpAsState(
                        targetValue = if (isComposerActive) 48.dp else if (isExpandedScreen) 104.dp else 62.dp,
                        animationSpec = MaterialTheme.motionScheme.defaultSpatialSpec(),
                        label = "composerCapsuleMinHeight",
                    )
                    val composerCapsuleCorner by animateDpAsState(
                        targetValue = if (isComposerActive) 26.dp else 30.dp,
                        animationSpec = MaterialTheme.motionScheme.defaultSpatialSpec(),
                        label = "composerCapsuleCorner",
                    )
                    val plusButtonSize by animateDpAsState(
                        targetValue = if (isComposerActive) 48.dp else 60.dp,
                        animationSpec = MaterialTheme.motionScheme.defaultSpatialSpec(),
                        label = "plusButtonSize",
                    )

                    Column(
                        modifier = Modifier
                            .align(Alignment.BottomCenter)
                            .fillMaxWidth()
                            .onSizeChanged { bottomOverlayHeightPx = it.height }
                            .navigationBarsPadding()
                            .imePadding()
                            .padding(
                                start = if (isExpandedScreen) 24.dp else 12.dp,
                                end = if (isExpandedScreen) 24.dp else 12.dp,
                                top = 10.dp,
                                bottom = composerBottomPadding.coerceAtLeast(0.dp),
                            ),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        Column(
                            modifier = Modifier.widthIn(max = 780.dp).fillMaxWidth(),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            ui.pendingControl?.let { ctrl ->
                                if (ctrl.kind == "approval") {
                                    ApprovalCard(
                                        control = ctrl,
                                        submittingChoice = ui.approvingChoice,
                                        onApprove = { vm.approveControl(it) },
                                    )
                                } else if (ctrl.kind == "image_confirm") {
                                    ImageConfirmCard(
                                        control = ctrl,
                                        submitting = ui.submittingClarify,
                                        onSubmit = { vm.clarifyControl(it.answer, it.answers) },
                                    )
                                } else {
                                    ClarifyCard(
                                        control = ctrl,
                                        submitting = ui.submittingClarify,
                                        onSubmit = { vm.clarifyControl(it.answer, it.answers) },
                                    )
                                }
                            }

                            ui.proactiveToast?.let { toast ->
                                Surface(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(14.dp))
                                        .clickable {
                                            if (toast.conversationId.isNotBlank()) {
                                                vm.openConversation(toast.conversationId)
                                            }
                                            vm.dismissProactiveToast()
                                        },
                                    shape = RoundedCornerShape(14.dp),
                                    color = MaterialTheme.colorScheme.primary.copy(alpha = 0.12f),
                                ) {
                                    Row(
                                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 9.dp),
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                                    ) {
                                        Text(
                                            text = "助理主动消息：${toast.summary}",
                                            fontSize = 12.5.sp,
                                            color = colors.fg,
                                            maxLines = 2,
                                            overflow = TextOverflow.Ellipsis,
                                            modifier = Modifier.weight(1f),
                                        )
                                        IconButton(
                                            onClick = { vm.dismissProactiveToast() },
                                            modifier = Modifier.size(24.dp),
                                        ) {
                                            Icon(
                                                imageVector = Icons.Default.Close,
                                                contentDescription = "关闭主动提示",
                                                tint = colors.fgMuted,
                                                modifier = Modifier.size(16.dp),
                                            )
                                        }
                                    }
                                }
                            }

                            ui.pendingSkills.forEach { sk ->
                                SkillPendingCard(
                                    item = sk,
                                    busy = sk.id in ui.resolvingSkillIds,
                                    onResolve = { id, act, c -> vm.resolvePendingSkill(id, act, c) },
                                )
                            }

                            ui.pendingSchedules.forEach { sched ->
                                SchedulePendingCard(
                                    item = sched,
                                    busy = sched.id in ui.resolvingScheduleIds,
                                    onResolve = { id, act -> vm.resolvePendingSchedule(id, act) },
                                )
                            }

                            val bannerError = ui.error ?: ui.fileError
                            if (!bannerError.isNullOrBlank()) {
                                Row(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(12.dp))
                                        .background(colors.dangerWeak)
                                        .padding(horizontal = 12.dp, vertical = 8.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Text(bannerError, color = colors.danger, fontSize = 12.5.sp, modifier = Modifier.weight(1f))
                                    IconButton(onClick = { vm.clearError() }, modifier = Modifier.size(24.dp)) {
                                        Icon(Icons.Default.Close, contentDescription = "关闭", tint = colors.danger, modifier = Modifier.size(14.dp))
                                    }
                                }
                            }

                            val mentionMatch = remember(inputValue) { findMentionQueryMatch(inputValue) }
                            val mentionCandidates = remember(mentionMatch, ui.files) {
                                if (mentionMatch == null || ui.files.isEmpty()) {
                                    emptyList()
                                } else {
                                    val q = mentionMatch.query.trim().lowercase()
                                    ui.files.filter { f ->
                                        q.isEmpty() || f.filename.lowercase().contains(q)
                                    }.take(6)
                                }
                            }
                            if (mentionMatch != null && mentionCandidates.isNotEmpty()) {
                                Surface(
                                    shape = RoundedCornerShape(16.dp),
                                    color = colors.surface,
                                    border = BorderStroke(0.8.dp, colors.lineStrong),
                                    shadowElevation = 4.dp,
                                    modifier = Modifier.fillMaxWidth(),
                                ) {
                                    Column(modifier = Modifier.padding(vertical = 6.dp)) {
                                        Text(
                                            text = "@ 引用工作区文件",
                                            fontSize = 11.sp,
                                            fontWeight = FontWeight.SemiBold,
                                            color = colors.fgFaint,
                                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 4.dp),
                                        )
                                        LazyRow(
                                            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 2.dp),
                                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                                        ) {
                                            items(mentionCandidates, key = { it.id }) { cand ->
                                                val isImg = isConversationImageFile(cand)
                                                val thumb = cand.thumbUrl ?: cand.previewUrl
                                                Surface(
                                                    shape = RoundedCornerShape(12.dp),
                                                    color = colors.canvas,
                                                    border = BorderStroke(0.5.dp, colors.line),
                                                    modifier = Modifier.clickable {
                                                        val token = serializeFileToken(cand.id, cand.filename) + " "
                                                        val raw = inputValue.text
                                                        val before = raw.substring(0, mentionMatch.start)
                                                        val after = raw.substring(mentionMatch.end)
                                                        val nextText = before + token + after
                                                        val nextCursor = before.length + token.length
                                                        inputValue = TextFieldValue(
                                                            text = nextText,
                                                            selection = TextRange(nextCursor),
                                                        )
                                                    },
                                                ) {
                                                    if (isImg && !thumb.isNullOrBlank()) {
                                                        AsyncImage(
                                                            model = thumb,
                                                            contentDescription = cand.filename,
                                                            contentScale = ContentScale.Crop,
                                                            modifier = Modifier.size(48.dp),
                                                        )
                                                    } else {
                                                        Row(
                                                            modifier = Modifier
                                                                .widthIn(max = 180.dp)
                                                                .padding(horizontal = 10.dp, vertical = 8.dp),
                                                            verticalAlignment = Alignment.CenterVertically,
                                                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                                                        ) {
                                                            Icon(
                                                                if (isImg) Icons.Default.Image else Icons.Default.AttachFile,
                                                                contentDescription = null,
                                                                tint = colors.fgMuted,
                                                                modifier = Modifier.size(15.dp),
                                                            )
                                                            Column {
                                                                Text(
                                                                    text = cand.filename,
                                                                    fontSize = 12.sp,
                                                                    fontWeight = FontWeight.Medium,
                                                                    color = colors.fg,
                                                                    maxLines = 1,
                                                                    overflow = TextOverflow.Ellipsis,
                                                                )
                                                                cand.qaSnippet?.takeIf { it.isNotBlank() }?.let { sn ->
                                                                    Text(
                                                                        text = sn,
                                                                        fontSize = 10.sp,
                                                                        color = colors.fgFaint,
                                                                        maxLines = 1,
                                                                        overflow = TextOverflow.Ellipsis,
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

                            // Standalone circular '+' button + borderless, shadowless input capsule
                            val plusOnRight = oneHanded.enabled && oneHanded.side == OneHandedSide.RIGHT
                            val plusButtonContent: @Composable () -> Unit = {
                                Box {
                                    Surface(
                                        onClick = {
                                            focusManager.clearFocus()
                                            if (plusMenuExpanded) {
                                                dismissPlusMenu()
                                            } else {
                                                if (ui.availableModels.isEmpty() && !ui.modelsLoading) {
                                                    vm.fetchModels()
                                                }
                                                plusMenuExpanded = true
                                            }
                                        },
                                        shape = CircleShape,
                                        color = if (plusMenuExpanded) colors.hover else colors.surface,
                                        modifier = Modifier.size(plusButtonSize.coerceAtLeast(0.dp)),
                                    ) {
                                        Box(contentAlignment = Alignment.Center) {
                                            Icon(
                                                Icons.Default.Add,
                                                contentDescription = "展开工具",
                                                tint = colors.fg,
                                                modifier = Modifier.size(21.dp),
                                            )
                                        }
                                    }
                                    if (ui.selectedSkillNames.isNotEmpty()) {
                                        Box(
                                            modifier = Modifier
                                                .align(Alignment.TopEnd)
                                                .padding(3.dp)
                                                .size(8.dp)
                                                .clip(CircleShape)
                                                .background(MaterialTheme.colorScheme.primary),
                                        )
                                    }
                                }
                            }
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .onGloballyPositioned { coords ->
                                        composerRowCoords = coords
                                        refreshBottomBlurHeight()
                                    }
                                    .padding(horizontal = composerHorizontalInset.coerceAtLeast(0.dp)),
                                verticalAlignment = Alignment.Bottom,
                            ) {
                                if (!plusOnRight) {
                                    plusButtonContent()
                                    Spacer(modifier = Modifier.width(8.dp))
                                }

                                // Borderless, shadowless input capsule
                                Surface(
                                    modifier = Modifier
                                        .weight(1f)
                                        .heightIn(min = composerCapsuleMinHeight.coerceAtLeast(0.dp)),
                                    shape = RoundedCornerShape(composerCapsuleCorner.coerceAtLeast(0.dp)),
                                    color = colors.surface,
                                ) {
                                        Column(
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .clickable(
                                                    interactionSource = remember { MutableInteractionSource() },
                                                    indication = null,
                                                    onClick = { inputFocusRequester.requestFocus() },
                                                )
                                                .padding(horizontal = 12.dp, vertical = 6.dp),
                                            verticalArrangement = Arrangement.Center,
                                        ) {
                                            editingMessage?.let { editMsg ->
                                                Row(
                                                    modifier = Modifier
                                                        .fillMaxWidth()
                                                        .padding(bottom = 6.dp)
                                                        .clip(RoundedCornerShape(12.dp))
                                                        .background(colors.canvas)
                                                        .border(0.5.dp, colors.line, RoundedCornerShape(12.dp))
                                                        .clickable { locateMessage(editMsg.id) }
                                                        .padding(horizontal = 10.dp, vertical = 6.dp),
                                                    verticalAlignment = Alignment.CenterVertically,
                                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                                ) {
                                                    Icon(
                                                        Icons.Default.Edit,
                                                        contentDescription = null,
                                                        tint = MaterialTheme.colorScheme.primary,
                                                        modifier = Modifier.size(14.dp),
                                                    )
                                                    Column(modifier = Modifier.weight(1f)) {
                                                        Text(
                                                            text = "编辑后发送",
                                                            fontSize = 11.sp,
                                                            fontWeight = FontWeight.SemiBold,
                                                            color = MaterialTheme.colorScheme.primary,
                                                        )
                                                        Text(
                                                            text = editMsg.content.replace('\n', ' '),
                                                            fontSize = 12.sp,
                                                            color = colors.fgMuted,
                                                            maxLines = 1,
                                                            overflow = TextOverflow.Ellipsis,
                                                        )
                                                    }
                                                    Row(
                                                        modifier = Modifier
                                                            .clip(RoundedCornerShape(8.dp))
                                                            .clickable { locateMessage(editMsg.id) }
                                                            .padding(horizontal = 6.dp, vertical = 3.dp),
                                                        verticalAlignment = Alignment.CenterVertically,
                                                        horizontalArrangement = Arrangement.spacedBy(3.dp),
                                                    ) {
                                                        Icon(
                                                            Icons.Default.MyLocation,
                                                            contentDescription = "定位原消息",
                                                            tint = colors.fgMuted,
                                                            modifier = Modifier.size(13.dp),
                                                        )
                                                        Text(
                                                            text = "定位",
                                                            fontSize = 11.sp,
                                                            color = colors.fgMuted,
                                                        )
                                                    }
                                                    IconButton(
                                                        onClick = cancelEdit,
                                                        modifier = Modifier.size(24.dp),
                                                    ) {
                                                        Icon(
                                                            Icons.Default.Close,
                                                            contentDescription = "取消编辑",
                                                            tint = colors.fgFaint,
                                                            modifier = Modifier.size(14.dp),
                                                        )
                                                    }
                                                }
                                            }

                                            val attachedFiles = remember(ui.files, ui.attachedIds, inlineIdsInInput) {
                                                val inlineSet = inlineIdsInInput.toSet()
                                                ui.files.filter { it.id in ui.attachedIds && it.id !in inlineSet }
                                            }
                                            val inlineReferencedFiles = remember(ui.files, inlineIdsInInput) {
                                                inlineIdsInInput.mapNotNull { id -> ui.files.firstOrNull { it.id == id } }
                                            }
                                            val removeInlineTokenById: (String) -> Unit = { targetId ->
                                                val updated = INLINE_FILE_TOKEN_REGEX.replace(inputValue.text) { m ->
                                                    if (m.groupValues[1] == targetId) "" else m.value
                                                }
                                                inputValue = TextFieldValue(
                                                    text = updated,
                                                    selection = TextRange(updated.length),
                                                )
                                            }
                                            if (ui.pendingQuotes.isNotEmpty()) {
                                                Column(
                                                    modifier = Modifier
                                                        .fillMaxWidth()
                                                        .padding(bottom = 8.dp, start = 4.dp, end = 4.dp),
                                                    verticalArrangement = Arrangement.spacedBy(4.dp),
                                                ) {
                                                    Row(
                                                        modifier = Modifier.fillMaxWidth(),
                                                        horizontalArrangement = Arrangement.SpaceBetween,
                                                        verticalAlignment = Alignment.CenterVertically,
                                                    ) {
                                                        Text(
                                                            "已引用 ${ui.pendingQuotes.size} 段内容（最多 5 段）",
                                                            fontSize = 11.sp,
                                                            color = colors.fgFaint,
                                                        )
                                                        Text(
                                                            "全部清除",
                                                            fontSize = 11.sp,
                                                            color = colors.fgMuted,
                                                            modifier = Modifier.clickable { vm.clearQuotes() },
                                                        )
                                                    }
                                                    ui.pendingQuotes.forEachIndexed { qi, q ->
                                                        Row(
                                                            modifier = Modifier
                                                                .fillMaxWidth()
                                                                .clip(RoundedCornerShape(10.dp))
                                                                .background(colors.canvas)
                                                                .padding(horizontal = 10.dp, vertical = 6.dp),
                                                            verticalAlignment = Alignment.CenterVertically,
                                                        ) {
                                                            Text(
                                                                text = "${if (q.role == "user") "用户" else "助手"}：${q.text}",
                                                                fontSize = 11.5.sp,
                                                                color = colors.fgMuted,
                                                                maxLines = 2,
                                                                overflow = TextOverflow.Ellipsis,
                                                                modifier = Modifier.weight(1f),
                                                            )
                                                            Icon(
                                                                imageVector = Icons.Default.Close,
                                                                contentDescription = "移除引用",
                                                                tint = colors.fgFaint,
                                                                modifier = Modifier
                                                                    .padding(start = 6.dp)
                                                                    .size(15.dp)
                                                                    .clickable { vm.removeQuote(qi) },
                                                            )
                                                        }
                                                    }
                                                }
                                            }
                                            if (ui.uploads.isNotEmpty() || attachedFiles.isNotEmpty() || inlineReferencedFiles.isNotEmpty() || ui.selectedSkillNames.isNotEmpty()) {
                                                FlowRow(
                                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                                    verticalArrangement = Arrangement.spacedBy(6.dp),
                                                    modifier = Modifier.padding(bottom = 8.dp, start = 4.dp, end = 4.dp),
                                                ) {
                                                    ui.uploads.forEach { task ->
                                                        Row(
                                                            modifier = Modifier
                                                                .clip(RoundedCornerShape(10.dp))
                                                                .background(colors.canvas)
                                                                .padding(horizontal = 8.dp, vertical = 5.dp),
                                                            verticalAlignment = Alignment.CenterVertically,
                                                        ) {
                                                            Column(modifier = Modifier.width(120.dp)) {
                                                                Text(task.filename, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, color = colors.fg)
                                                                when (task.status) {
                                                                    UploadTaskStatus.ERROR -> {
                                                                        Row(
                                                                            verticalAlignment = Alignment.CenterVertically,
                                                                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                                                                        ) {
                                                                            Text(task.error ?: "失败", fontSize = 10.sp, color = colors.danger, maxLines = 1, modifier = Modifier.weight(1f, fill = false))
                                                                            if (task.localFile != null) {
                                                                                Text(
                                                                                    text = "重试",
                                                                                    fontSize = 10.5.sp,
                                                                                    fontWeight = FontWeight.Medium,
                                                                                    color = MaterialTheme.colorScheme.primary,
                                                                                    modifier = Modifier.clickable { vm.retryUpload(task.localId) },
                                                                                )
                                                                            }
                                                                        }
                                                                    }
                                                                    UploadTaskStatus.SIGNING, UploadTaskStatus.COMPLETING -> {
                                                                        Text(
                                                                            text = if (task.status == UploadTaskStatus.SIGNING) "签名中…" else "校验中…",
                                                                            fontSize = 10.sp,
                                                                            color = colors.fgFaint,
                                                                        )
                                                                    }
                                                                    UploadTaskStatus.UPLOADING -> {
                                                                        Spacer(modifier = Modifier.height(2.dp))
                                                                        LinearWavyProgressIndicator(
                                                                            progress = { task.progress / 100f },
                                                                            modifier = Modifier.fillMaxWidth().height(4.dp),
                                                                        )
                                                                    }
                                                                }
                                                            }
                                                            Spacer(modifier = Modifier.width(4.dp))
                                                            Icon(
                                                                Icons.Default.Close,
                                                                contentDescription = "取消",
                                                                tint = colors.fgFaint,
                                                                modifier = Modifier.size(14.dp).clickable { vm.cancelOrDismissUpload(task.localId) },
                                                            )
                                                        }
                                                    }

                                                    attachedFiles.forEach { f ->
                                                        if (isConversationImageFile(f)) {
                                                            ComposerPureImageChip(
                                                                file = f,
                                                                onOpen = { vm.openImageLightbox(f) },
                                                                onRemove = { vm.detachFile(f.id) },
                                                            )
                                                        } else {
                                                            Row(
                                                                modifier = Modifier
                                                                    .clip(RoundedCornerShape(10.dp))
                                                                    .background(colors.canvas)
                                                                    .clickable { vm.openFileSmart(f) }
                                                                    .padding(horizontal = 8.dp, vertical = 4.dp),
                                                                verticalAlignment = Alignment.CenterVertically,
                                                            ) {
                                                                Icon(Icons.Default.AttachFile, contentDescription = null, tint = colors.fgMuted, modifier = Modifier.size(13.dp))
                                                                Spacer(modifier = Modifier.width(4.dp))
                                                                Text(f.filename, fontSize = 12.sp, color = colors.fg, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                                                Spacer(modifier = Modifier.width(4.dp))
                                                                Icon(
                                                                    Icons.Default.Close,
                                                                    contentDescription = "移除",
                                                                    tint = colors.fgFaint,
                                                                    modifier = Modifier.size(14.dp).clickable { vm.detachFile(f.id) },
                                                                )
                                                            }
                                                        }
                                                    }

                                                    inlineReferencedFiles.forEach { f ->
                                                        if (isConversationImageFile(f)) {
                                                            ComposerPureImageChip(
                                                                file = f,
                                                                onOpen = { vm.openImageLightbox(f) },
                                                                onRemove = { removeInlineTokenById(f.id) },
                                                            )
                                                        } else {
                                                            Row(
                                                                modifier = Modifier
                                                                    .clip(RoundedCornerShape(10.dp))
                                                                    .background(MaterialTheme.colorScheme.primary.copy(alpha = 0.1f))
                                                                    .border(0.5.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.35f), RoundedCornerShape(10.dp))
                                                                    .clickable { vm.openFileSmart(f) }
                                                                    .padding(horizontal = 8.dp, vertical = 4.dp),
                                                                verticalAlignment = Alignment.CenterVertically,
                                                            ) {
                                                                Icon(Icons.Default.AttachFile, contentDescription = null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(13.dp))
                                                                Spacer(modifier = Modifier.width(4.dp))
                                                                Text(f.filename, fontSize = 12.sp, color = colors.fg, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                                                Spacer(modifier = Modifier.width(4.dp))
                                                                Icon(
                                                                    Icons.Default.Close,
                                                                    contentDescription = "移除行内引用",
                                                                    tint = colors.fgFaint,
                                                                    modifier = Modifier.size(14.dp).clickable { removeInlineTokenById(f.id) },
                                                                )
                                                            }
                                                        }
                                                    }

                                                    ui.selectedSkillNames.forEach { sk ->
                                                        Row(
                                                            modifier = Modifier
                                                                .clip(RoundedCornerShape(10.dp))
                                                                .background(colors.canvas)
                                                                .padding(horizontal = 8.dp, vertical = 4.dp),
                                                            verticalAlignment = Alignment.CenterVertically,
                                                        ) {
                                                            Icon(Icons.Default.AutoAwesome, contentDescription = null, tint = colors.fg, modifier = Modifier.size(13.dp))
                                                            Spacer(modifier = Modifier.width(4.dp))
                                                            Text(sk, fontSize = 12.sp, color = colors.fg)
                                                            Spacer(modifier = Modifier.width(4.dp))
                                                            Icon(
                                                                Icons.Default.Close,
                                                                contentDescription = "移除技能",
                                                                tint = colors.fgFaint,
                                                                modifier = Modifier.size(14.dp).clickable { vm.toggleSkillSelection(sk) },
                                                            )
                                                        }
                                                    }
                                                }
                                            }

                                            val canExpandInput = inputValue.text.length > 60 || inputValue.text.contains('\n') || composerExpanded
                                            val hasActiveUploads = ui.hasActiveUploads
                                            val canSend = (inputValue.text.isNotBlank() || ui.attachedIds.isNotEmpty() || hasActiveUploads) && !ui.streaming && !ui.sendingMessage && ui.agentStatus?.ready != false

                                            if (queuedSend && hasActiveUploads) {
                                                Row(
                                                    modifier = Modifier
                                                        .fillMaxWidth()
                                                        .padding(horizontal = 4.dp, vertical = 2.dp),
                                                    verticalAlignment = Alignment.CenterVertically,
                                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                                ) {
                                                    WhitzLoadingIndicator(size = 12.dp)
                                                    Text(
                                                        text = "等待上传完成自动发送…",
                                                        fontSize = 11.5.sp,
                                                        color = MaterialTheme.colorScheme.primary,
                                                        modifier = Modifier.weight(1f),
                                                    )
                                                    Text(
                                                        text = "取消",
                                                        fontSize = 11.5.sp,
                                                        fontWeight = FontWeight.Medium,
                                                        color = colors.fgMuted,
                                                        modifier = Modifier.clickable { queuedSend = false },
                                                    )
                                                }
                                            }

                                            val inputMinHeight by animateDpAsState(
                                                targetValue = if (composerExpanded) 200.dp else 24.dp,
                                                animationSpec = MaterialTheme.motionScheme.defaultSpatialSpec(),
                                                label = "inputMinHeight",
                                            )
                                            val inputMaxHeight by animateDpAsState(
                                                targetValue = if (composerExpanded) 240.dp else 110.dp,
                                                animationSpec = MaterialTheme.motionScheme.defaultSpatialSpec(),
                                                label = "inputMaxHeight",
                                            )
                                            val safeInputMinHeight = inputMinHeight.coerceAtLeast(24.dp)
                                            val safeInputMaxHeight = inputMaxHeight.coerceAtLeast(safeInputMinHeight)

                                            val tokenPillBg = MaterialTheme.colorScheme.primary.copy(alpha = 0.14f)
                                            val tokenPillFg = MaterialTheme.colorScheme.primary
                                            val fileTokenVisual = remember(tokenPillBg, tokenPillFg) {
                                                FileTokenVisualTransformation(tokenPillBg, tokenPillFg)
                                            }
                                            val inputFieldContent: @Composable (Modifier) -> Unit = { fieldMod ->
                                                Box(
                                                    modifier = fieldMod.padding(horizontal = 4.dp, vertical = 6.dp),
                                                ) {
                                                    if (inputValue.text.isEmpty()) {
                                                        val placeholderText = when {
                                                            ui.agentStatus?.ready == false -> "助理正在初始化，请稍候…"
                                                            hasActiveUploads -> "文件上传中，可点发送排队…"
                                                            else -> "向 $assistantName 发送消息"
                                                        }
                                                        Text(
                                                            text = placeholderText,
                                                            color = colors.fgFaint,
                                                            fontSize = 15.sp,
                                                            maxLines = 1,
                                                            overflow = TextOverflow.Ellipsis,
                                                        )
                                                    }
                                                    BasicTextField(
                                                        value = inputValue,
                                                        onValueChange = {
                                                            inputValue = it
                                                            if (plusMenuExpanded) dismissPlusMenu()
                                                        },
                                                        textStyle = TextStyle(
                                                            color = colors.fg,
                                                            fontSize = 15.sp,
                                                            lineHeight = 22.sp,
                                                        ),
                                                        cursorBrush = SolidColor(colors.fg),
                                                        visualTransformation = fileTokenVisual,
                                                        maxLines = Int.MAX_VALUE,
                                                        modifier = Modifier
                                                            .fillMaxWidth()
                                                            .heightIn(min = safeInputMinHeight, max = safeInputMaxHeight)
                                                            .contentReceiver(receiveContentListener)
                                                            .focusRequester(inputFocusRequester)
                                                            .onFocusChanged { isInputFocused = it.isFocused },
                                                    )
                                                }
                                            }

                                            val sendOrStopContent: @Composable () -> Unit = {
                                                ComposerSendOrStopButton(
                                                    streaming = ui.streaming,
                                                    stopping = ui.stopping,
                                                    sending = ui.sendingMessage || ui.waitingFirstByte,
                                                    queued = queuedSend && hasActiveUploads,
                                                    uploading = hasActiveUploads,
                                                    canSend = canSend,
                                                    onStop = { vm.stopRun() },
                                                    onSend = {
                                                        val editTarget = editingMessage
                                                        if (editTarget != null) {
                                                            val text = inputValue.text
                                                            editingMessage = null
                                                            savedDraftBeforeEdit = null
                                                            inputValue = TextFieldValue("")
                                                            composerExpanded = false
                                                            dismissPlusMenu()
                                                            vm.editAndResend(editTarget.id, text)
                                                        } else if (hasActiveUploads) {
                                                            queuedSend = true
                                                        } else {
                                                            val text = inputValue.text
                                                            inputValue = TextFieldValue("")
                                                            composerExpanded = false
                                                            dismissPlusMenu()
                                                            vm.sendMessage(text)
                                                        }
                                                    },
                                                )
                                            }

                                            val expandToggleButton: @Composable () -> Unit = {
                                                IconButton(
                                                    onClick = { composerExpanded = !composerExpanded },
                                                    modifier = Modifier.size(36.dp),
                                                ) {
                                                    Icon(
                                                        imageVector = if (composerExpanded) Icons.Default.CloseFullscreen else Icons.Default.OpenInFull,
                                                        contentDescription = if (composerExpanded) "收起输入框" else "展开输入框",
                                                        tint = colors.fgMuted,
                                                        modifier = Modifier.size(16.dp),
                                                    )
                                                }
                                            }

                                            if (isExpandedScreen) {
                                                val expandedReservedEnd by animateDpAsState(
                                                    targetValue = if (canExpandInput) 40.dp else 0.dp,
                                                    animationSpec = MaterialTheme.motionScheme.defaultEffectsSpec(),
                                                    label = "expandedReservedEnd",
                                                )
                                                Box(modifier = Modifier.fillMaxWidth()) {
                                                    inputFieldContent(
                                                        Modifier
                                                            .fillMaxWidth()
                                                            .padding(end = expandedReservedEnd.coerceAtLeast(0.dp)),
                                                    )
                                                    androidx.compose.animation.AnimatedVisibility(
                                                        visible = canExpandInput,
                                                        enter = fadeIn(animationSpec = MaterialTheme.motionScheme.fastEffectsSpec()) +
                                                            scaleIn(initialScale = 0.8f, animationSpec = MaterialTheme.motionScheme.fastSpatialSpec()),
                                                        exit = fadeOut(animationSpec = MaterialTheme.motionScheme.fastEffectsSpec()) +
                                                            scaleOut(targetScale = 0.8f, animationSpec = MaterialTheme.motionScheme.fastSpatialSpec()),
                                                        modifier = Modifier.align(Alignment.TopEnd),
                                                    ) {
                                                        expandToggleButton()
                                                    }
                                                }
                                                Spacer(modifier = Modifier.height(4.dp))
                                                Row(
                                                    modifier = Modifier.fillMaxWidth(),
                                                    verticalAlignment = Alignment.CenterVertically,
                                                    horizontalArrangement = Arrangement.End,
                                                ) {
                                                    sendOrStopContent()
                                                }
                                            } else {
                                                val mobileComposerMinHeight by animateDpAsState(
                                                    targetValue = if (canExpandInput) 88.dp else 0.dp,
                                                    animationSpec = MaterialTheme.motionScheme.defaultEffectsSpec(),
                                                    label = "mobileComposerMinHeight",
                                                )
                                                Box(
                                                    modifier = Modifier
                                                        .fillMaxWidth()
                                                        .heightIn(min = mobileComposerMinHeight.coerceAtLeast(0.dp)),
                                                ) {
                                                    inputFieldContent(
                                                        Modifier
                                                            .fillMaxWidth()
                                                            .align(if (canExpandInput || composerExpanded) Alignment.TopStart else Alignment.CenterStart)
                                                            .padding(end = 44.dp),
                                                    )
                                                    androidx.compose.animation.AnimatedVisibility(
                                                        visible = canExpandInput,
                                                        enter = fadeIn(animationSpec = MaterialTheme.motionScheme.fastEffectsSpec()) +
                                                            scaleIn(initialScale = 0.8f, animationSpec = MaterialTheme.motionScheme.fastSpatialSpec()),
                                                        exit = fadeOut(animationSpec = MaterialTheme.motionScheme.fastEffectsSpec()) +
                                                            scaleOut(targetScale = 0.8f, animationSpec = MaterialTheme.motionScheme.fastSpatialSpec()),
                                                        modifier = Modifier.align(Alignment.TopEnd),
                                                    ) {
                                                        expandToggleButton()
                                                    }
                                                    Box(modifier = Modifier.align(Alignment.BottomEnd)) {
                                                        sendOrStopContent()
                                                    }
                                                }
                                            }
                                        }
                                    }

                                if (plusOnRight) {
                                    Spacer(modifier = Modifier.width(8.dp))
                                    plusButtonContent()
                                }
                                }
                            }
                        }

                    ScrollToBottomButton(
                        visible = visibleMessages.isNotEmpty() &&
                            scrollController.showJumpToBottom &&
                            !mainPanelOpen &&
                            !plusMenuExpanded,
                        streaming = ui.streaming,
                        hazeState = headerHazeState,
                        onClick = { scrollController.jumpToBottomAnimated() },
                        modifier = Modifier
                            .align(Alignment.BottomCenter)
                            .padding(
                                bottom = (if (composerOverlayDp > 0.dp) composerOverlayDp else 108.dp + navBottom) + 10.dp,
                            ),
                    )

                    SnackbarHost(
                        hostState = snackbarHostState,
                        modifier = Modifier
                            .align(Alignment.BottomCenter)
                            .navigationBarsPadding()
                            .padding(bottom = 90.dp),
                    )

                    } // Chat backdrop

                    taskMotion.transition.AnimatedVisibility(
                        visible = { it },
                        enter = androidx.compose.animation.EnterTransition.None,
                        exit = androidx.compose.animation.ExitTransition.None,
                        modifier = Modifier.fillMaxSize(),
                    ) {
                        MainChatTaskPanelOverlay(
                            motion = taskMotion,
                            sharedTransitionScope = this@SharedTransitionLayout,
                            animatedVisibilityScope = this@AnimatedVisibility,
                            assistantName = assistantName,
                            avatarUrl = vm.resolveAssetUrl(user?.assistantAvatarUrl),
                            resolvedTurn = resolvedTurn,
                            files = ui.files,
                            deletingFileId = ui.deletingFileId,
                            downloadingFileId = ui.downloadingFileId,
                            uploads = ui.uploads,
                            onCancelUpload = { vm.cancelOrDismissUpload(it) },
                            onRetryUpload = { vm.retryUpload(it) },
                            onDismissUpload = { vm.cancelOrDismissUpload(it) },
                            mainFileScope = ui.mainFileScope,
                            onMainFileScopeChange = { vm.setMainFileScope(it) },
                            onOpenFile = { vm.openFileSmart(it) },
                            onDownloadFile = { f -> vm.downloadFile(f) { url -> uriHandler.openUri(url) } },
                            onOpenCitation = { cite ->
                                mainPanelOpen = false
                                vm.openCitation(cite)
                            },
                            onOpenLightbox = { img, pool -> vm.openImageLightbox(img, pool) },
                            onInsertFile = { vm.requestInsertFileToInput(it) },
                            onLocateMessage = { vm.locateFileMessage(it) },
                            onRenameFile = { fileRenameTarget = it },
                            onCreateFile = { showCreateFile = true },
                            onOpenLibraryPicker = { showLibraryPicker = true },
                            onUploadFiles = { filePickerLauncher.launch(arrayOf("*/*")) },
                            onDeleteFile = { vm.deleteFile(it) },
                            onEditAssistantAvatar = { assistantQuickAvatarLauncher.launch("image/*") },
                            onEditAssistantName = {
                                assistantQuickNameDraft = assistantName
                                assistantQuickError = null
                                showAssistantQuickRename = true
                            },
                            fileError = ui.fileError,
                            navBottom = navBottom,
                            onDismiss = { mainPanelOpen = false },
                        )
                    }
                    }
                }
            }

                val selectedModel = remember(ui.availableModels, ui.selectedModelId) {
                    ui.availableModels.firstOrNull { it.id == ui.selectedModelId }
                }
                if (plusMenuExpanded) {
                    ComposerPlusBottomSheet(
                        selectedSkillCount = ui.selectedSkillNames.size,
                        selectedModel = selectedModel,
                        skills = ui.enabledSkills,
                        selectedSkillNames = ui.selectedSkillNames,
                        models = ui.availableModels,
                        selectedModelId = ui.selectedModelId,
                        currentTier = ui.modelsTier,
                        modelsLoading = ui.modelsLoading,
                        onDismiss = dismissPlusMenu,
                        onUploadLocalFile = {
                            filePickerLauncher.launch(arrayOf("*/*"))
                        },
                        onCreateWorkspaceFile = {
                            showCreateFile = true
                        },
                        onPickFromLibrary = {
                            showLibraryPicker = true
                        },
                        onToggleSkill = { vm.toggleSkillSelection(it) },
                        onClearSkills = { vm.clearSelectedSkills() },
                        onOpenSkillManage = { onOpenSettingsRoute("settings/skills") },
                        onRequestModels = { vm.fetchModels() },
                        onSelectModel = { vm.selectModel(it) },
                        onOpenMembership = { onOpenSettingsRoute("settings/membership") },
                    )
                }

                val latestMenuMessage = messageMenuTarget?.let { target ->
                    ui.messages.firstOrNull { it.id == target.message.id } ?: target.message
                }
                MessageActionMenuOverlay(
                    visible = messageMenuVisible,
                    message = latestMenuMessage,
                    anchorInStage = messageMenuTarget?.anchorInStage,
                    streaming = ui.streaming,
                    hasActiveUploads = ui.hasActiveUploads,
                    isMainChat = ui.isMainChat,
                    onDismiss = { messageMenuVisible = false },
                    onCopy = { content ->
                        messageMenuVisible = false
                        clipboard.setText(AnnotatedString(content))
                        scope.launch { snackbarHostState.showSnackbar("已复制到剪贴板") }
                    },
                    onQuote = { msg ->
                        messageMenuVisible = false
                        partialQuoteTarget = msg
                    },
                    onFork = { msgId ->
                        messageMenuVisible = false
                        vm.forkConversation(msgId)
                    },
                    onEdit = { msg ->
                        messageMenuVisible = false
                        if (editingMessage == null) {
                            savedDraftBeforeEdit = inputValue.text
                        }
                        editingMessage = msg
                        inputValue = TextFieldValue(msg.content, TextRange(msg.content.length))
                        selectingTextMessageId = null
                        locateMessage(msg.id)
                        inputFocusRequester.requestFocus()
                    },
                    onSelectText = { msgId ->
                        messageMenuVisible = false
                        selectingTextMessageId = msgId
                        locateMessage(msgId)
                    },
                    onRegenerate = { msgId ->
                        messageMenuVisible = false
                        vm.regenerate(msgId)
                    },
                    onReact = { msg, reactionKey ->
                        messageMenuVisible = false
                        if (reactionKey == "dislike") {
                            val wasDisliked = msg.reactions.any { it.authorType == "user" && it.reaction == "dislike" }
                            vm.reactToMessage(msg.id, "dislike", null)
                            dislikeReasonMessageId = if (!wasDisliked) msg.id else null
                        } else {
                            if (dislikeReasonMessageId == msg.id) dislikeReasonMessageId = null
                            vm.reactToMessage(msg.id, reactionKey, null)
                        }
                    },
                )
            }
        }

        if (isExpandedScreen) {
            mainStage()
        } else {
            val hasBlockingOverlay = ui.deliverablePreview != null ||
                ui.imageLightbox != null ||
                ui.previewTarget != null ||
                showCreateFile ||
                fileRenameTarget != null ||
                messageMenuVisible ||
                selectingTextMessageId != null ||
                editingMessage != null ||
                showSearch ||
                showLibraryPicker ||
                taskMotion.active ||
                composerExpanded
            GaussianDrawerLayout(
                state = drawerState,
                retainOpen = retainSidebar,
                gesturesEnabled = !hasBlockingOverlay,
                predictiveBackEnabled = !hasBlockingOverlay,
                drawerContent = { bodyModifier, footerModifier ->
                    SidebarContent(
                        bodyModifier = bodyModifier,
                        footerModifier = footerModifier,
                        ui = ui,
                        user = user,
                        authReady = authReady,
                        collapsed = false,
                        showCloseButton = true,
                        resolveAssetUrl = { vm.resolveAssetUrl(it) },
                        onCloseDrawer = { scope.launch { drawerState.close() } },
                        onSelectMain = {
                            vm.openMainConversation()
                            scope.launch { drawerState.close() }
                        },
                        onCreateSide = {
                            vm.createSideConversation()
                            scope.launch { drawerState.close() }
                        },
                        onOpenLibrary = {
                            onOpenLibraryWithOrigin(SecondarySharedOrigin.SIDEBAR_LIBRARY)
                        },
                        onOpenSchedules = {
                            onOpenSchedulesWithOrigin(SecondarySharedOrigin.SIDEBAR_SCHEDULES)
                        },
                        onOpenPosts = {
                            vm.posts.markRead()
                            onOpenPostsWithOrigin(SecondarySharedOrigin.SIDEBAR_POSTS)
                        },
                        hasUnreadPosts = postsUi.hasUnread,
                        onOpenSearch = { showSearch = true },
                        onRefreshConversations = { vm.refreshConversations() },
                        onSelectConv = {
                            vm.openConversation(it)
                            scope.launch { drawerState.close() }
                        },
                        onTogglePin = { id, pin -> vm.togglePin(id, pin) },
                        onRename = { renameTarget = it },
                        onDelete = { deleteTarget = it },
                        onCreateProject = {
                            scope.launch { drawerState.close() }
                            editingProject = null
                            projectDialogOpen = true
                        },
                        onEditProject = { proj ->
                            scope.launch { drawerState.close() }
                            editingProject = proj
                            projectDialogOpen = true
                        },
                        onCreateInProject = { pid ->
                            vm.setActiveProject(pid)
                            vm.createSideConversation()
                            scope.launch { drawerState.close() }
                        },
                        onSelectProject = { pid -> vm.setActiveProject(pid) },
                        onShareConv = { conv ->
                            scope.launch { drawerState.close() }
                            shareTargetConv = conv
                        },
                        onMoveToProject = { conv ->
                            scope.launch { drawerState.close() }
                            moveProjectTargetConv = conv
                        },
                        onOpenSettings = {
                            onOpenSettingsWithOrigin(SecondarySharedOrigin.SIDEBAR_SETTINGS)
                        },
                        useSharedOrigin = true,
                    )
                },
            ) {
                mainStage()
            }
        }
    }

    // Dialogs & Sheets
    if (projectDialogOpen) {
        ProjectEditorDialog(
            project = editingProject,
            models = ui.availableModels,
            libraryFiles = libraryUi.files,
            onLoadDetail = { pid -> vm.getProjectDetail(pid).files.map { it.id }.toSet() },
            onSave = { eid, n, ic, desc, sp, mm, dm, sIds, eIds ->
                vm.saveProject(eid, n, ic, desc, sp, mm, dm, sIds, eIds)
            },
            onDelete = { pid -> vm.deleteProject(pid) },
            onDismiss = { projectDialogOpen = false },
        )
    }

    if (ui.canvasOpen && ui.canvases.isNotEmpty()) {
        CanvasSheet(
            canvases = ui.canvases,
            activeCanvas = ui.activeCanvas,
            loading = ui.canvasLoading,
            saving = ui.canvasSaving,
            error = ui.canvasError,
            onSelectCanvas = { vm.openCanvas(it, openSheet = true) },
            onSave = { id, title, content, ver -> vm.saveCanvas(id, title, content, ver) },
            onRevert = { id, ver -> vm.revertCanvas(id, ver) },
            onAiRewrite = { id, title, ver, sel, inst -> vm.rewriteCanvasSelection(id, title, ver, sel, inst) },
            onDismiss = { vm.closeCanvas() },
        )
    }

    shareTargetConv?.let { target ->
        ShareConversationDialog(
            conversationId = target.id,
            conversationTitle = if (target.kind == "main") assistantName else target.title,
            isMain = target.kind == "main",
            initialMessages = if (target.id == ui.currentConvId) ui.messages else emptyList(),
            shareSensitiveCheckEnabled = user?.shareSensitiveCheckEnabled == true,
            webBaseUrl = com.glassous.whitz.BuildConfig.API_BASE_URL.removeSuffix("/api").removeSuffix("/"),
            onLoadMessages = { cid -> vm.loadConversationMessagesForShare(cid) },
            onLoadShares = { cid -> vm.listConversationShares(cid) },
            onCheckSensitive = { cid, ids, all, r -> vm.checkShareSensitive(cid, ids, all, r) },
            onCreateShare = { cid, t, ids, all, exp, r -> vm.createShare(cid, t, ids, all, exp, r) },
            onRevokeShare = { sid -> vm.revokeShare(sid) },
            onDismiss = { shareTargetConv = null },
        )
    }

    partialQuoteTarget?.let { target ->
        PartialQuoteDialog(
            message = target,
            onAddQuote = { q -> vm.addQuote(q) },
            onDismiss = { partialQuoteTarget = null },
        )
    }

    moveProjectTargetConv?.let { target ->
        AlertDialog(
            onDismissRequest = { moveProjectTargetConv = null },
            containerColor = colors.canvas,
            title = { Text("归属项目空间", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    if (target.projectId != null) {
                        TextButton(
                            onClick = {
                                vm.moveConversationToProject(target.id, null)
                                moveProjectTargetConv = null
                            },
                        ) { Text("移出当前项目") }
                    }
                    ui.projects.forEach { proj ->
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(10.dp))
                                .clickable {
                                    vm.moveConversationToProject(target.id, proj.id)
                                    moveProjectTargetConv = null
                                }
                                .padding(horizontal = 10.dp, vertical = 10.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text("${proj.icon.ifBlank { "📁" }} ${proj.name}", color = colors.fg, fontSize = 14.sp)
                            if (target.projectId == proj.id) {
                                Spacer(Modifier.weight(1f))
                                Icon(Icons.Default.Check, contentDescription = null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(16.dp))
                            }
                        }
                    }
                    if (ui.projects.isEmpty()) {
                        Text("还没有项目空间，请先在侧栏新建项目。", fontSize = 13.sp, color = colors.fgMuted)
                    }
                }
            },
            confirmButton = { TextButton(onClick = { moveProjectTargetConv = null }) { Text("关闭") } },
        )
    }

    if (showSearch) {
        SearchDialog(
            recentConversations = ui.conversations,
            assistantName = assistantName,
            results = ui.searchResults,
            unifiedResults = ui.unifiedSearchResults,
            selectedSourceTab = ui.searchSourceTab,
            searching = ui.searching,
            onQueryChange = { vm.searchUnified(it) },
            onSelectSourceTab = { source, q -> vm.setSearchSourceTab(source, q) },
            onSelectConversation = { id, msgId ->
                if (msgId != null) {
                    vm.openConversationAndFocus(id, msgId)
                } else {
                    vm.openConversation(id)
                }
                scope.launch { drawerState.close() }
            },
            onSelectFileHit = { hit ->
                vm.openFileById(hit.fileId, hit.filename, hit.conversationId)
                scope.launch { drawerState.close() }
            },
            onSelectMemoryHit = {
                onOpenSettingsRoute("settings/memory")
            },
            onDismiss = { showSearch = false },
        )
    }

    if (showLibraryPicker) {
        LibraryAttachDialog(
            fetchLibrary = { q -> vm.fetchLibraryFiles(q) },
            onAttach = { ids -> vm.attachFromLibrary(ids) },
            onDismiss = { showLibraryPicker = false },
        )
    }

    ui.deliverablePreview?.let { deliv ->
        DeliverableDialog(
            state = deliv,
            onDismiss = { vm.closeDeliverable() },
            onSaveContent = { newContent -> vm.saveDeliverableContent(newContent) },
            onResolveDownloadUrl = { f -> vm.getDownloadUrl(f) },
            onLocateMessage = { f -> vm.locateFileMessage(f) },
        )
    }

    ui.imageLightbox?.let { lb ->
        ImageLightboxDialog(
            state = lb,
            onDismiss = { vm.closeImageLightbox() },
            onLocateMessage = { f -> vm.locateFileMessage(f) },
            onResolveDownloadUrl = { f -> vm.getDownloadUrl(f) },
        )
    }

    if (showCreateFile) {
        CreateTextFileDialog(
            onDismiss = { showCreateFile = false },
            onCreate = { name, content -> vm.createTextFile(name, content, openAfter = true) },
        )
    }

    fileRenameTarget?.let { target ->
        RenameFileDialog(
            file = target,
            onDismiss = { fileRenameTarget = null },
            onConfirm = { newName -> vm.renameFile(target, newName) },
        )
    }

    ui.previewTarget?.let { target ->
        FilePreviewDialog(target = target, onDismiss = { vm.closeFilePreview() })
    }

    renameTarget?.let { conv ->
        var newTitle by remember(conv.id) { mutableStateOf(conv.title) }
        var generatingTitle by remember(conv.id) { mutableStateOf(false) }
        var renameErr by remember(conv.id) { mutableStateOf<String?>(null) }
        AlertDialog(
            onDismissRequest = { if (!generatingTitle) renameTarget = null },
            containerColor = colors.canvas,
            title = { Text("重命名旁聊", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    WhitzTextField(
                        value = newTitle,
                        onValueChange = { newTitle = it },
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        TextButton(
                            enabled = !generatingTitle,
                            onClick = {
                                generatingTitle = true
                                renameErr = null
                                vm.generateRenameTitle(
                                    convId = conv.id,
                                    onText = { partial -> newTitle = partial },
                                    onDone = { final ->
                                        newTitle = final
                                        generatingTitle = false
                                    },
                                    onError = { msg ->
                                        renameErr = msg
                                        generatingTitle = false
                                    },
                                )
                            },
                            contentPadding = PaddingValues(horizontal = 4.dp),
                        ) {
                            Icon(Icons.Default.AutoAwesome, contentDescription = null, modifier = Modifier.size(15.dp))
                            Spacer(modifier = Modifier.width(4.dp))
                            Text(if (generatingTitle) "生成中..." else "AI 生成标题", fontSize = 12.5.sp)
                        }
                    }
                    if (!renameErr.isNullOrBlank()) {
                        Text(renameErr!!, fontSize = 12.sp, color = colors.danger)
                    }
                }
            },
            dismissButton = { TextButton(enabled = !generatingTitle, onClick = { renameTarget = null }) { Text("取消") } },
            confirmButton = {
                Button(
                    enabled = !generatingTitle && newTitle.trim().isNotEmpty(),
                    onClick = {
                        vm.renameConversation(conv.id, newTitle)
                        renameTarget = null
                    },
                    shapes = ButtonDefaults.shapesFor(36.dp),
                ) { Text("保存") }
            },
        )
    }

    pendingAssistantCropUri?.let { uri ->
        com.glassous.whitz.feature.settings.AvatarCropDialog(
            imageUri = uri,
            title = "裁剪助手头像",
            onConfirm = { dataUrl ->
                pendingAssistantCropUri = null
                vm.updateAssistantQuickProfile(
                    avatarDataUrl = dataUrl,
                    onError = { msg -> scope.launch { snackbarHostState.showSnackbar(msg) } },
                )
            },
            onDismiss = { pendingAssistantCropUri = null },
        )
    }

    if (showAssistantQuickRename) {
        AlertDialog(
            onDismissRequest = { showAssistantQuickRename = false },
            containerColor = colors.canvas,
            title = { Text("修改助手昵称", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    WhitzTextField(
                        value = assistantQuickNameDraft,
                        onValueChange = { assistantQuickNameDraft = it },
                        placeholder = "输入助手昵称",
                        modifier = Modifier.fillMaxWidth(),
                    )
                    if (!assistantQuickError.isNullOrBlank()) {
                        Text(assistantQuickError!!, fontSize = 12.sp, color = colors.danger)
                    }
                }
            },
            dismissButton = { TextButton(onClick = { showAssistantQuickRename = false }) { Text("取消") } },
            confirmButton = {
                Button(
                    onClick = {
                        vm.updateAssistantQuickProfile(
                            name = assistantQuickNameDraft,
                            onDone = { showAssistantQuickRename = false },
                            onError = { assistantQuickError = it },
                        )
                    },
                    shapes = ButtonDefaults.shapesFor(36.dp),
                ) { Text("保存") }
            },
        )
    }

    deleteTarget?.let { conv ->
        AlertDialog(
            onDismissRequest = { deleteTarget = null },
            containerColor = colors.canvas,
            title = { Text("删除旁聊", fontWeight = FontWeight.SemiBold, color = colors.fg) },
            text = {
                Text(
                    "确定删除旁聊「${conv.title}」吗？此操作不可撤销；该旁聊中上传的文件仍会保留在资料库中。",
                    color = colors.fgMuted,
                )
            },
            dismissButton = { TextButton(onClick = { deleteTarget = null }) { Text("取消") } },
            confirmButton = {
                Button(
                    onClick = {
                        vm.deleteConversation(conv.id)
                        deleteTarget = null
                    },
                    shapes = ButtonDefaults.shapesFor(36.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = colors.danger),
                ) { Text("删除") }
            },
        )
    }
}

private val SIDEBAR_ACTIVE_RUN_STATUSES = setOf(
    "starting",
    "queued",
    "running",
    "waiting",
    "waiting_for_approval",
    "waiting_for_clarify",
)

private fun isConvRunning(c: Conversation?): Boolean =
    c?.activeRunStatus != null && c.activeRunStatus in SIDEBAR_ACTIVE_RUN_STATUSES

@OptIn(ExperimentalMaterial3Api::class, ExperimentalMaterial3ExpressiveApi::class)
@Composable
private fun SidebarContent(
    ui: ChatUiState,
    user: User?,
    authReady: Boolean,
    collapsed: Boolean,
    showCloseButton: Boolean,
    resolveAssetUrl: (String?) -> String?,
    onCloseDrawer: () -> Unit,
    onSelectMain: () -> Unit,
    onCreateSide: () -> Unit,
    onOpenLibrary: () -> Unit,
    onOpenSchedules: () -> Unit,
    onOpenPosts: () -> Unit,
    hasUnreadPosts: Boolean = false,
    onOpenSearch: () -> Unit,
    onRefreshConversations: () -> Unit,
    onSelectConv: (String) -> Unit,
    onTogglePin: (String, Boolean) -> Unit,
    onRename: (Conversation) -> Unit,
    onDelete: (Conversation) -> Unit,
    onCreateProject: () -> Unit,
    onEditProject: (Project) -> Unit,
    onCreateInProject: (String) -> Unit,
    onSelectProject: (String?) -> Unit,
    onShareConv: (Conversation) -> Unit,
    onMoveToProject: (Conversation) -> Unit,
    onOpenSettings: () -> Unit,
    useSharedOrigin: Boolean = false,
    bodyModifier: Modifier = Modifier,
    footerModifier: Modifier = Modifier,
) {
    val colors = LocalWhitzColors.current
    val oneHanded = LocalOneHandedConfig.current
    val navBottom = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
    val assistantName = user?.resolvedAssistantName() ?: "Whitz"
    val assistantAvatarUrl = resolveAssetUrl(user?.assistantAvatarUrl)
    val userAvatarUrl = resolveAssetUrl(user?.avatarUrl)
    val mainConv = ui.mainConversation
    val isMainSelected = mainConv != null && ui.currentConvId == mainConv.id

    var sidebarCoords by remember { mutableStateOf<LayoutCoordinates?>(null) }
    var convMenuVisible by remember { mutableStateOf(false) }
    var convMenuTarget by remember { mutableStateOf<SidebarConvMenuTarget?>(null) }

    BackHandler(enabled = convMenuVisible) { convMenuVisible = false }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .onGloballyPositioned { sidebarCoords = it },
    ) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .statusBarsPadding()
            .padding(horizontal = 10.dp),
    ) {
        Column(modifier = Modifier.weight(1f).fillMaxWidth().then(bodyModifier)) {
        // Brand Header
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 4.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (collapsed) {
                Box(
                    modifier = Modifier
                        .size(40.dp)
                        .clip(RoundedCornerShape(12.dp))
                        .clickable(onClick = onSelectMain),
                    contentAlignment = Alignment.Center,
                ) {
                    WhitzLogoMark(modifier = Modifier.size(26.dp))
                }
            } else {
                WhitzBrandMark(
                    modifier = Modifier
                        .clip(RoundedCornerShape(10.dp))
                        .clickable(onClick = onSelectMain)
                        .padding(horizontal = 4.dp, vertical = 4.dp),
                )
                Spacer(modifier = Modifier.weight(1f))
                if (showCloseButton) {
                    IconButton(onClick = onCloseDrawer, modifier = Modifier.size(34.dp)) {
                        Icon(Icons.Default.Close, contentDescription = "关闭侧栏", tint = colors.fgFaint, modifier = Modifier.size(18.dp))
                    }
                }
            }
        }

        val actionRowsSection: @Composable () -> Unit = {
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                val postsRow: @Composable (Modifier) -> Unit = { titleMod ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(42.dp)
                            .clip(RoundedCornerShape(12.dp))
                            .pressClickable(onClick = onOpenPosts)
                            .padding(horizontal = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Box {
                            Icon(Icons.Filled.AutoAwesome, contentDescription = "动态", tint = colors.fgMuted, modifier = Modifier.size(19.dp))
                            if (hasUnreadPosts) {
                                Box(
                                    modifier = Modifier
                                        .align(Alignment.TopEnd)
                                        .size(7.dp)
                                        .clip(CircleShape)
                                        .background(colors.danger),
                                )
                            }
                        }
                        if (!collapsed) {
                            Spacer(modifier = Modifier.width(12.dp))
                            Text("动态", fontSize = 14.5.sp, fontWeight = FontWeight.Medium, color = colors.fgMuted, modifier = titleMod)
                        }
                    }
                }
                if (useSharedOrigin) {
                    SharedCardOriginContainer(
                        origin = SecondarySharedOrigin.SIDEBAR_POSTS,
                        shape = RoundedCornerShape(12.dp),
                        content = postsRow,
                    )
                } else {
                    postsRow(Modifier)
                }

                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(42.dp)
                        .clip(RoundedCornerShape(12.dp))
                        .pressClickable(onClick = onOpenSearch)
                        .padding(horizontal = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(Icons.Default.Search, contentDescription = "搜索", tint = colors.fgMuted, modifier = Modifier.size(19.dp))
                    if (!collapsed) {
                        Spacer(modifier = Modifier.width(12.dp))
                        Text("搜索", fontSize = 14.5.sp, fontWeight = FontWeight.Medium, color = colors.fgMuted)
                    }
                }

                val libraryRow: @Composable (Modifier) -> Unit = { titleMod ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(42.dp)
                            .clip(RoundedCornerShape(12.dp))
                            .pressClickable(onClick = onOpenLibrary)
                            .padding(horizontal = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Icon(Icons.Default.FolderOpen, contentDescription = "资料库", tint = colors.fgMuted, modifier = Modifier.size(19.dp))
                        if (!collapsed) {
                            Spacer(modifier = Modifier.width(12.dp))
                            Text("资料库", fontSize = 14.5.sp, fontWeight = FontWeight.Medium, color = colors.fgMuted, modifier = titleMod)
                        }
                    }
                }
                if (useSharedOrigin) {
                    SharedCardOriginContainer(
                        origin = SecondarySharedOrigin.SIDEBAR_LIBRARY,
                        shape = RoundedCornerShape(12.dp),
                        content = libraryRow,
                    )
                } else {
                    libraryRow(Modifier)
                }

                val schedulesRow: @Composable (Modifier) -> Unit = { titleMod ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(42.dp)
                            .clip(RoundedCornerShape(12.dp))
                            .pressClickable(onClick = onOpenSchedules)
                            .padding(horizontal = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Icon(Icons.Default.Schedule, contentDescription = "定时任务", tint = colors.fgMuted, modifier = Modifier.size(19.dp))
                        if (!collapsed) {
                            Spacer(modifier = Modifier.width(12.dp))
                            Text("定时任务", fontSize = 14.5.sp, fontWeight = FontWeight.Medium, color = colors.fgMuted, modifier = titleMod)
                        }
                    }
                }
                if (useSharedOrigin) {
                    SharedCardOriginContainer(
                        origin = SecondarySharedOrigin.SIDEBAR_SCHEDULES,
                        shape = RoundedCornerShape(12.dp),
                        content = schedulesRow,
                    )
                } else {
                    schedulesRow(Modifier)
                }
            }
        }

        val mainChatEntry: @Composable () -> Unit = {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(14.dp))
                    .background(if (isMainSelected) colors.hover else Color.Transparent)
                    .clickable(onClick = onSelectMain)
                    .padding(horizontal = 10.dp, vertical = 9.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(
                    modifier = Modifier
                        .size(30.dp)
                        .clip(CircleShape)
                        .background(colors.canvas),
                    contentAlignment = Alignment.Center,
                ) {
                    if (!assistantAvatarUrl.isNullOrBlank()) {
                        AsyncImage(
                            model = assistantAvatarUrl,
                            contentDescription = assistantName,
                            contentScale = ContentScale.Crop,
                            modifier = Modifier.fillMaxSize(),
                        )
                    } else {
                        WhitzLogoMark(modifier = Modifier.size(16.dp))
                    }
                }
                Spacer(modifier = Modifier.width(10.dp))
                Text(
                    text = assistantName,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.Medium,
                    color = if (isMainSelected) colors.fg else colors.fgMuted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
                Box(
                    modifier = Modifier
                        .padding(start = 6.dp)
                        .clip(RoundedCornerShape(999.dp))
                        .background(colors.canvas)
                        .padding(horizontal = 6.dp, vertical = 2.dp),
                ) {
                    Text("主聊", fontSize = 10.sp, fontWeight = FontWeight.Medium, color = colors.fgFaint)
                }
                if (isConvRunning(mainConv)) {
                    Box(
                        modifier = Modifier
                            .padding(start = 6.dp)
                            .size(6.dp)
                            .clip(CircleShape)
                            .background(MaterialTheme.colorScheme.primary),
                    )
                }
            }
            if (!collapsed && mainConv != null) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 10.dp, vertical = 2.dp),
                    horizontalArrangement = Arrangement.End,
                ) {
                    Text(
                        text = "分享主聊选定消息",
                        fontSize = 11.sp,
                        color = colors.fgFaint,
                        modifier = Modifier.clickable { onShareConv(mainConv) },
                    )
                }
            }
            if (!collapsed) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 6.dp, bottom = 2.dp),
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(start = 10.dp, end = 6.dp, bottom = 2.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "项目空间",
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Medium,
                            color = colors.fgFaint,
                            modifier = Modifier.weight(1f),
                        )
                        Text(
                            text = "+ 新建",
                            fontSize = 11.5.sp,
                            color = MaterialTheme.colorScheme.primary,
                            modifier = Modifier.clickable { onCreateProject() },
                        )
                    }
                    if (ui.activeProjectId != null) {
                        Text(
                            text = "← 返回全部旁聊",
                            fontSize = 11.5.sp,
                            color = MaterialTheme.colorScheme.primary,
                            modifier = Modifier
                                .padding(horizontal = 10.dp, vertical = 3.dp)
                                .clickable { onSelectProject(null) },
                        )
                    }
                    ui.projects.forEach { proj ->
                        val active = ui.activeProjectId == proj.id
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(10.dp))
                                .background(if (active) colors.surface else Color.Transparent)
                                .clickable {
                                    onSelectProject(if (active) null else proj.id)
                                }
                                .padding(horizontal = 10.dp, vertical = 6.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(proj.icon.ifBlank { "📁" }, fontSize = 13.sp)
                            Spacer(Modifier.width(6.dp))
                            Text(
                                text = proj.name,
                                fontSize = 13.sp,
                                fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                                color = if (active) colors.fg else colors.fgMuted,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.weight(1f),
                            )
                            Icon(
                                imageVector = Icons.Default.Add,
                                contentDescription = "在项目中新建对话",
                                tint = colors.fgFaint,
                                modifier = Modifier
                                    .size(18.dp)
                                    .clickable { onCreateInProject(proj.id) },
                            )
                            Spacer(Modifier.width(4.dp))
                            Icon(
                                imageVector = Icons.Default.Settings,
                                contentDescription = "编辑项目",
                                tint = colors.fgFaint,
                                modifier = Modifier
                                    .size(16.dp)
                                    .clickable { onEditProject(proj) },
                            )
                        }
                    }
                }
            }
        }

        val sideChatsHeader: @Composable () -> Unit = {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(start = 10.dp, end = 2.dp, top = 4.dp, bottom = 2.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = "旁聊",
                    fontSize = 12.5.sp,
                    fontWeight = FontWeight.Medium,
                    color = colors.fgFaint,
                    modifier = Modifier.weight(1f),
                )
                IconButton(
                    onClick = onCreateSide,
                    modifier = Modifier.size(30.dp),
                ) {
                    Icon(
                        imageVector = Icons.Default.Add,
                        contentDescription = "新建旁聊",
                        tint = colors.fgMuted,
                        modifier = Modifier.size(18.dp),
                    )
                }
            }
        }

        val sideChatsListSection: @Composable (Modifier) -> Unit = { listModifier ->
            val sideList = remember(ui.sideConversations, ui.activeProjectId) {
                val pid = ui.activeProjectId
                if (pid == null) ui.sideConversations else ui.sideConversations.filter { it.projectId == pid }
            }
            val pinned = remember(sideList) { sideList.filter { it.isPinned } }
            val recent = remember(sideList) { sideList.filterNot { it.isPinned } }
            val showColdStartLoading = (!authReady || ui.conversationsLoading) && ui.conversations.isEmpty()

            if (showColdStartLoading) {
                Box(modifier = listModifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
                    WhitzLoadingIndicator(size = 56.dp)
                }
            } else {
                val pullRefreshState = rememberPullToRefreshState()
                PullToRefreshBox(
                    isRefreshing = ui.conversationsRefreshing,
                    onRefresh = onRefreshConversations,
                    state = pullRefreshState,
                    indicator = {
                        PullToRefreshDefaults.LoadingIndicator(
                            state = pullRefreshState,
                            isRefreshing = ui.conversationsRefreshing,
                            modifier = Modifier.align(Alignment.TopCenter),
                        )
                    },
                    modifier = listModifier.fillMaxWidth(),
                ) {
                    if (sideList.isEmpty()) {
                        Box(
                            modifier = Modifier
                                .fillMaxSize()
                                .verticalScroll(rememberScrollState()),
                            contentAlignment = Alignment.Center,
                        ) {
                            Text(
                                text = if (oneHanded.enabled) {
                                    "还没有旁聊\n点击下方「+」新建旁聊"
                                } else {
                                    "还没有旁聊\n点击上方「+」新建旁聊"
                                },
                                color = colors.fgFaint,
                                fontSize = 13.sp,
                                textAlign = TextAlign.Center,
                                lineHeight = 20.sp,
                            )
                        }
                    } else {
                        LazyColumn(
                            modifier = Modifier.fillMaxSize(),
                            contentPadding = PaddingValues(vertical = 4.dp),
                            verticalArrangement = Arrangement.spacedBy(2.dp),
                        ) {
                            if (pinned.isNotEmpty()) {
                                item(key = "hdr-pinned") {
                                    Text(
                                        text = "置顶旁聊",
                                        fontSize = 11.5.sp,
                                        fontWeight = FontWeight.Medium,
                                        color = colors.fgFaint,
                                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                                    )
                                }
                                items(pinned, key = { it.id }) { conv ->
                                    ConversationRow(
                                        conv = conv,
                                        selected = conv.id == ui.currentConvId,
                                        onSelect = { onSelectConv(conv.id) },
                                        onLongPress = { windowOffset ->
                                            val coords = sidebarCoords
                                            if (coords != null && coords.isAttached) {
                                                convMenuTarget = SidebarConvMenuTarget(
                                                    conv = conv,
                                                    anchorInSidebar = coords.windowToLocal(windowOffset),
                                                )
                                                convMenuVisible = true
                                            }
                                        },
                                    )
                                }
                            }

                            if (recent.isNotEmpty()) {
                                if (pinned.isNotEmpty()) {
                                    item(key = "hdr-recent") {
                                        Text(
                                            text = "最近旁聊",
                                            fontSize = 11.5.sp,
                                            fontWeight = FontWeight.Medium,
                                            color = colors.fgFaint,
                                            modifier = Modifier.padding(start = 10.dp, end = 10.dp, top = 10.dp, bottom = 4.dp),
                                        )
                                    }
                                }
                                items(recent, key = { it.id }) { conv ->
                                    ConversationRow(
                                        conv = conv,
                                        selected = conv.id == ui.currentConvId,
                                        onSelect = { onSelectConv(conv.id) },
                                        onLongPress = { windowOffset ->
                                            val coords = sidebarCoords
                                            if (coords != null && coords.isAttached) {
                                                convMenuTarget = SidebarConvMenuTarget(
                                                    conv = conv,
                                                    anchorInSidebar = coords.windowToLocal(windowOffset),
                                                )
                                                convMenuVisible = true
                                            }
                                        },
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }

        if (oneHanded.enabled) {
            // One-Handed Mode: Conversation list at top, fixed button controls docked at bottom
            if (collapsed) {
                Spacer(modifier = Modifier.weight(1f))
                actionRowsSection()
            } else {
                sideChatsListSection(Modifier.weight(1f))
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 6.dp)
                        .height(0.5.dp)
                        .background(colors.line),
                )
                sideChatsHeader()
                Spacer(modifier = Modifier.height(4.dp))
                mainChatEntry()
                Spacer(modifier = Modifier.height(6.dp))
                actionRowsSection()
            }
        } else {
            // Standard Mode: Action rows & Main Chat at top, conversation list below
            actionRowsSection()
            Spacer(modifier = Modifier.height(8.dp))
            if (collapsed) {
                Spacer(modifier = Modifier.weight(1f))
            } else {
                mainChatEntry()
                Spacer(modifier = Modifier.height(8.dp))
                sideChatsHeader()
                sideChatsListSection(Modifier.weight(1f))
            }
        }

        }

        // Very Bottom: User profile (kept at the very bottom)
        val settingsProfileRow: @Composable () -> Unit = {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(14.dp))
                    .pressClickable(onClick = onOpenSettings)
                    .padding(horizontal = 8.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (!userAvatarUrl.isNullOrBlank()) {
                    AsyncImage(
                        model = userAvatarUrl,
                        contentDescription = "头像",
                        contentScale = ContentScale.Crop,
                        modifier = Modifier.size(34.dp).clip(CircleShape),
                    )
                } else {
                    Box(
                        modifier = Modifier
                            .size(34.dp)
                            .clip(CircleShape)
                            .background(MaterialTheme.colorScheme.primary),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(
                            text = (user?.displayName?.firstOrNull() ?: 'U').uppercase(),
                            color = MaterialTheme.colorScheme.onPrimary,
                            fontWeight = FontWeight.Bold,
                            fontSize = 14.sp,
                        )
                    }
                }
                if (!collapsed) {
                    Spacer(modifier = Modifier.width(10.dp))
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = user?.displayName ?: "未登录",
                            fontSize = 13.5.sp,
                            fontWeight = FontWeight.Medium,
                            color = colors.fg,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                        val creditsLabel = ui.credits?.let { "${it.tierLabel} · ${it.quotaPercentLabel()}" }
                            ?: (user?.email ?: "")
                        Text(
                            text = creditsLabel,
                            fontSize = 11.sp,
                            color = colors.fgFaint,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
            }
        }
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .then(footerModifier)
                .padding(top = 8.dp, bottom = navBottom + 10.dp),
        ) {
            if (useSharedOrigin) {
                SharedCardOriginContainer(
                    origin = SecondarySharedOrigin.SIDEBAR_SETTINGS,
                    shape = RoundedCornerShape(14.dp),
                ) { _ ->
                    settingsProfileRow()
                }
            } else {
                settingsProfileRow()
            }
        }
    }

        val latestConv = convMenuTarget?.let { target ->
            ui.conversations.firstOrNull { it.id == target.conv.id } ?: target.conv
        }
        SidebarConvMenuOverlay(
            visible = convMenuVisible,
            conv = latestConv,
            anchorInSidebar = convMenuTarget?.anchorInSidebar,
            onDismiss = { convMenuVisible = false },
            onTogglePin = { conv ->
                convMenuVisible = false
                onTogglePin(conv.id, !conv.isPinned)
            },
            onRename = { conv ->
                convMenuVisible = false
                onRename(conv)
            },
            onDelete = { conv ->
                convMenuVisible = false
                onDelete(conv)
            },
            onShare = { conv ->
                convMenuVisible = false
                onShareConv(conv)
            },
            onMoveToProject = { conv ->
                convMenuVisible = false
                onMoveToProject(conv)
            },
        )
    }
}

@Composable
private fun ConversationRow(
    conv: Conversation,
    selected: Boolean,
    onSelect: () -> Unit,
    onLongPress: (Offset) -> Unit,
) {
    val colors = LocalWhitzColors.current
    val haptic = LocalHapticFeedback.current
    var rowCoords by remember(conv.id) { mutableStateOf<LayoutCoordinates?>(null) }

    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(if (selected) colors.hover else Color.Transparent)
            .onGloballyPositioned { rowCoords = it }
            .pointerInput(conv.id) {
                detectTapGestures(
                    onTap = { onSelect() },
                    onLongPress = { localOffset ->
                        val coords = rowCoords
                        if (coords != null && coords.isAttached) {
                            haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                            onLongPress(coords.localToWindow(localOffset))
                        }
                    },
                )
            }
            .padding(horizontal = 12.dp, vertical = 11.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (isConvRunning(conv)) {
            Box(
                modifier = Modifier
                    .size(6.dp)
                    .clip(CircleShape)
                    .background(MaterialTheme.colorScheme.primary),
            )
            Spacer(modifier = Modifier.width(8.dp))
        }
        if (conv.isPinned) {
            Icon(
                Icons.Default.PushPin,
                contentDescription = "已置顶",
                tint = colors.fgFaint,
                modifier = Modifier.size(13.dp),
            )
            Spacer(modifier = Modifier.width(6.dp))
        }
        Text(
            text = conv.displaySideTitle(),
            fontSize = 14.sp,
            fontWeight = if (selected) FontWeight.Medium else FontWeight.Normal,
            color = if (selected) colors.fg else colors.fgMuted,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f),
        )
        if (conv.isScheduledSide()) {
            Spacer(modifier = Modifier.width(6.dp))
            Row(
                modifier = Modifier
                    .clip(RoundedCornerShape(999.dp))
                    .background(colors.surface)
                    .padding(horizontal = 6.dp, vertical = 2.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(3.dp),
            ) {
                Icon(
                    imageVector = Icons.Default.Schedule,
                    contentDescription = null,
                    tint = colors.fgMuted,
                    modifier = Modifier.size(10.dp),
                )
                Text(
                    text = "定时",
                    fontSize = 10.sp,
                    fontWeight = FontWeight.Medium,
                    color = colors.fgMuted,
                )
            }
        }
    }
}

private data class SidebarConvMenuTarget(
    val conv: Conversation,
    val anchorInSidebar: Offset,
)

private data class MessageMenuTarget(
    val message: Message,
    val anchorInStage: Offset,
)

@Composable
private fun WhitzFloatingMenuCard(
    modifier: Modifier = Modifier,
    content: @Composable () -> Unit,
) {
    val colors = LocalWhitzColors.current
    Surface(
        shape = RoundedCornerShape(20.dp),
        color = colors.hover,
        border = BorderStroke(0.5.dp, colors.line),
        shadowElevation = 8.dp,
        modifier = modifier.clickable(
            interactionSource = remember { MutableInteractionSource() },
            indication = null,
            onClick = {},
        ),
    ) {
        content()
    }
}

@Composable
private fun WhitzFloatingMenuItem(
    icon: ImageVector,
    label: String,
    onClick: () -> Unit,
    tint: Color = LocalWhitzColors.current.fg,
    highlighted: Boolean = false,
) {
    val colors = LocalWhitzColors.current
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .height(42.dp)
            .clip(RoundedCornerShape(14.dp))
            .background(if (highlighted) colors.active else Color.Transparent)
            .clickable(onClick = onClick)
            .padding(horizontal = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(
            imageVector = icon,
            contentDescription = label,
            tint = tint,
            modifier = Modifier.size(18.dp),
        )
        Spacer(modifier = Modifier.width(10.dp))
        Text(
            text = label,
            fontSize = 14.sp,
            fontWeight = FontWeight.Medium,
            color = tint,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

private val FloatingMenuEnterCurve = CubicBezierEasing(0.18f, 1.0f, 0.30f, 1.0f)
private val FloatingMenuExitCurve = CubicBezierEasing(0.4f, 0.0f, 0.2f, 1.0f)

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
private fun SidebarConvMenuOverlay(
    visible: Boolean,
    conv: Conversation?,
    anchorInSidebar: Offset?,
    onDismiss: () -> Unit,
    onTogglePin: (Conversation) -> Unit,
    onRename: (Conversation) -> Unit,
    onDelete: (Conversation) -> Unit,
    onShare: (Conversation) -> Unit,
    onMoveToProject: (Conversation) -> Unit,
) {
    val colors = LocalWhitzColors.current
    val density = LocalDensity.current
    val statusTopPx = with(density) { WindowInsets.statusBars.asPaddingValues().calculateTopPadding().toPx() }
    val navBottomPx = with(density) { WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding().toPx() }

    BoxWithConstraints(modifier = Modifier.fillMaxSize()) {
        val containerWidthPx = with(density) { maxWidth.toPx() }
        val containerHeightPx = with(density) { maxHeight.toPx() }
        val edgePaddingPx = with(density) { 12.dp.toPx() }
        val verticalGapPx = with(density) { 8.dp.toPx() }
        val topSafePx = statusTopPx + edgePaddingPx
        val bottomSafePx = navBottomPx + edgePaddingPx
        val cardWidthDp = 176.dp
        val cardWidthPx = with(density) { cardWidthDp.toPx() }
        val estCardHeightPx = with(density) { 150.dp.toPx() }

        val anchor = anchorInSidebar ?: Offset.Zero
        val spaceAbove = anchor.y - verticalGapPx - topSafePx
        val spaceBelow = containerHeightPx - anchor.y - verticalGapPx - bottomSafePx
        // Prefer expanding upward unless space above is insufficient
        val expandUpward = spaceAbove >= estCardHeightPx || spaceAbove >= spaceBelow
        val estLeftX = (anchor.x - cardWidthPx / 2f).coerceIn(
            edgePaddingPx,
            (containerWidthPx - cardWidthPx - edgePaddingPx).coerceAtLeast(edgePaddingPx),
        )
        val pivotX = ((anchor.x - estLeftX) / cardWidthPx).coerceIn(0.15f, 0.85f)
        val transformOrigin = TransformOrigin(pivotX, if (expandUpward) 1f else 0f)

        if (visible) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .clickable(
                        interactionSource = remember { MutableInteractionSource() },
                        indication = null,
                        onClick = onDismiss,
                    ),
            )
        }

        Layout(
            modifier = Modifier.fillMaxSize(),
            content = {
                AnimatedVisibility(
                    visible = visible && conv != null && anchorInSidebar != null,
                    enter = scaleIn(
                        initialScale = 0.62f,
                        transformOrigin = transformOrigin,
                        animationSpec = tween(durationMillis = 260, easing = FloatingMenuEnterCurve),
                    ) + slideInVertically(
                        animationSpec = tween(durationMillis = 260, easing = FloatingMenuEnterCurve),
                    ) { if (expandUpward) (it * 0.24f).roundToInt() else -(it * 0.24f).roundToInt() } +
                        fadeIn(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)),
                    exit = scaleOut(
                        targetScale = 0.72f,
                        transformOrigin = transformOrigin,
                        animationSpec = tween(durationMillis = 180, easing = FloatingMenuExitCurve),
                    ) + slideOutVertically(
                        animationSpec = tween(durationMillis = 180, easing = FloatingMenuExitCurve),
                    ) { if (expandUpward) (it * 0.18f).roundToInt() else -(it * 0.18f).roundToInt() } +
                        fadeOut(animationSpec = tween(durationMillis = 140, easing = FloatingMenuExitCurve)),
                ) {
                    val target = conv ?: return@AnimatedVisibility
                    WhitzFloatingMenuCard {
                        Column(
                            modifier = Modifier
                                .width(cardWidthDp)
                                .padding(6.dp),
                            verticalArrangement = Arrangement.spacedBy(4.dp),
                        ) {
                            WhitzFloatingMenuItem(
                                icon = Icons.Default.PushPin,
                                label = if (target.isPinned) "取消置顶" else "置顶",
                                onClick = { onTogglePin(target) },
                            )
                            WhitzFloatingMenuItem(
                                icon = Icons.Default.Edit,
                                label = "重命名",
                                onClick = { onRename(target) },
                            )
                            WhitzFloatingMenuItem(
                                icon = Icons.Default.Share,
                                label = "分享只读链接",
                                onClick = { onShare(target) },
                            )
                            WhitzFloatingMenuItem(
                                icon = Icons.Default.Settings,
                                label = "归属项目",
                                onClick = { onMoveToProject(target) },
                            )
                            WhitzFloatingMenuItem(
                                icon = Icons.Default.Delete,
                                label = "删除",
                                tint = colors.danger,
                                onClick = { onDelete(target) },
                            )
                        }
                    }
                }
            },
        ) { measurables, constraints ->
            val placeables = measurables.map { it.measure(constraints.copy(minWidth = 0, minHeight = 0)) }
            val padPx = edgePaddingPx.roundToInt()
            val topPadPx = topSafePx.roundToInt()
            val bottomPadPx = bottomSafePx.roundToInt()
            val gapPx = verticalGapPx.roundToInt()
            layout(constraints.maxWidth, constraints.maxHeight) {
                if (anchorInSidebar != null) {
                    placeables.forEach { placeable ->
                        val x = (anchorInSidebar.x - placeable.width / 2f).roundToInt().coerceIn(
                            padPx,
                            (constraints.maxWidth - placeable.width - padPx).coerceAtLeast(padPx),
                        )
                        val y = if (expandUpward) {
                            (anchorInSidebar.y - gapPx - placeable.height).roundToInt().coerceAtLeast(topPadPx)
                        } else {
                            (anchorInSidebar.y + gapPx).roundToInt().coerceIn(
                                topPadPx,
                                (constraints.maxHeight - placeable.height - bottomPadPx).coerceAtLeast(topPadPx),
                            )
                        }
                        placeable.place(x, y)
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
private fun MessageActionMenuOverlay(
    visible: Boolean,
    message: Message?,
    anchorInStage: Offset?,
    streaming: Boolean,
    hasActiveUploads: Boolean,
    isMainChat: Boolean,
    onDismiss: () -> Unit,
    onCopy: (String) -> Unit,
    onQuote: (Message) -> Unit,
    onFork: (String) -> Unit,
    onEdit: (Message) -> Unit,
    onSelectText: (String) -> Unit,
    onRegenerate: (String) -> Unit,
    onReact: (Message, String) -> Unit,
) {
    val colors = LocalWhitzColors.current
    val density = LocalDensity.current
    val statusTopPx = with(density) { WindowInsets.statusBars.asPaddingValues().calculateTopPadding().toPx() }
    val navBottomPx = with(density) { WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding().toPx() }

    BoxWithConstraints(modifier = Modifier.fillMaxSize()) {
        val containerWidthPx = with(density) { maxWidth.toPx() }
        val containerHeightPx = with(density) { maxHeight.toPx() }
        val edgePaddingPx = with(density) { 12.dp.toPx() }
        val verticalGapPx = with(density) { 10.dp.toPx() }
        val topSafePx = statusTopPx + edgePaddingPx
        val bottomSafePx = navBottomPx + edgePaddingPx
        val isAssistant = message != null && message.role != "user"
        val actionCardWidthDp = 176.dp
        val estWidthPx = with(density) { (if (isAssistant) 216.dp else actionCardWidthDp).toPx() }
        val estHeightPx = with(density) { (if (isAssistant) 224.dp else 154.dp).toPx() }

        val anchor = anchorInStage ?: Offset.Zero
        val spaceAbove = anchor.y - verticalGapPx - topSafePx
        val spaceBelow = containerHeightPx - anchor.y - verticalGapPx - bottomSafePx
        // Prefer expanding upward unless space above is insufficient
        val expandUpward = spaceAbove >= estHeightPx || spaceAbove >= spaceBelow
        val estLeftX = (anchor.x - estWidthPx / 2f).coerceIn(
            edgePaddingPx,
            (containerWidthPx - estWidthPx - edgePaddingPx).coerceAtLeast(edgePaddingPx),
        )
        val pivotX = ((anchor.x - estLeftX) / estWidthPx).coerceIn(0.15f, 0.85f)
        val transformOrigin = TransformOrigin(pivotX, if (expandUpward) 1f else 0f)

        if (visible) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .clickable(
                        interactionSource = remember { MutableInteractionSource() },
                        indication = null,
                        onClick = onDismiss,
                    ),
            )
        }

        Layout(
            modifier = Modifier.fillMaxSize(),
            content = {
                AnimatedVisibility(
                    visible = visible && message != null && anchorInStage != null,
                    enter = scaleIn(
                        initialScale = 0.62f,
                        transformOrigin = transformOrigin,
                        animationSpec = tween(durationMillis = 260, easing = FloatingMenuEnterCurve),
                    ) + slideInVertically(
                        animationSpec = tween(durationMillis = 260, easing = FloatingMenuEnterCurve),
                    ) { if (expandUpward) (it * 0.24f).roundToInt() else -(it * 0.24f).roundToInt() } +
                        fadeIn(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)),
                    exit = scaleOut(
                        targetScale = 0.72f,
                        transformOrigin = transformOrigin,
                        animationSpec = tween(durationMillis = 180, easing = FloatingMenuExitCurve),
                    ) + slideOutVertically(
                        animationSpec = tween(durationMillis = 180, easing = FloatingMenuExitCurve),
                    ) { if (expandUpward) (it * 0.18f).roundToInt() else -(it * 0.18f).roundToInt() } +
                        fadeOut(animationSpec = tween(durationMillis = 140, easing = FloatingMenuExitCurve)),
                ) {
                    val target = message ?: return@AnimatedVisibility
                    val userReaction = target.reactions.firstOrNull { it.authorType == "user" }
                    val horizontalAlign = if (target.role == "user") Alignment.End else Alignment.Start

                    val emojiCard: (@Composable () -> Unit)? = if (target.role != "user") {
                        {
                            WhitzFloatingMenuCard {
                                Row(
                                    modifier = Modifier.padding(horizontal = 8.dp, vertical = 6.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                                ) {
                                    USER_REACTION_OPTIONS.forEach { opt ->
                                        val active = userReaction?.reaction == opt.key
                                        val activeBg = when {
                                            !active -> Color.Transparent
                                            opt.key == "dislike" -> colors.dangerWeak
                                            else -> MaterialTheme.colorScheme.primary.copy(alpha = 0.16f)
                                        }
                                        Box(
                                            modifier = Modifier
                                                .size(36.dp)
                                                .clip(CircleShape)
                                                .background(activeBg)
                                                .clickable { onReact(target, opt.key) },
                                            contentAlignment = Alignment.Center,
                                        ) {
                                            Text(opt.emoji, fontSize = 18.sp)
                                        }
                                    }
                                }
                            }
                        }
                    } else null

                    val hasActionItems = if (target.role == "user") {
                        target.content.isNotBlank() || !streaming
                    } else {
                        target.content.isNotBlank() || (!streaming && !hasActiveUploads)
                    }

                    val actionCard: (@Composable () -> Unit)? = if (hasActionItems) {
                        {
                            WhitzFloatingMenuCard {
                                Column(
                                    modifier = Modifier
                                        .width(actionCardWidthDp)
                                        .padding(6.dp),
                                    verticalArrangement = Arrangement.spacedBy(4.dp),
                                ) {
                                    if (target.role == "user") {
                                        if (target.content.isNotBlank()) {
                                            WhitzFloatingMenuItem(
                                                icon = Icons.Default.ContentCopy,
                                                label = "复制",
                                                onClick = { onCopy(target.content) },
                                            )
                                            WhitzFloatingMenuItem(
                                                icon = Icons.Default.SelectAll,
                                                label = "选中文字",
                                                onClick = { onSelectText(target.id) },
                                            )
                                            WhitzFloatingMenuItem(
                                                icon = Icons.AutoMirrored.Filled.ArrowForward,
                                                label = "局部引用",
                                                onClick = { onQuote(target) },
                                            )
                                        }
                                        if (!isMainChat && target.status == "completed" && !streaming && !hasActiveUploads) {
                                            WhitzFloatingMenuItem(
                                                icon = Icons.Default.Add,
                                                label = "从此处分支",
                                                onClick = { onFork(target.id) },
                                            )
                                        }
                                        if (!streaming) {
                                            WhitzFloatingMenuItem(
                                                icon = Icons.Default.Edit,
                                                label = "编辑后发送",
                                                onClick = { onEdit(target) },
                                            )
                                        }
                                    } else {
                                        if (target.content.isNotBlank()) {
                                            WhitzFloatingMenuItem(
                                                icon = Icons.Default.ContentCopy,
                                                label = "复制",
                                                onClick = { onCopy(target.content) },
                                            )
                                            WhitzFloatingMenuItem(
                                                icon = Icons.Default.SelectAll,
                                                label = "选中文字",
                                                onClick = { onSelectText(target.id) },
                                            )
                                            WhitzFloatingMenuItem(
                                                icon = Icons.AutoMirrored.Filled.ArrowForward,
                                                label = "局部引用",
                                                onClick = { onQuote(target) },
                                            )
                                        }
                                        if (!isMainChat && target.status == "completed" && !streaming && !hasActiveUploads) {
                                            WhitzFloatingMenuItem(
                                                icon = Icons.Default.Add,
                                                label = "从此处分支",
                                                onClick = { onFork(target.id) },
                                            )
                                        }
                                        if (!streaming && !hasActiveUploads) {
                                            WhitzFloatingMenuItem(
                                                icon = Icons.Default.Refresh,
                                                label = "重新生成",
                                                onClick = { onRegenerate(target.id) },
                                            )
                                        }
                                    }
                                }
                            }
                        }
                    } else null

                    Column(
                        horizontalAlignment = horizontalAlign,
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        if (expandUpward) {
                            actionCard?.invoke()
                            emojiCard?.invoke()
                        } else {
                            emojiCard?.invoke()
                            actionCard?.invoke()
                        }
                    }
                }
            },
        ) { measurables, constraints ->
            val placeables = measurables.map { it.measure(constraints.copy(minWidth = 0, minHeight = 0)) }
            val padPx = edgePaddingPx.roundToInt()
            val topPadPx = topSafePx.roundToInt()
            val bottomPadPx = bottomSafePx.roundToInt()
            val gapPx = verticalGapPx.roundToInt()
            layout(constraints.maxWidth, constraints.maxHeight) {
                if (anchorInStage != null) {
                    placeables.forEach { placeable ->
                        val x = (anchorInStage.x - placeable.width / 2f).roundToInt().coerceIn(
                            padPx,
                            (constraints.maxWidth - placeable.width - padPx).coerceAtLeast(padPx),
                        )
                        val y = if (expandUpward) {
                            (anchorInStage.y - gapPx - placeable.height).roundToInt().coerceAtLeast(topPadPx)
                        } else {
                            (anchorInStage.y + gapPx).roundToInt().coerceIn(
                                topPadPx,
                                (constraints.maxHeight - placeable.height - bottomPadPx).coerceAtLeast(topPadPx),
                            )
                        }
                        placeable.place(x, y)
                    }
                }
            }
        }
    }
}

@Composable
private fun ComposerPureImageChip(
    file: ConversationFile,
    onOpen: () -> Unit,
    onRemove: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val model = file.thumbUrl ?: file.previewUrl
    Box(
        modifier = Modifier
            .size(48.dp)
            .clip(RoundedCornerShape(10.dp))
            .background(colors.canvas)
            .border(0.5.dp, colors.line, RoundedCornerShape(10.dp))
            .clickable(onClick = onOpen),
        contentAlignment = Alignment.Center,
    ) {
        if (!model.isNullOrBlank()) {
            AsyncImage(
                model = model,
                contentDescription = file.filename,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        } else {
            Icon(
                Icons.Default.Image,
                contentDescription = file.filename,
                tint = colors.fgFaint,
                modifier = Modifier.size(18.dp),
            )
        }
        Box(
            modifier = Modifier
                .align(Alignment.TopEnd)
                .padding(2.dp)
                .size(16.dp)
                .clip(CircleShape)
                .background(colors.canvas.copy(alpha = 0.8f))
                .clickable(onClick = onRemove),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                Icons.Default.Close,
                contentDescription = "移除图片",
                tint = colors.fg,
                modifier = Modifier.size(10.dp),
            )
        }
    }
}

private enum class PlusSheetPage {
    Main,
    Files,
    Skills,
    Models,
}

@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
private fun ComposerPlusBottomSheet(
    selectedSkillCount: Int,
    selectedModel: PublicModelItem?,
    skills: List<SkillItem>,
    selectedSkillNames: List<String>,
    models: List<PublicModelItem>,
    selectedModelId: String?,
    currentTier: String,
    modelsLoading: Boolean,
    onDismiss: () -> Unit,
    onUploadLocalFile: () -> Unit,
    onCreateWorkspaceFile: () -> Unit,
    onPickFromLibrary: () -> Unit,
    onToggleSkill: (String) -> Unit,
    onClearSkills: () -> Unit,
    onOpenSkillManage: () -> Unit,
    onRequestModels: () -> Unit,
    onSelectModel: (String?) -> Unit,
    onOpenMembership: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val sheetState = rememberFloatingBottomSheetState(skipPartiallyExpanded = false)
    var currentPage by remember { mutableStateOf(PlusSheetPage.Main) }
    var skillSearchQuery by remember { mutableStateOf("") }
    var upgradeHint by remember { mutableStateOf<String?>(null) }
    val subPageBackProgress = remember { Animatable(0f) }
    var subPageSwipeEdge by remember { mutableIntStateOf(BackEventCompat.EDGE_LEFT) }
    var committedViaPredictiveBack by remember { mutableStateOf(false) }

    LaunchedEffect(currentPage) {
        if (currentPage != PlusSheetPage.Main) {
            subPageBackProgress.snapTo(0f)
            committedViaPredictiveBack = false
        }
    }

    FloatingBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        containerColor = colors.canvas,
        contentColor = colors.fg,
    ) {
        PredictiveBackHandler(enabled = currentPage != PlusSheetPage.Main) { progressFlow ->
            try {
                progressFlow.collect { backEvent ->
                    subPageSwipeEdge = backEvent.swipeEdge
                    subPageBackProgress.snapTo(backEvent.progress.coerceIn(0f, 1f))
                }
                committedViaPredictiveBack = true
                currentPage = PlusSheetPage.Main
            } catch (_: CancellationException) {
                subPageBackProgress.animateTo(0f, AppMotion.springSnappy)
            }
        }

        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = handleTopInset, start = 16.dp, end = 16.dp),
        ) {
            AnimatedContent(
                targetState = currentPage,
                transitionSpec = {
                    val forward = targetState.ordinal > initialState.ordinal
                    val swipeDir = if (subPageSwipeEdge == BackEventCompat.EDGE_LEFT) 1 else -1
                    val contentTransform = when {
                        committedViaPredictiveBack && !forward -> {
                            (slideInHorizontally(
                                animationSpec = tween(durationMillis = 220, easing = AppMotion.EmphasizedDecelerate),
                            ) { (-swipeDir * it * 0.14f).roundToInt() } +
                                fadeIn(tween(durationMillis = 180, easing = AppMotion.EmphasizedDecelerate)))
                                .togetherWith(
                                    slideOutHorizontally(
                                        animationSpec = tween(durationMillis = 180, easing = AppMotion.EmphasizedAccelerate),
                                    ) { (swipeDir * it * 0.16f).roundToInt() } +
                                        fadeOut(tween(durationMillis = 160, easing = AppMotion.EmphasizedAccelerate)),
                                )
                        }
                        forward -> {
                            (slideInHorizontally(
                                animationSpec = tween(durationMillis = 180, easing = AppMotion.EmphasizedDecelerate),
                            ) { (it * 0.18f).roundToInt() } +
                                fadeIn(tween(durationMillis = 150)))
                                .togetherWith(
                                    slideOutHorizontally(
                                        animationSpec = tween(durationMillis = 120, easing = AppMotion.EmphasizedAccelerate),
                                    ) { -(it * 0.12f).roundToInt() } +
                                        fadeOut(tween(durationMillis = 100)),
                                )
                        }
                        else -> {
                            (slideInHorizontally(
                                animationSpec = tween(durationMillis = 180, easing = AppMotion.EmphasizedDecelerate),
                            ) { -(it * 0.18f).roundToInt() } +
                                fadeIn(tween(durationMillis = 150)))
                                .togetherWith(
                                    slideOutHorizontally(
                                        animationSpec = tween(durationMillis = 120, easing = AppMotion.EmphasizedAccelerate),
                                    ) { (it * 0.12f).roundToInt() } +
                                        fadeOut(tween(durationMillis = 100)),
                                )
                        }
                    }
                    contentTransform using SizeTransform(clip = false) { _, _ ->
                        tween(durationMillis = 300, easing = AppMotion.EmphasizedDecelerate)
                    }
                },
                label = "plusSheetPage",
            ) { page ->
                Box(
                    modifier = Modifier.graphicsLayer {
                        val p = if (page != PlusSheetPage.Main) subPageBackProgress.value else 0f
                        val edgeDir = if (subPageSwipeEdge == BackEventCompat.EDGE_LEFT) 1f else -1f
                        translationX = edgeDir * 32.dp.toPx() * p
                        alpha = (1f - 0.45f * p).coerceIn(0f, 1f)
                    },
                ) {
                    when (page) {
                    PlusSheetPage.Main -> {
                        Column(
                            modifier = Modifier.padding(bottom = 16.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            PlusSheetMenuRow(
                                icon = {
                                    Icon(
                                        imageVector = Icons.Default.AttachFile,
                                        contentDescription = null,
                                        tint = colors.fg,
                                        modifier = Modifier.size(20.dp),
                                    )
                                },
                                title = "文件上传",
                                subtitle = "上传本地文件、新建或从资料库引用",
                                shape = sheetMetrics.concentricCardShape(FloatingSheetSectionPosition.Top),
                                onClick = { currentPage = PlusSheetPage.Files },
                            )
                            PlusSheetMenuRow(
                                icon = {
                                    Icon(
                                        imageVector = Icons.Default.AutoAwesome,
                                        contentDescription = null,
                                        tint = if (selectedSkillCount > 0) MaterialTheme.colorScheme.primary else colors.fg,
                                        modifier = Modifier.size(20.dp),
                                    )
                                },
                                title = if (selectedSkillCount > 0) "技能 ($selectedSkillCount)" else "技能",
                                subtitle = if (selectedSkillCount > 0) "已附加 $selectedSkillCount 个本轮技能" else "为本轮对话附加启用技能",
                                highlighted = selectedSkillCount > 0,
                                shape = sheetMetrics.concentricCardShape(FloatingSheetSectionPosition.Middle),
                                onClick = { currentPage = PlusSheetPage.Skills },
                            )
                            PlusSheetMenuRow(
                                icon = {
                                    if (selectedModel != null) {
                                        ModelProviderIcon(
                                            iconName = selectedModel.icon,
                                            fallbackText = selectedModel.providerName.ifBlank { selectedModel.displayName },
                                            size = 20.dp,
                                        )
                                    } else {
                                        Icon(
                                            imageVector = Icons.Default.AutoAwesome,
                                            contentDescription = null,
                                            tint = MaterialTheme.colorScheme.primary,
                                            modifier = Modifier.size(20.dp),
                                        )
                                    }
                                },
                                title = if (selectedModel != null) "模型：${selectedModel.displayName}" else "模型：Auto",
                                subtitle = selectedModel?.providerName?.takeIf { it.isNotBlank() } ?: "在当前可用模型内自动选择",
                                highlighted = selectedModel != null,
                                shape = sheetMetrics.concentricCardShape(FloatingSheetSectionPosition.Bottom),
                                onClick = {
                                    if (models.isEmpty() && !modelsLoading) {
                                        onRequestModels()
                                    }
                                    currentPage = PlusSheetPage.Models
                                },
                            )
                        }
                    }

                    PlusSheetPage.Files -> {
                        Column(
                            modifier = Modifier.padding(bottom = 16.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            PlusSheetSubPageHeader(
                                title = "文件上传",
                                onBack = { currentPage = PlusSheetPage.Main },
                            )
                            PlusSheetMenuRow(
                                icon = {
                                    Icon(
                                        imageVector = Icons.Default.UploadFile,
                                        contentDescription = null,
                                        tint = colors.fg,
                                        modifier = Modifier.size(20.dp),
                                    )
                                },
                                title = "上传本地文件",
                                subtitle = "从设备选择文档、图片或其他文件",
                                showArrow = false,
                                shape = sheetMetrics.concentricCardShape(FloatingSheetSectionPosition.Top),
                                onClick = {
                                    dismiss()
                                    onUploadLocalFile()
                                },
                            )
                            PlusSheetMenuRow(
                                icon = {
                                    Icon(
                                        imageVector = Icons.AutoMirrored.Filled.NoteAdd,
                                        contentDescription = null,
                                        tint = colors.fg,
                                        modifier = Modifier.size(20.dp),
                                    )
                                },
                                title = "新建工作区文件",
                                subtitle = "创建文本或代码文件并附加到对话",
                                showArrow = false,
                                shape = sheetMetrics.concentricCardShape(FloatingSheetSectionPosition.Middle),
                                onClick = {
                                    dismiss()
                                    onCreateWorkspaceFile()
                                },
                            )
                            PlusSheetMenuRow(
                                icon = {
                                    Icon(
                                        imageVector = Icons.Default.FolderOpen,
                                        contentDescription = null,
                                        tint = colors.fg,
                                        modifier = Modifier.size(20.dp),
                                    )
                                },
                                title = "从资料库选择",
                                subtitle = "引用全局资料库中已有的文件",
                                showArrow = false,
                                shape = sheetMetrics.concentricCardShape(FloatingSheetSectionPosition.Bottom),
                                onClick = {
                                    dismiss()
                                    onPickFromLibrary()
                                },
                            )
                        }
                    }

                    PlusSheetPage.Skills -> {
                        val filteredSkills = remember(skills, skillSearchQuery) {
                            val q = skillSearchQuery.trim().lowercase()
                            if (q.isEmpty()) {
                                skills
                            } else {
                                skills.filter {
                                    it.name.lowercase().contains(q) ||
                                        (it.title?.lowercase()?.contains(q) == true) ||
                                        it.description.lowercase().contains(q)
                                }
                            }
                        }
                        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                            PlusSheetSubPageHeader(
                                title = "选择本轮附加技能",
                                onBack = { currentPage = PlusSheetPage.Main },
                                trailing = {
                                    Text(
                                        text = "${selectedSkillNames.size} / 10",
                                        fontSize = 12.sp,
                                        fontWeight = FontWeight.Medium,
                                        color = if (selectedSkillNames.size >= 10) colors.warning else colors.fgMuted,
                                    )
                                },
                            )
                            if (skills.isEmpty()) {
                                Text(
                                    text = "暂无可用技能，请在设置 -> 技能管理中启用或创建技能。",
                                    fontSize = 13.sp,
                                    color = colors.fgMuted,
                                    modifier = Modifier.padding(vertical = 8.dp),
                                )
                            } else {
                                WhitzTextField(
                                    value = skillSearchQuery,
                                    onValueChange = { skillSearchQuery = it },
                                    placeholder = "搜索已启用的技能…",
                                    leadingIcon = { Icon(Icons.Default.Search, contentDescription = null, tint = colors.fgMuted) },
                                    modifier = Modifier.fillMaxWidth(),
                                )
                                if (filteredSkills.isEmpty()) {
                                    Text(
                                        text = "没有匹配的技能",
                                        fontSize = 13.sp,
                                        color = colors.fgFaint,
                                        modifier = Modifier.padding(vertical = 12.dp),
                                    )
                                } else {
                                    LazyColumn(
                                        modifier = Modifier
                                            .fillMaxWidth()
                                            .weight(1f, fill = false),
                                        verticalArrangement = Arrangement.spacedBy(4.dp),
                                    ) {
                                        items(filteredSkills, key = { it.name }) { sk ->
                                            val checked = sk.name in selectedSkillNames
                                            val limitReached = !checked && selectedSkillNames.size >= 10
                                            val sourceLabel = when (sk.source?.lowercase()) {
                                                "builtin" -> "内置"
                                                "github" -> "GitHub"
                                                "ai", "agent" -> "AI"
                                                else -> "自定义"
                                            }
                                            Row(
                                                modifier = Modifier
                                                    .fillMaxWidth()
                                                    .clip(RoundedCornerShape(12.dp))
                                                    .clickable(enabled = !limitReached) { onToggleSkill(sk.name) }
                                                    .padding(vertical = 6.dp, horizontal = 4.dp),
                                                verticalAlignment = Alignment.CenterVertically,
                                            ) {
                                                Checkbox(
                                                    checked = checked,
                                                    enabled = !limitReached,
                                                    onCheckedChange = { if (!limitReached) onToggleSkill(sk.name) },
                                                )
                                                Column(modifier = Modifier.weight(1f)) {
                                                    Row(
                                                        verticalAlignment = Alignment.CenterVertically,
                                                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                                                    ) {
                                                        Text(
                                                            text = sk.title ?: sk.name,
                                                            fontWeight = FontWeight.Medium,
                                                            fontSize = 14.sp,
                                                            color = if (limitReached) colors.fgFaint else colors.fg,
                                                            maxLines = 1,
                                                            overflow = TextOverflow.Ellipsis,
                                                            modifier = Modifier.weight(1f, fill = false),
                                                        )
                                                        Surface(
                                                            shape = RoundedCornerShape(999.dp),
                                                            color = colors.surface,
                                                        ) {
                                                            Text(
                                                                text = sourceLabel,
                                                                fontSize = 10.sp,
                                                                color = colors.fgMuted,
                                                                modifier = Modifier.padding(horizontal = 6.dp, vertical = 1.dp),
                                                            )
                                                        }
                                                    }
                                                    if (sk.description.isNotBlank()) {
                                                        Text(
                                                            text = sk.description,
                                                            fontSize = 12.sp,
                                                            color = colors.fgMuted,
                                                            maxLines = 2,
                                                            overflow = TextOverflow.Ellipsis,
                                                        )
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(bottom = 16.dp),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                TextButton(
                                    onClick = {
                                        dismiss()
                                        onOpenSkillManage()
                                    },
                                    contentPadding = PaddingValues(horizontal = 4.dp),
                                ) {
                                    Text("管理 / GitHub 安装", fontSize = 12.sp)
                                }
                                Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                                    if (selectedSkillNames.isNotEmpty()) {
                                        TextButton(onClick = onClearSkills, contentPadding = PaddingValues(horizontal = 6.dp)) {
                                            Text("清空", fontSize = 12.sp, color = colors.danger)
                                        }
                                    }
                                    Button(
                                        onClick = { currentPage = PlusSheetPage.Main },
                                        shapes = ButtonDefaults.shapesFor(36.dp),
                                    ) {
                                        Text("完成")
                                    }
                                }
                            }
                        }
                    }

                    PlusSheetPage.Models -> {
                        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                            PlusSheetSubPageHeader(
                                title = "切换对话模型",
                                onBack = { currentPage = PlusSheetPage.Main },
                                trailing = {
                                    Surface(
                                        shape = RoundedCornerShape(999.dp),
                                        color = colors.surface,
                                    ) {
                                        Text(
                                            text = currentTier.uppercase(),
                                            fontSize = 11.sp,
                                            fontWeight = FontWeight.Medium,
                                            color = colors.fgMuted,
                                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp),
                                        )
                                    }
                                },
                            )
                            upgradeHint?.let { hint ->
                                Surface(
                                    shape = RoundedCornerShape(12.dp),
                                    color = colors.warningWeak,
                                    modifier = Modifier.fillMaxWidth(),
                                ) {
                                    Row(
                                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
                                        verticalAlignment = Alignment.CenterVertically,
                                    ) {
                                        Text(
                                            text = hint,
                                            fontSize = 12.sp,
                                            color = colors.fg,
                                            modifier = Modifier.weight(1f),
                                        )
                                        TextButton(
                                            onClick = {
                                                dismiss()
                                                onOpenMembership()
                                            },
                                        ) {
                                            Text("升级会员", fontSize = 12.sp)
                                        }
                                    }
                                }
                            }
                            if (modelsLoading && models.isEmpty()) {
                                Box(
                                    modifier = Modifier.fillMaxWidth().padding(24.dp),
                                    contentAlignment = Alignment.Center,
                                ) {
                                    WhitzLoadingIndicator(size = 24.dp)
                                }
                            } else {
                                LazyColumn(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .weight(1f, fill = false),
                                    contentPadding = PaddingValues(bottom = 18.dp),
                                    verticalArrangement = Arrangement.spacedBy(2.dp),
                                ) {
                                    item(key = "__auto__") {
                                        val selected = selectedModelId == null
                                        Surface(
                                            shape = RoundedCornerShape(14.dp),
                                            color = if (selected) colors.hover else Color.Transparent,
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .clip(RoundedCornerShape(14.dp))
                                                .clickable {
                                                    upgradeHint = null
                                                    onSelectModel(null)
                                                    currentPage = PlusSheetPage.Main
                                                },
                                        ) {
                                            Row(
                                                modifier = Modifier
                                                    .fillMaxWidth()
                                                    .padding(horizontal = 12.dp, vertical = 11.dp),
                                                verticalAlignment = Alignment.CenterVertically,
                                                horizontalArrangement = Arrangement.spacedBy(10.dp),
                                            ) {
                                                Box(
                                                    modifier = Modifier.size(18.dp),
                                                    contentAlignment = Alignment.Center,
                                                ) {
                                                    if (selected) {
                                                        Icon(
                                                            imageVector = Icons.Default.Check,
                                                            contentDescription = null,
                                                            tint = colors.fg,
                                                            modifier = Modifier.size(17.dp),
                                                        )
                                                    }
                                                }
                                                Text(
                                                    text = "Auto 自动",
                                                    fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
                                                    fontSize = 14.5.sp,
                                                    color = colors.fg,
                                                    modifier = Modifier.weight(1f),
                                                )
                                            }
                                        }
                                    }
                                    items(models, key = { it.id }) { m ->
                                        val selected = selectedModelId == m.id
                                        val multText = "${((m.creditMultiplier * 100).toInt() / 100.0).let { if (it % 1.0 == 0.0) it.toInt().toString() else it.toString() }}x"
                                        Surface(
                                            shape = RoundedCornerShape(14.dp),
                                            color = if (selected) colors.hover else Color.Transparent,
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .clip(RoundedCornerShape(14.dp))
                                                .clickable {
                                                    if (m.accessible) {
                                                        upgradeHint = null
                                                        onSelectModel(m.id)
                                                        currentPage = PlusSheetPage.Main
                                                    } else {
                                                        upgradeHint = m.lockedReason ?: "「${m.displayName}」需要 ${m.minTier.uppercase()} 及以上会员"
                                                    }
                                                },
                                        ) {
                                            Row(
                                                modifier = Modifier
                                                    .fillMaxWidth()
                                                    .padding(horizontal = 12.dp, vertical = 11.dp),
                                                verticalAlignment = Alignment.CenterVertically,
                                                horizontalArrangement = Arrangement.spacedBy(10.dp),
                                            ) {
                                                Box(
                                                    modifier = Modifier.size(18.dp),
                                                    contentAlignment = Alignment.Center,
                                                ) {
                                                    if (selected) {
                                                        Icon(
                                                            imageVector = Icons.Default.Check,
                                                            contentDescription = null,
                                                            tint = colors.fg,
                                                            modifier = Modifier.size(17.dp),
                                                        )
                                                    }
                                                }
                                                ModelProviderIcon(
                                                    iconName = m.icon,
                                                    fallbackText = m.providerName.ifBlank { m.displayName },
                                                    size = 20.dp,
                                                )
                                                Text(
                                                    text = m.displayName,
                                                    fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
                                                    fontSize = 14.5.sp,
                                                    color = if (m.accessible) colors.fg else colors.fgMuted,
                                                    maxLines = 1,
                                                    overflow = TextOverflow.Ellipsis,
                                                    modifier = Modifier.weight(1f),
                                                )
                                                if (!m.accessible) {
                                                    Surface(
                                                        shape = RoundedCornerShape(7.dp),
                                                        color = colors.dangerWeak,
                                                    ) {
                                                        Text(
                                                            text = m.minTier.uppercase(),
                                                            fontSize = 11.sp,
                                                            fontWeight = FontWeight.Medium,
                                                            color = colors.danger,
                                                            modifier = Modifier.padding(horizontal = 7.dp, vertical = 2.dp),
                                                        )
                                                    }
                                                }
                                                Surface(
                                                    shape = RoundedCornerShape(7.dp),
                                                    color = if (selected) colors.active else colors.surface,
                                                ) {
                                                    Text(
                                                        text = multText,
                                                        fontSize = 11.5.sp,
                                                        fontWeight = FontWeight.Medium,
                                                        color = colors.fgMuted,
                                                        modifier = Modifier.padding(horizontal = 7.dp, vertical = 2.dp),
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
        }
    }
}

@Composable
private fun PlusSheetSubPageHeader(
    title: String,
    onBack: () -> Unit,
    trailing: (@Composable () -> Unit)? = null,
) {
    val colors = LocalWhitzColors.current
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        IconButton(
            onClick = onBack,
            modifier = Modifier.size(36.dp),
        ) {
            Icon(
                imageVector = Icons.AutoMirrored.Filled.ArrowBack,
                contentDescription = "返回",
                tint = colors.fg,
                modifier = Modifier.size(20.dp),
            )
        }
        Text(
            text = title,
            fontSize = 16.sp,
            fontWeight = FontWeight.SemiBold,
            color = colors.fg,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f),
        )
        trailing?.invoke()
    }
}

@Composable
private fun PlusSheetMenuRow(
    icon: @Composable () -> Unit,
    title: String,
    subtitle: String? = null,
    highlighted: Boolean = false,
    showArrow: Boolean = true,
    shape: RoundedCornerShape,
    onClick: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    Surface(
        shape = shape,
        color = if (highlighted) colors.active else colors.surface,
        border = BorderStroke(0.5.dp, if (highlighted) MaterialTheme.colorScheme.primary.copy(alpha = 0.35f) else colors.line),
        modifier = Modifier
            .fillMaxWidth()
            .clip(shape)
            .pressClickable(onClick = onClick),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 13.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Box(
                modifier = Modifier.size(24.dp),
                contentAlignment = Alignment.Center,
            ) {
                icon()
            }
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = title,
                    fontSize = 15.sp,
                    fontWeight = FontWeight.Medium,
                    color = colors.fg,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                if (!subtitle.isNullOrBlank()) {
                    Text(
                        text = subtitle,
                        fontSize = 12.sp,
                        color = colors.fgMuted,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
            if (showArrow) {
                Icon(
                    imageVector = Icons.AutoMirrored.Filled.KeyboardArrowRight,
                    contentDescription = null,
                    tint = colors.fgFaint,
                    modifier = Modifier.size(18.dp),
                )
            }
        }
    }
}

@Composable
private fun ComposerSendOrStopButton(
    streaming: Boolean,
    stopping: Boolean,
    sending: Boolean,
    queued: Boolean,
    uploading: Boolean,
    canSend: Boolean,
    onStop: () -> Unit,
    onSend: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    if (streaming) {
        IconButton(
            onClick = onStop,
            enabled = !stopping,
            modifier = Modifier
                .size(36.dp)
                .clip(CircleShape)
                .background(colors.canvas),
        ) {
            if (stopping) {
                WhitzLoadingIndicator(size = 16.dp, color = colors.fgMuted)
            } else {
                Icon(
                    Icons.Default.Stop,
                    contentDescription = "停止生成",
                    tint = colors.fg,
                    modifier = Modifier.size(18.dp),
                )
            }
        }
    } else {
        IconButton(
            onClick = onSend,
            enabled = canSend,
            modifier = Modifier
                .size(36.dp)
                .clip(CircleShape)
                .background(if (canSend) MaterialTheme.colorScheme.primary else colors.hover),
        ) {
            if (sending || queued || (uploading && canSend)) {
                WhitzLoadingIndicator(
                    size = 16.dp,
                    color = if (canSend) MaterialTheme.colorScheme.onPrimary else colors.fgFaint,
                )
            } else {
                Icon(
                    Icons.AutoMirrored.Filled.ArrowForward,
                    contentDescription = "发送",
                    tint = if (canSend) MaterialTheme.colorScheme.onPrimary else colors.fgFaint,
                    modifier = Modifier.size(18.dp),
                )
            }
        }
    }
}

