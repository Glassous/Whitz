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
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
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
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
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
import com.glassous.glescompose.glass.LiquidGlassSegmentedControl
import com.glassous.glescompose.glass.LocalPageContentBackdrop
import com.glassous.glescompose.glass.rememberSolidColorBackdrop
import com.glassous.glescompose.panel.ChatPanelMotion
import com.glassous.glescompose.panel.ChatPanelOverlay
import com.glassous.glescompose.topbar.CollapsibleTopBar
import com.glassous.whitz.core.model.CitationItem
import com.glassous.whitz.core.model.ConversationFile
import com.glassous.whitz.core.model.UploadTask
import com.glassous.whitz.ui.theme.LocalWhitzColors
import com.glassous.whitz.ui.theme.WhitzConnectedRadioGroup
import com.glassous.whitz.ui.theme.WhitzLogoMark
import com.glassous.whitz.ui.theme.WhitzOneHandedBackDock
import com.kyant.backdrop.Backdrop
import kotlinx.coroutines.launch
import kotlin.math.roundToInt

@OptIn(ExperimentalSharedTransitionApi::class)
@Composable
internal fun MainChatTaskPanelOverlay(
    motion: ChatPanelMotion,
    sharedTransitionScope: SharedTransitionScope,
    animatedVisibilityScope: AnimatedVisibilityScope,
    backgroundBackdrop: Backdrop?,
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
    val pagerState = rememberPagerState(initialPage = mainTab) { 2 }
    val scope = rememberCoroutineScope()
    LaunchedEffect(pagerState.currentPage) {
        mainTab = pagerState.currentPage
    }
    Box(Modifier.fillMaxSize()) {
        with(animatedVisibilityScope) {
            ChatPanelOverlay(
                motion = motion,
                sharedTransitionScope = sharedTransitionScope,
                title = assistantName,
                avatar = { avatarModifier ->
                    if (!avatarUrl.isNullOrBlank()) {
                        AsyncImage(
                            model = avatarUrl,
                            contentDescription = assistantName,
                            contentScale = ContentScale.Crop,
                            modifier = avatarModifier,
                        )
                    } else {
                        Box(
                            modifier = avatarModifier,
                            contentAlignment = Alignment.Center,
                        ) {
                            WhitzLogoMark(modifier = Modifier.size(30.dp))
                        }
                    }
                },
                onDismiss = onDismiss,
                backgroundBackdrop = backgroundBackdrop,
                onEditAvatar = onEditAssistantAvatar,
                onEditName = onEditAssistantName,
            ) {
                val panelBackdrop = rememberSolidColorBackdrop(colors.canvas)
                CompositionLocalProvider(LocalPageContentBackdrop provides panelBackdrop) {
                    Column(Modifier.fillMaxSize()) {
                        LiquidGlassSegmentedControl(
                            options = listOf(0 to "执行步骤", 1 to "工作区文件 (${files.size})"),
                            selected = mainTab,
                            onSelect = { page ->
                                scope.launch { pagerState.animateScrollToPage(page) }
                            },
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 16.dp, vertical = 8.dp),
                            itemDecoration = { Modifier.heightIn(min = 44.dp) },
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
                        HorizontalPager(
                            state = pagerState,
                            modifier = Modifier.weight(1f).fillMaxWidth(),
                            verticalAlignment = Alignment.Top,
                            beyondViewportPageCount = 1,
                        ) { page ->
                            if (page == 0) {
                                TaskStepsPane(
                                    plan = resolvedTurn.plan,
                                    reasoning = resolvedTurn.reasoning,
                                    citations = resolvedTurn.citations,
                                    onOpenCitation = onOpenCitation,
                                    streaming = resolvedTurn.isLive,
                                    runningTool = resolvedTurn.runningTool,
                                    turnKey = resolvedTurn.turnId ?: "",
                                    bottomPadding = navBottom + 24.dp,
                                    modifier = Modifier.fillMaxSize(),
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
                                    modifier = Modifier.fillMaxSize(),
                                )
                            }
                        }
                    }
                }
            }
        }
        WhitzOneHandedBackDock(
            onBack = onDismiss,
            modifier = Modifier
                .align(Alignment.BottomCenter)
                .graphicsLayer { alpha = motion.amount },
        )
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

    CollapsibleTopBar(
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
