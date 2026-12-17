package com.glassous.whitz.feature.chat

import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibilityScope
import androidx.compose.animation.ExperimentalSharedTransitionApi
import androidx.compose.animation.SharedTransitionScope
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.Orientation
import androidx.compose.foundation.gestures.draggable
import androidx.compose.foundation.gestures.rememberDraggableState
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.graphics.BlurEffect
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.TileMode
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.lerp
import androidx.compose.ui.unit.sp
import coil3.compose.AsyncImage
import com.glassous.whitz.core.model.CitationItem
import com.glassous.whitz.core.model.ConversationFile
import com.glassous.whitz.core.model.UploadTask
import com.glassous.whitz.ui.theme.LocalWhitzColors
import com.glassous.whitz.ui.theme.SecondaryPageSurface
import com.glassous.whitz.ui.theme.WhitzCollapsibleTopBarLayout
import com.glassous.whitz.ui.theme.WhitzConnectedRadioGroup
import com.glassous.whitz.ui.theme.WhitzLogoMark
import com.glassous.whitz.ui.theme.WhitzOneHandedBackDock
import com.glassous.whitz.ui.theme.WhitzTopBarBackButton
import kotlin.math.roundToInt

@OptIn(ExperimentalSharedTransitionApi::class)
@Composable
internal fun MainChatTaskPanelOverlay(
    motion: TaskPanelMotion,
    sharedTransitionScope: SharedTransitionScope,
    animatedVisibilityScope: AnimatedVisibilityScope,
    assistantName: String,
    avatarUrl: String?,
    resolvedTurn: ResolvedTurnDetails,
    files: List<ConversationFile>,
    deletingFileId: String?,
    downloadingFileId: String? = null,
    uploads: List<UploadTask> = emptyList(),
    onCancelUpload: ((String) -> Unit)? = null,
    onRetryUpload: ((String) -> Unit)? = null,
    onDismissUpload: ((String) -> Unit)? = null,
    mainFileScope: String,
    onMainFileScopeChange: (String) -> Unit,
    onOpenFile: (ConversationFile) -> Unit,
    onDownloadFile: ((ConversationFile) -> Unit)? = null,
    onOpenCitation: (CitationItem) -> Unit = {},
    onOpenLightbox: (ConversationFile, List<ConversationFile>) -> Unit,
    onInsertFile: (ConversationFile) -> Unit,
    onLocateMessage: (ConversationFile) -> Unit,
    onRenameFile: (ConversationFile) -> Unit,
    onCreateFile: () -> Unit,
    onOpenLibraryPicker: () -> Unit,
    onUploadFiles: () -> Unit,
    onDeleteFile: (String) -> Unit,
    onEditAssistantAvatar: (() -> Unit)? = null,
    onEditAssistantName: (() -> Unit)? = null,
    fileError: String?,
    navBottom: Dp,
    onDismiss: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    var mainTab by rememberSaveable { mutableIntStateOf(0) }
    val avatarSharedModifier = with(sharedTransitionScope) {
        Modifier.sharedElement(
            sharedContentState = rememberSharedContentState(key = SHARED_KEY_ASSISTANT_AVATAR),
            animatedVisibilityScope = animatedVisibilityScope,
            boundsTransform = MainAssistantBoundsTransform,
            zIndexInOverlay = 2f,
        )
    }
    val nameSharedModifier = with(sharedTransitionScope) {
        Modifier.sharedBounds(
            sharedContentState = rememberSharedContentState(key = SHARED_KEY_ASSISTANT_NAME),
            animatedVisibilityScope = animatedVisibilityScope,
            boundsTransform = MainAssistantBoundsTransform,
            resizeMode = SharedTransitionScope.ResizeMode.scaleToBounds(),
            zIndexInOverlay = 2f,
        )
    }
    val pinned = motion.pinned
    val expanded = 1f - motion.collapse
    val headerHeight = 56.dp + TaskHeaderRange * expanded
    val fadeHeight = 64.dp * expanded
    val fadePx = with(LocalDensity.current) { fadeHeight.toPx() }
    val cardBackground = remember(fadePx, colors.canvas) {
        Brush.verticalGradient(
            0f to colors.canvas.copy(alpha = 0f),
            0.2f to colors.canvas.copy(alpha = 0.08f),
            0.5f to colors.canvas.copy(alpha = 0.50f),
            0.8f to colors.canvas.copy(alpha = 0.92f),
            1f to colors.canvas,
            endY = fadePx.coerceAtLeast(1f),
        )
    }
    val bodyDrag = rememberDraggableState { delta -> motion.drag(delta) }
    val headerDrag = rememberDraggableState { delta -> motion.drag(delta, fromBody = false) }
    // 与次级页使用同一个窗口变换。贴顶前窗口透明，只有下半部分滑出。
    with(animatedVisibilityScope) {
        SecondaryPageSurface(
            floating = !pinned,
            predictiveProgress = { motion.back.value.coerceIn(0f, 1f) * motion.amount },
            predictiveSwipeEdge = motion.edge,
            predictiveTouchYOffsetPx = { motion.touchY * motion.amount },
            modifier = Modifier.graphicsLayer {
                if (pinned) {
                    alpha = motion.amount
                    scaleX = 0.90f + 0.10f * motion.amount
                    scaleY = scaleX
                }
            },
        ) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .drawBehind { drawRect(colors.canvas, alpha = motion.collapse * motion.amount) }
                    .nestedScroll(motion),
            ) {
                Column(
                    Modifier.fillMaxSize().draggable(
                        state = bodyDrag,
                        orientation = Orientation.Vertical,
                        enabled = motion.dragEnabled,
                        onDragStopped = { motion.settle(it) },
                    ),
                ) {
                    // 让渐变延伸到昵称背后，保留原先的头像、昵称和首行位置。
                    Spacer(Modifier.statusBarsPadding().height(headerHeight - fadeHeight))
                    Box(
                        modifier = Modifier
                            .weight(1f)
                            .fillMaxWidth()
                            .graphicsLayer {
                                if (!pinned) {
                                    val remaining = 1f - motion.amount
                                    translationY = size.height * remaining
                                    alpha = motion.amount
                                    val radius = 4.dp.toPx() * remaining
                                    renderEffect = if (radius > 0.5f) {
                                        BlurEffect(radius, radius, TileMode.Decal)
                                    } else null
                                }
                            }
                            // 渐变和卡片共用位移、透明度与模糊，入场和返回时不会在头像下方留下横带。
                            .background(cardBackground)
                            .padding(top = fadeHeight),
                        contentAlignment = Alignment.TopCenter,
                    ) {
                        Column(Modifier.widthIn(max = 840.dp).fillMaxSize()) {
                            WhitzConnectedRadioGroup(
                                options = listOf(0 to "执行步骤", 1 to "工作区文件 (${files.size})"),
                                selected = mainTab,
                                onSelect = { mainTab = it },
                                modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                            )
                            if (!fileError.isNullOrBlank()) {
                                Box(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .background(colors.dangerWeak)
                                        .padding(horizontal = 16.dp, vertical = 10.dp),
                                ) {
                                    Text(fileError, color = colors.danger, fontSize = 13.sp)
                                }
                            }
                            if (mainTab == 0) {
                                TaskStepsPane(
                                    plan = resolvedTurn.plan,
                                    reasoning = resolvedTurn.reasoning,
                                    citations = resolvedTurn.citations,
                                    onOpenCitation = onOpenCitation,
                                    streaming = resolvedTurn.isLive,
                                    runningTool = resolvedTurn.runningTool,
                                    turnKey = resolvedTurn.turnId ?: "",
                                    bottomPadding = navBottom + 24.dp,
                                    modifier = Modifier
                                        .weight(1f)
                                        .fillMaxWidth(),
                                )
                            } else {
                                TaskFilesPane(
                                    files = files,
                                    deletingFileId = deletingFileId,
                                    downloadingFileId = downloadingFileId,
                                    uploads = uploads,
                                    onCancelUpload = onCancelUpload,
                                    onRetryUpload = onRetryUpload,
                                    onDismissUpload = onDismissUpload,
                                    isMainChat = true,
                                    mainFileScope = mainFileScope,
                                    onMainScopeChange = onMainFileScopeChange,
                                    groupedByConversation = mainFileScope == "all",
                                    onOpenFile = onOpenFile,
                                    onDownloadFile = onDownloadFile,
                                    onOpenLightbox = onOpenLightbox,
                                    onInsertFile = onInsertFile,
                                    onLocateMessage = onLocateMessage,
                                    onRenameFile = onRenameFile,
                                    onCreateFile = onCreateFile,
                                    onOpenLibraryPicker = onOpenLibraryPicker,
                                    onUploadFiles = onUploadFiles,
                                    onDeleteFile = onDeleteFile,
                                    bottomPadding = navBottom + 24.dp,
                                    modifier = Modifier
                                        .weight(1f)
                                        .fillMaxWidth(),
                                )
                            }
                        }
                    }
                }
                TaskPanelHeader(
                    motion = motion,
                    modifier = Modifier.draggable(
                        state = headerDrag,
                        orientation = Orientation.Vertical,
                        enabled = motion.dragEnabled,
                        onDragStopped = { motion.settle(it) },
                    ),
                    height = headerHeight - 20.dp * expanded,
                    avatarModifier = avatarSharedModifier,
                    nameModifier = nameSharedModifier,
                    assistantName = assistantName,
                    avatarUrl = avatarUrl,
                    onEditAvatar = onEditAssistantAvatar,
                    onEditName = onEditAssistantName,
                    onDismiss = onDismiss,
                )
                WhitzOneHandedBackDock(onBack = onDismiss, modifier = Modifier.graphicsLayer { alpha = motion.amount })
            }
        }
    }
}

/** 只布局一次头像和昵称。由同一对共享元素从居中纵排连续过渡到紧凑标题栏。 */
@Composable
private fun TaskPanelHeader(
    motion: TaskPanelMotion,
    modifier: Modifier,
    height: Dp,
    avatarModifier: Modifier,
    nameModifier: Modifier,
    assistantName: String,
    avatarUrl: String?,
    onEditAvatar: (() -> Unit)?,
    onEditName: (() -> Unit)?,
    onDismiss: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val t = motion.collapse
    val avatarSize = lerp(96.dp, 36.dp, t)
    Box(
        modifier
            .fillMaxWidth()
            .clickable(
                enabled = !motion.pinned,
                interactionSource = remember { MutableInteractionSource() },
                indication = null,
                onClick = onDismiss,
            )
            .statusBarsPadding()
            .height(height),
    ) {
        Layout(
            modifier = Modifier.fillMaxSize(),
            content = {
                Box(
                    modifier = avatarModifier
                        .size(avatarSize)
                        .clip(CircleShape)
                        .background(colors.surface)
                        .border(1.dp, colors.line, CircleShape)
                        .then(if (onEditAvatar != null) Modifier.clickable(onClick = onEditAvatar) else Modifier),
                    contentAlignment = Alignment.Center,
                ) {
                    if (!avatarUrl.isNullOrBlank()) {
                        AsyncImage(
                            model = avatarUrl,
                            contentDescription = assistantName,
                            contentScale = ContentScale.Crop,
                            modifier = Modifier.fillMaxSize(),
                        )
                    } else {
                        WhitzLogoMark(modifier = Modifier.size(avatarSize / 2))
                    }
                }
                Text(
                    text = assistantName,
                    fontSize = lerp(22.sp, 18.sp, t),
                    fontWeight = FontWeight.SemiBold,
                    color = colors.fg,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = nameModifier
                        .widthIn(max = 260.dp)
                        .clip(RoundedCornerShape(8.dp))
                        .then(if (onEditName != null) Modifier.clickable(onClick = onEditName) else Modifier)
                        .padding(horizontal = 8.dp, vertical = 2.dp),
                )
            },
        ) { children, constraints ->
            val width = constraints.maxWidth
            val loose = constraints.copy(minWidth = 0, minHeight = 0)
            val avatar = children[0].measure(loose)
            val inset = lerp(32.dp, 120.dp, t)
            val name = children[1].measure(loose.copy(maxWidth = (width - inset.roundToPx()).coerceAtLeast(0)))
            layout(width, constraints.maxHeight) {
                // 先让头像向返回键右侧靠拢，再让昵称升到同行，避免中途重叠。
                val xProgress = 1f - (1f - t) * (1f - t) * (1f - t)
                fun x(childWidth: Int, end: Dp): Int {
                    val start = (width - childWidth) / 2f
                    return (start + (end.toPx() - start) * xProgress).roundToInt()
                }
                avatar.placeRelative(x(avatar.width, 60.dp), lerp(24.dp, 10.dp, t).roundToPx())
                val y = 132.dp.toPx() * (1f - t) + (28.dp.toPx() - name.height / 2f) * t
                val nameX = x(name.width, 98.dp).coerceAtMost(width - name.width)
                val nameY = (y + 44.dp.toPx() * t * (1f - t)).roundToInt()
                name.placeRelative(nameX, nameY.coerceAtMost(constraints.maxHeight - name.height))
            }
        }
        androidx.compose.animation.AnimatedVisibility(
            visible = motion.pinned,
            enter = fadeIn(tween(140)),
            exit = fadeOut(tween(90)),
            modifier = Modifier.align(Alignment.TopStart).padding(start = 12.dp, top = 8.dp),
        ) {
            WhitzTopBarBackButton(onClick = onDismiss, scrolled = false)
        }
    }
}

@OptIn(
    ExperimentalMaterial3Api::class,
    ExperimentalMaterial3ExpressiveApi::class,
)
@Composable
fun TaskDetailScreen(
    vm: ChatViewModel,
    initialTab: Int = 0,
    onBack: () -> Unit,
) {
    val colors = LocalWhitzColors.current
    val ui by vm.ui.collectAsState()
    var selectedTab by rememberSaveable(initialTab) {
        mutableIntStateOf(if (initialTab == 1) 1 else 0)
    }
    var showCreateFile by remember { mutableStateOf(false) }
    var showLibraryPicker by remember { mutableStateOf(false) }
    var renameTarget by remember { mutableStateOf<ConversationFile?>(null) }
    val navBottom = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
    val filePickerLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenMultipleDocuments()
    ) { uris ->
        if (uris.isNotEmpty()) vm.enqueuePickedUris(uris)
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
    val uriHandler = androidx.compose.ui.platform.LocalUriHandler.current

    BackHandler(enabled = ui.deliverablePreview != null) { vm.closeDeliverable() }
    BackHandler(enabled = ui.imageLightbox != null) { vm.closeImageLightbox() }
    BackHandler(enabled = ui.previewTarget != null) { vm.closeFilePreview() }

    WhitzCollapsibleTopBarLayout(
        title = if (selectedTab == 0) "执行步骤" else "对话文件",
        onBack = onBack,
        overlay = { WhitzOneHandedBackDock(onBack = onBack) },
    ) { topPadding ->
        Column(
            modifier = Modifier
                .widthIn(max = 840.dp)
                .fillMaxSize()
                .padding(top = topPadding),
        ) {
                val fileError = ui.fileError
                if (!fileError.isNullOrBlank()) {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(colors.dangerWeak)
                            .padding(horizontal = 16.dp, vertical = 10.dp),
                    ) {
                        Text(fileError, color = colors.danger, fontSize = 13.sp)
                    }
                }

                WhitzConnectedRadioGroup(
                    options = listOf(0 to "执行步骤", 1 to "对话文件 (${ui.files.size})"),
                    selected = selectedTab,
                    onSelect = { selectedTab = it },
                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                )

                AnimatedContent(
                    targetState = selectedTab,
                    transitionSpec = {
                        val forward = targetState >= initialState
                        val enter = slideInHorizontally(animationSpec = tween(240)) { width ->
                            if (forward) width / 8 else -(width / 8)
                        } + fadeIn(animationSpec = tween(180))
                        val exit = slideOutHorizontally(animationSpec = tween(200)) { width ->
                            if (forward) -(width / 12) else width / 12
                        } + fadeOut(animationSpec = tween(150))
                        enter togetherWith exit
                    },
                    label = "taskDetailTab",
                    modifier = Modifier.weight(1f).fillMaxWidth(),
                ) { tab ->
                    if (tab == 0) {
                        TaskStepsPane(
                            plan = resolvedTurn.plan,
                            reasoning = resolvedTurn.reasoning,
                            citations = resolvedTurn.citations,
                            onOpenCitation = { cite -> vm.openCitation(cite) },
                            streaming = resolvedTurn.isLive,
                            runningTool = resolvedTurn.runningTool,
                            turnKey = resolvedTurn.turnId ?: "",
                            bottomPadding = navBottom + 24.dp,
                            modifier = Modifier.fillMaxSize(),
                        )
                    } else {
                        TaskFilesPane(
                            files = ui.files,
                            deletingFileId = ui.deletingFileId,
                            downloadingFileId = ui.downloadingFileId,
                            uploads = ui.uploads,
                            onCancelUpload = { vm.cancelOrDismissUpload(it) },
                            onRetryUpload = { vm.retryUpload(it) },
                            onDismissUpload = { vm.cancelOrDismissUpload(it) },
                            isMainChat = ui.isMainChat,
                            mainFileScope = ui.mainFileScope,
                            onMainScopeChange = { vm.setMainFileScope(it) },
                            groupedByConversation = ui.isMainChat && ui.mainFileScope == "all",
                            onOpenFile = { vm.openFileSmart(it) },
                            onDownloadFile = { f -> vm.downloadFile(f) { url -> uriHandler.openUri(url) } },
                            onOpenLightbox = { img, pool -> vm.openImageLightbox(img, pool) },
                            onInsertFile = {
                                vm.requestInsertFileToInput(it)
                                onBack()
                            },
                            onLocateMessage = {
                                vm.locateFileMessage(it)
                                onBack()
                            },
                            onRenameFile = { renameTarget = it },
                            onCreateFile = { showCreateFile = true },
                            onOpenLibraryPicker = { showLibraryPicker = true },
                            onUploadFiles = { filePickerLauncher.launch(arrayOf("*/*")) },
                            onDeleteFile = { vm.deleteFile(it) },
                            bottomPadding = navBottom + 24.dp,
                            modifier = Modifier.fillMaxSize(),
                        )
                    }
                }
            }
        }

    if (showCreateFile) {
        CreateTextFileDialog(
            onDismiss = { showCreateFile = false },
            onCreate = { name, content -> vm.createTextFile(name, content, openAfter = true) },
        )
    }

    renameTarget?.let { target ->
        RenameFileDialog(
            file = target,
            onDismiss = { renameTarget = null },
            onConfirm = { newName -> vm.renameFile(target, newName) },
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
            onLocateMessage = { f ->
                vm.locateFileMessage(f)
                onBack()
            },
        )
    }

    ui.imageLightbox?.let { lb ->
        ImageLightboxDialog(
            state = lb,
            onDismiss = { vm.closeImageLightbox() },
            onLocateMessage = { f ->
                vm.locateFileMessage(f)
                onBack()
            },
            onResolveDownloadUrl = { f -> vm.getDownloadUrl(f) },
        )
    }

    ui.previewTarget?.let { target ->
        FilePreviewDialog(target = target, onDismiss = { vm.closeFilePreview() })
    }
}
