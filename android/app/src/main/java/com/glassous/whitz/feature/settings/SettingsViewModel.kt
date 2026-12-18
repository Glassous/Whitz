package com.glassous.whitz.feature.settings

import android.net.Uri
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.glassous.whitz.AppContainer
import com.glassous.whitz.core.files.AvatarEncoder
import com.glassous.whitz.core.files.LibraryController
import com.glassous.whitz.core.model.CreditStatus
import com.glassous.whitz.core.model.GithubSkillPreviewResponse
import com.glassous.whitz.core.model.ImageModelItem
import com.glassous.whitz.core.model.McpProbeResult
import com.glassous.whitz.core.model.McpServerItem
import com.glassous.whitz.core.model.McpTemplateItem
import com.glassous.whitz.core.model.MemoryEntry
import com.glassous.whitz.core.model.MemoryOverview
import com.glassous.whitz.core.model.MemorySearchHit
import com.glassous.whitz.core.model.NotificationChannelItem
import com.glassous.whitz.core.model.OneHandedSide
import com.glassous.whitz.core.model.ProactiveSettings
import com.glassous.whitz.core.model.PublicModelItem
import com.glassous.whitz.core.model.SkillItem
import com.glassous.whitz.core.model.SkillPendingItem
import com.glassous.whitz.core.model.ThemePreference
import com.glassous.whitz.core.model.UserFeedbackItem
import com.glassous.whitz.core.model.UserSessionItem
import com.glassous.whitz.core.network.AvatarUploadRequest
import com.glassous.whitz.core.network.CreateSkillRequest
import com.glassous.whitz.core.network.GithubInstallRequest
import com.glassous.whitz.core.network.GithubPreviewRequest
import com.glassous.whitz.core.network.McpJsonImportRequest
import com.glassous.whitz.core.network.McpProbeRequest
import com.glassous.whitz.core.network.McpServerCreateRequest
import com.glassous.whitz.core.network.McpServerUpdateRequest
import com.glassous.whitz.core.network.MemoryCollectionCreateRequest
import com.glassous.whitz.core.network.MemoryCollectionUpdateRequest
import com.glassous.whitz.core.network.MemoryEntryPatchRequest
import com.glassous.whitz.core.network.MemoryEntryRequest
import com.glassous.whitz.core.network.MemorySearchRequest
import com.glassous.whitz.core.network.MemorySettingsRequest
import com.glassous.whitz.core.network.NotificationChannelCreateRequest
import com.glassous.whitz.core.network.PendingActionRequest
import com.glassous.whitz.core.network.ProactiveSettingsUpdateRequest
import com.glassous.whitz.core.network.ProfileContextRequest
import com.glassous.whitz.core.network.ShareSensitiveCheckToggleRequest
import com.glassous.whitz.core.network.RedeemRequest
import com.glassous.whitz.core.network.SkillPatchRequest
import com.glassous.whitz.core.network.UpdateAiPostsRequest
import com.glassous.whitz.core.network.UpdateAiReactionsRequest
import com.glassous.whitz.core.network.UpdateAssistantRequest
import com.glassous.whitz.core.network.UpdateImageModelRequest
import com.glassous.whitz.core.network.UpdateMainModelRequest
import com.glassous.whitz.core.network.UpdatePasswordRequest
import com.glassous.whitz.core.network.UpdatePersonaRequest
import com.glassous.whitz.core.network.UpdateProfileRequest
import com.glassous.whitz.core.network.UserFeedbackCreateRequest
import com.glassous.whitz.core.network.extractErrorMessage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class SettingsUiState(
    val loading: Boolean = false,
    val message: String? = null,
    val error: String? = null,
    // Assistant Profile modal
    val assistantSaving: Boolean = false,
    val assistantFeedback: String? = null,
    val assistantError: String? = null,
    // Credits
    val credits: CreditStatus? = null,
    // Models (Main Chat + Image selection)
    val models: List<PublicModelItem> = emptyList(),
    val modelsTier: String = "free",
    val modelsLoading: Boolean = false,
    val selectedModelId: String? = null,
    val imageModels: List<ImageModelItem> = emptyList(),
    val imageDefaultId: String? = null,
    val selectedImageModelId: String? = null,
    val imageModelsLoading: Boolean = false,
    val savingImageModel: Boolean = false,
    // MCP Servers
    val mcpServers: List<McpServerItem> = emptyList(),
    val mcpTemplates: List<McpTemplateItem> = emptyList(),
    val mcpLoading: Boolean = false,
    val mcpSaving: Boolean = false,
    val mcpProbing: Boolean = false,
    val mcpProbeResult: McpProbeResult? = null,
    val mcpSyncingId: String? = null,
    // Proactivity & Notification Channels
    val proactiveSettings: ProactiveSettings = ProactiveSettings(),
    val proactiveLoading: Boolean = false,
    val proactiveSaving: Boolean = false,
    val proactiveTesting: Boolean = false,
    val notificationChannels: List<NotificationChannelItem> = emptyList(),
    val addingChannel: Boolean = false,
    // Memory
    val memory: MemoryOverview? = null,
    val selectedMemoryCollection: String? = null,
    val memorySearchResults: List<MemorySearchHit>? = null,
    val memorySearching: Boolean = false,
    val pinningMemoryId: String? = null,
    // Skills
    val skills: List<SkillItem> = emptyList(),
    val pendingSkills: List<SkillPendingItem> = emptyList(),
    val githubPreview: GithubSkillPreviewResponse? = null,
    // Sessions
    val sessions: List<UserSessionItem> = emptyList(),
    // Feedback
    val feedbacks: List<UserFeedbackItem> = emptyList(),
    val feedbackSubmitting: Boolean = false,
    val aiReactionSaving: Boolean = false,
    val aiPostsSaving: Boolean = false,
)

class SettingsViewModel(
    private val container: AppContainer,
) : ViewModel() {
    private val _ui = MutableStateFlow(SettingsUiState())
    val ui: StateFlow<SettingsUiState> = _ui.asStateFlow()

    val user = container.authManager.user
    val themePreference = container.themePreference
    val oneHandedConfig = container.oneHandedConfig
    val library = LibraryController(viewModelScope, container)

    init {
        viewModelScope.launch {
            container.selectedModelId.collect { id ->
                _ui.update { it.copy(selectedModelId = id) }
            }
        }
        viewModelScope.launch {
            container.authManager.user.collect { u ->
                if (u != null) {
                    _ui.update { it.copy(selectedImageModelId = u.preferredImageModelId) }
                }
            }
        }
    }

    fun resolveAssetUrl(pathOrUrl: String?): String? = container.resolveAssetUrl(pathOrUrl)

    fun setTheme(pref: ThemePreference) {
        container.setThemePreference(pref)
    }

    fun setOneHandedEnabled(enabled: Boolean) {
        container.setOneHandedEnabled(enabled)
    }

    fun setOneHandedSide(side: OneHandedSide) {
        container.setOneHandedSide(side)
    }

    fun clearFeedback() {
        _ui.update { it.copy(message = null, error = null) }
    }

    fun clearAssistantDialogFeedback() {
        _ui.update { it.copy(assistantFeedback = null, assistantError = null) }
    }

    fun refreshAll() {
        viewModelScope.launch {
            try {
                val me = container.network.api.getMe()
                container.authManager.updateUser(me)
            } catch (_: Throwable) {
            }
        }
        loadCredits()
    }

    fun updateProfile(
        displayName: String,
        bio: String,
        gender: String?,
        birthday: String?,
        phone: String?,
        location: String?,
        occupation: String?,
        website: String?,
        preferredLanguage: String,
        timezone: String,
    ) {
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, message = null, error = null) }
            try {
                val updated = container.network.api.updateMe(
                    UpdateProfileRequest(
                        displayName = displayName.trim(),
                        bio = bio.trim(),
                        gender = gender?.trim()?.ifBlank { null },
                        birthday = birthday?.trim()?.ifBlank { null },
                        phone = phone?.trim()?.ifBlank { null },
                        location = location?.trim()?.ifBlank { null },
                        occupation = occupation?.trim()?.ifBlank { null },
                        website = website?.trim()?.ifBlank { null },
                        preferredLanguage = preferredLanguage.ifBlank { "zh-CN" },
                        timezone = timezone.ifBlank { "Asia/Shanghai" },
                    )
                )
                container.authManager.updateUser(updated)
                _ui.update { it.copy(loading = false, message = "个人资料已保存") }
            } catch (t: Throwable) {
                _ui.update { it.copy(loading = false, error = extractErrorMessage(t, "保存失败")) }
            }
        }
    }

    fun toggleProfileContext(enabled: Boolean) {
        viewModelScope.launch {
            try {
                val updated = container.network.api.updateProfileContext(
                    ProfileContextRequest(enabled = enabled, consent = enabled)
                )
                container.authManager.updateUser(updated)
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "更新设置失败")) }
            }
        }
    }

    fun toggleShareSensitiveCheck(enabled: Boolean, acknowledgedBilling: Boolean) {
        viewModelScope.launch {
            try {
                val updated = container.network.api.updateShareSensitiveCheck(
                    ShareSensitiveCheckToggleRequest(
                        enabled = enabled,
                        acknowledgedBilling = acknowledgedBilling,
                    )
                )
                container.authManager.updateUser(updated)
                _ui.update {
                    it.copy(
                        message = if (enabled) "已开启分享前 AI 敏感信息检测" else "已关闭分享前 AI 敏感信息检测",
                        error = null,
                    )
                }
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "更新分享检测设置失败")) }
            }
        }
    }

    fun uploadAvatar(uri: Uri) {
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, message = null, error = null) }
            try {
                val dataUrl = AvatarEncoder.encodeToDataUrl(container.appContext.contentResolver, uri)
                val updated = container.network.api.uploadAvatar(AvatarUploadRequest(dataUrl))
                container.authManager.updateUser(updated)
                _ui.update { it.copy(loading = false, message = "头像已更新") }
            } catch (t: Throwable) {
                _ui.update { it.copy(loading = false, error = extractErrorMessage(t, "头像上传失败")) }
            }
        }
    }

    fun uploadAvatarDataUrl(dataUrl: String) {
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, message = null, error = null) }
            try {
                val updated = container.network.api.uploadAvatar(AvatarUploadRequest(dataUrl))
                container.authManager.updateUser(updated)
                _ui.update { it.copy(loading = false, message = "头像已更新") }
            } catch (t: Throwable) {
                _ui.update { it.copy(loading = false, error = extractErrorMessage(t, "头像上传失败")) }
            }
        }
    }

    fun deleteAvatar() {
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, message = null, error = null) }
            try {
                val updated = container.network.api.deleteAvatar()
                container.authManager.updateUser(updated)
                _ui.update { it.copy(loading = false, message = "已移除头像") }
            } catch (t: Throwable) {
                _ui.update { it.copy(loading = false, error = extractErrorMessage(t, "移除头像失败")) }
            }
        }
    }

    fun uploadAssistantAvatar(uri: Uri) {
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, assistantSaving = true, message = null, error = null, assistantFeedback = null, assistantError = null) }
            try {
                val dataUrl = AvatarEncoder.encodeToDataUrl(container.appContext.contentResolver, uri)
                val updated = container.network.api.uploadAssistantAvatar(AvatarUploadRequest(dataUrl))
                container.authManager.updateUser(updated)
                _ui.update { it.copy(loading = false, assistantSaving = false, message = "助手头像已更新", assistantFeedback = "助手头像已更新") }
            } catch (t: Throwable) {
                val err = extractErrorMessage(t, "助手头像上传失败")
                _ui.update { it.copy(loading = false, assistantSaving = false, error = err, assistantError = err) }
            }
        }
    }

    fun uploadAssistantAvatarDataUrl(dataUrl: String) {
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, assistantSaving = true, message = null, error = null, assistantFeedback = null, assistantError = null) }
            try {
                val updated = container.network.api.uploadAssistantAvatar(AvatarUploadRequest(dataUrl))
                container.authManager.updateUser(updated)
                _ui.update { it.copy(loading = false, assistantSaving = false, message = "助手头像已更新", assistantFeedback = "助手头像已更新") }
            } catch (t: Throwable) {
                val err = extractErrorMessage(t, "助手头像上传失败")
                _ui.update { it.copy(loading = false, assistantSaving = false, error = err, assistantError = err) }
            }
        }
    }

    fun deleteAssistantAvatar() {
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, assistantSaving = true, message = null, error = null, assistantFeedback = null, assistantError = null) }
            try {
                val updated = container.network.api.deleteAssistantAvatar()
                container.authManager.updateUser(updated)
                _ui.update { it.copy(loading = false, assistantSaving = false, message = "已恢复默认 Whitz 图标", assistantFeedback = "已恢复默认 Whitz 图标") }
            } catch (t: Throwable) {
                val err = extractErrorMessage(t, "恢复默认图标失败")
                _ui.update { it.copy(loading = false, assistantSaving = false, error = err, assistantError = err) }
            }
        }
    }

    fun updateAssistantName(assistantName: String, onSuccess: () -> Unit = {}) {
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, assistantSaving = true, message = null, error = null, assistantFeedback = null, assistantError = null) }
            try {
                val nextName = assistantName.trim().ifEmpty { "Whitz" }
                val updated = container.network.api.updateAssistantProfile(UpdateAssistantRequest(nextName))
                container.authManager.updateUser(updated)
                _ui.update { it.copy(loading = false, assistantSaving = false, message = "助手信息已保存") }
                onSuccess()
            } catch (t: Throwable) {
                val err = extractErrorMessage(t, "保存失败")
                _ui.update { it.copy(loading = false, assistantSaving = false, error = err, assistantError = err) }
            }
        }
    }

    fun updatePassword(current: String, next: String) {
        if (current.isBlank() || next.length < 8) {
            _ui.update { it.copy(error = "请输入当前密码，且新密码至少 8 位") }
            return
        }
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, message = null, error = null) }
            try {
                val resp = container.network.api.updatePassword(UpdatePasswordRequest(current, next))
                if (!resp.isSuccessful) {
                    throw com.glassous.whitz.core.network.ApiException(resp.code(), resp.errorBody()?.string() ?: "修改失败")
                }
                _ui.update { it.copy(loading = false, message = "密码已更新") }
            } catch (t: Throwable) {
                _ui.update { it.copy(loading = false, error = extractErrorMessage(t, "密码修改失败")) }
            }
        }
    }

    fun updatePersona(persona: String) {
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, message = null, error = null) }
            try {
                val updated = container.network.api.updatePersona(UpdatePersonaRequest(persona))
                container.authManager.updateUser(updated)
                _ui.update { it.copy(loading = false, message = "人格设定已保存") }
            } catch (t: Throwable) {
                _ui.update { it.copy(loading = false, error = extractErrorMessage(t, "保存人格设定失败")) }
            }
        }
    }

    // --- Credits ---
    fun loadCredits() {
        viewModelScope.launch {
            try {
                val c = container.network.api.getCredits()
                _ui.update { it.copy(credits = c) }
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "积分加载失败")) }
            }
        }
    }

    fun redeemCode(code: String) {
        val trimmed = code.trim()
        if (trimmed.isEmpty()) return
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, message = null, error = null) }
            try {
                val next = container.network.api.redeemCode(RedeemRequest(trimmed))
                try {
                    val me = container.network.api.getMe()
                    container.authManager.updateUser(me)
                } catch (_: Throwable) {
                }
                _ui.update { it.copy(loading = false, credits = next, message = "兑换成功") }
                loadModels()
            } catch (t: Throwable) {
                _ui.update { it.copy(loading = false, error = extractErrorMessage(t, "兑换失败")) }
            }
        }
    }

    // --- Models (Main Chat + Image) ---
    fun loadModels() {
        viewModelScope.launch {
            _ui.update { it.copy(modelsLoading = true, imageModelsLoading = true) }
            try {
                val res = container.network.api.getModels()
                val serverPreferred = res.preferredModelId ?: user.value?.preferredModelId
                val validSelected = res.items.firstOrNull { it.id == serverPreferred && it.accessible }?.id
                if (container.selectedModelId.value != validSelected) {
                    container.setSelectedModelId(validSelected)
                }
                _ui.update {
                    it.copy(
                        models = res.items,
                        modelsTier = res.tier,
                        selectedModelId = validSelected,
                        modelsLoading = false,
                    )
                }
            } catch (_: Throwable) {
                _ui.update { it.copy(modelsLoading = false) }
            }
            try {
                val imgRes = container.network.api.getImageModels()
                _ui.update {
                    it.copy(
                        imageModels = imgRes.items,
                        imageDefaultId = imgRes.defaultModelId,
                        selectedImageModelId = imgRes.preferredModelId ?: user.value?.preferredImageModelId,
                        imageModelsLoading = false,
                    )
                }
            } catch (_: Throwable) {
                _ui.update { it.copy(imageModelsLoading = false) }
            }
        }
    }

    fun selectImageModel(modelId: String?) {
        if (_ui.value.savingImageModel) return
        if (modelId != null) {
            val item = _ui.value.imageModels.firstOrNull { it.id == modelId } ?: return
            if (!item.accessible) {
                _ui.update { it.copy(error = "生图模型「${item.displayName}」需要 ${item.minTier.uppercase()} 会员") }
                return
            }
        }
        viewModelScope.launch {
            _ui.update { it.copy(savingImageModel = true, error = null) }
            try {
                val updated = container.network.api.updateImageModel(UpdateImageModelRequest(modelId))
                container.authManager.updateUser(updated)
                val target = modelId?.let { id -> _ui.value.imageModels.firstOrNull { it.id == id } }
                _ui.update {
                    it.copy(
                        savingImageModel = false,
                        selectedImageModelId = modelId,
                        message = target?.let { t -> "已切换默认生图模型为 ${t.displayName}" } ?: "已切换生图模型为跟随系统默认",
                    )
                }
            } catch (t: Throwable) {
                _ui.update { it.copy(savingImageModel = false, error = extractErrorMessage(t, "保存失败")) }
            }
        }
    }

    fun selectMainModel(modelId: String?) {
        val prevId = _ui.value.selectedModelId
        val targetItem = if (modelId != null) {
            val item = _ui.value.models.firstOrNull { it.id == modelId } ?: return
            if (!item.accessible) {
                _ui.update { it.copy(error = item.lockedReason ?: "该模型需要升级会员后使用") }
                return
            }
            item
        } else {
            null
        }
        val targetId = targetItem?.id
        container.setSelectedModelId(targetId)
        _ui.update { it.copy(selectedModelId = targetId, error = null) }
        viewModelScope.launch {
            try {
                val updated = container.network.api.updateMainModel(UpdateMainModelRequest(targetId))
                container.authManager.updateUser(updated)
                _ui.update {
                    it.copy(
                        selectedModelId = targetId,
                        message = targetItem?.let { item -> "已切换主对话模型为 ${item.displayName}" }
                            ?: "已切换为 Auto 智能路由",
                    )
                }
            } catch (t: Throwable) {
                container.setSelectedModelId(prevId)
                _ui.update {
                    it.copy(
                        selectedModelId = prevId,
                        error = extractErrorMessage(t, "保存模型选择失败"),
                    )
                }
            }
        }
    }

    // --- MCP Servers ---
    fun loadMcpServers() {
        viewModelScope.launch {
            _ui.update { it.copy(mcpLoading = true, error = null) }
            try {
                val items = container.network.api.getMcpServers()
                val templates = runCatching { container.network.api.getMcpTemplates() }.getOrDefault(emptyList())
                _ui.update { it.copy(mcpLoading = false, mcpServers = items, mcpTemplates = templates) }
            } catch (t: Throwable) {
                _ui.update { it.copy(mcpLoading = false, error = extractErrorMessage(t, "加载 MCP 服务失败")) }
            }
        }
    }

    fun importMcpJson(rawJson: String, onDone: () -> Unit = {}) {
        viewModelScope.launch {
            _ui.update { it.copy(mcpSaving = true, error = null, message = null) }
            try {
                val created = container.network.api.importMcpJson(McpJsonImportRequest(rawJson = rawJson))
                _ui.update { s ->
                    s.copy(
                        mcpSaving = false,
                        mcpServers = s.mcpServers + created,
                        message = "已通过 JSON 导入 ${created.size} 个远程 MCP 服务",
                    )
                }
                onDone()
            } catch (t: Throwable) {
                _ui.update { it.copy(mcpSaving = false, error = extractErrorMessage(t, "JSON 导入失败")) }
            }
        }
    }

    // --- Proactivity & Zero-OAuth Notification Channels ---
    fun loadProactive() {
        viewModelScope.launch {
            _ui.update { it.copy(proactiveLoading = true, error = null) }
            try {
                val settings = container.network.api.getProactiveSettings()
                val channels = container.network.api.getNotificationChannels()
                _ui.update {
                    it.copy(
                        proactiveLoading = false,
                        proactiveSettings = settings,
                        notificationChannels = channels,
                    )
                }
            } catch (t: Throwable) {
                _ui.update { it.copy(proactiveLoading = false, error = extractErrorMessage(t, "加载主动触达设置失败")) }
            }
        }
    }

    fun updateProactive(req: ProactiveSettingsUpdateRequest) {
        viewModelScope.launch {
            _ui.update { it.copy(proactiveSaving = true, error = null, message = null) }
            try {
                val updated = container.network.api.updateProactiveSettings(req)
                _ui.update { it.copy(proactiveSaving = false, proactiveSettings = updated, message = "主动触达设置已保存") }
            } catch (t: Throwable) {
                _ui.update { it.copy(proactiveSaving = false, error = extractErrorMessage(t, "保存主动触达设置失败")) }
            }
        }
    }

    fun triggerProactiveTest() {
        viewModelScope.launch {
            _ui.update { it.copy(proactiveTesting = true, error = null, message = null) }
            try {
                val res = container.network.api.triggerProactiveTest()
                _ui.update {
                    it.copy(
                        proactiveTesting = false,
                        message = if (res.sent) "已向主对话发送主动消息：${(res.message ?: "").take(50)}" else "当前未触发发送",
                    )
                }
            } catch (t: Throwable) {
                _ui.update { it.copy(proactiveTesting = false, error = extractErrorMessage(t, "试发主动消息失败")) }
            }
        }
    }

    fun addNotificationChannel(name: String, channelType: String, url: String?, email: String?, onDone: () -> Unit = {}) {
        viewModelScope.launch {
            _ui.update { it.copy(addingChannel = true, error = null, message = null) }
            try {
                val created = container.network.api.createNotificationChannel(
                    NotificationChannelCreateRequest(
                        name = name.trim(),
                        channelType = channelType,
                        url = if (channelType == "email") null else url?.trim(),
                        email = if (channelType == "email") email?.trim() else null,
                        enabled = true,
                    ),
                )
                _ui.update { s ->
                    s.copy(
                        addingChannel = false,
                        notificationChannels = listOf(created) + s.notificationChannels,
                        message = "已添加通知渠道「${created.name}」",
                    )
                }
                onDone()
            } catch (t: Throwable) {
                _ui.update { it.copy(addingChannel = false, error = extractErrorMessage(t, "添加通知渠道失败")) }
            }
        }
    }

    fun testNotificationChannel(channelId: String, name: String) {
        viewModelScope.launch {
            _ui.update { it.copy(error = null, message = null) }
            try {
                val res = container.network.api.testNotificationChannel(channelId)
                _ui.update {
                    if (res.ok) it.copy(message = "渠道「$name」测试推送成功")
                    else it.copy(error = "渠道「$name」测试失败：${res.detail}")
                }
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "测试推送失败")) }
            }
        }
    }

    fun deleteNotificationChannel(channelId: String) {
        viewModelScope.launch {
            runCatching { container.network.api.deleteNotificationChannel(channelId) }
                .onSuccess {
                    _ui.update { s -> s.copy(notificationChannels = s.notificationChannels.filterNot { it.id == channelId }) }
                }
                .onFailure { t ->
                    _ui.update { it.copy(error = extractErrorMessage(t, "删除渠道失败")) }
                }
        }
    }

    fun clearMcpProbe() {
        _ui.update { it.copy(mcpProbeResult = null) }
    }

    fun probeMcpServer(
        transport: String,
        url: String,
        authType: String,
        token: String?,
        headers: Map<String, String>?,
    ) {
        viewModelScope.launch {
            _ui.update { it.copy(mcpProbing = true, mcpProbeResult = null, error = null) }
            try {
                val res = container.network.api.probeMcpServer(
                    McpProbeRequest(
                        transport = transport,
                        url = url.trim(),
                        authType = authType,
                        token = if (authType == "bearer") token?.trim()?.takeIf { it.isNotEmpty() } else null,
                        headers = if (authType == "headers") headers else null,
                    ),
                )
                _ui.update { it.copy(mcpProbing = false, mcpProbeResult = res) }
            } catch (t: Throwable) {
                _ui.update { it.copy(mcpProbing = false, error = extractErrorMessage(t, "测试连接失败")) }
            }
        }
    }

    fun saveMcpServer(
        editingId: String?,
        name: String,
        slug: String?,
        description: String,
        transport: String,
        url: String,
        authType: String,
        token: String?,
        headers: Map<String, String>?,
        enabled: Boolean,
        onSuccess: () -> Unit = {},
    ) {
        viewModelScope.launch {
            _ui.update { it.copy(mcpSaving = true, error = null, message = null) }
            try {
                if (editingId != null) {
                    val updated = container.network.api.updateMcpServer(
                        editingId,
                        McpServerUpdateRequest(
                            name = name.trim(),
                            description = description.trim(),
                            transport = transport,
                            url = url.trim(),
                            authType = authType,
                            token = if (authType == "bearer") token?.trim()?.takeIf { it.isNotEmpty() } else null,
                            headers = if (authType == "headers") headers else null,
                            enabled = enabled,
                        ),
                    )
                    _ui.update { s ->
                        s.copy(
                            mcpSaving = false,
                            mcpServers = s.mcpServers.map { if (it.id == updated.id) updated else it },
                            message = "已更新外部 MCP「${updated.name}」",
                        )
                    }
                } else {
                    val created = container.network.api.createMcpServer(
                        McpServerCreateRequest(
                            name = name.trim(),
                            slug = slug?.trim()?.takeIf { it.isNotEmpty() },
                            description = description.trim(),
                            transport = transport,
                            url = url.trim(),
                            authType = authType,
                            token = if (authType == "bearer") token?.trim()?.takeIf { it.isNotEmpty() } else null,
                            headers = if (authType == "headers") headers else null,
                            enabled = enabled,
                        ),
                    )
                    _ui.update { s ->
                        s.copy(
                            mcpSaving = false,
                            mcpServers = s.mcpServers + created,
                            message = "已接入外部 MCP「${created.name}」（发现 ${created.tools.size} 个工具）",
                        )
                    }
                }
                onSuccess()
            } catch (t: Throwable) {
                _ui.update { it.copy(mcpSaving = false, error = extractErrorMessage(t, "保存 MCP 配置失败")) }
            }
        }
    }

    fun toggleMcpServerEnabled(srv: McpServerItem) {
        viewModelScope.launch {
            try {
                val updated = container.network.api.updateMcpServer(
                    srv.id,
                    McpServerUpdateRequest(enabled = !srv.enabled),
                )
                _ui.update { s ->
                    s.copy(mcpServers = s.mcpServers.map { if (it.id == updated.id) updated else it })
                }
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "更新 MCP 状态失败")) }
            }
        }
    }

    fun syncMcpServer(srv: McpServerItem) {
        viewModelScope.launch {
            _ui.update { it.copy(mcpSyncingId = srv.id, error = null, message = null) }
            try {
                val updated = container.network.api.syncMcpServer(srv.id)
                _ui.update { s ->
                    s.copy(
                        mcpSyncingId = null,
                        mcpServers = s.mcpServers.map { if (it.id == updated.id) updated else it },
                        message = "已同步「${updated.name}」，共 ${updated.tools.size} 个工具",
                    )
                }
            } catch (t: Throwable) {
                _ui.update { it.copy(mcpSyncingId = null, error = extractErrorMessage(t, "同步 MCP 工具失败")) }
            }
        }
    }

    fun toggleMcpToolDisabled(srv: McpServerItem, toolName: String) {
        val next = if (toolName in srv.disabledTools) {
            srv.disabledTools.filterNot { it == toolName }
        } else {
            srv.disabledTools + toolName
        }
        viewModelScope.launch {
            try {
                val updated = container.network.api.updateMcpServer(
                    srv.id,
                    McpServerUpdateRequest(disabledTools = next),
                )
                _ui.update { s ->
                    s.copy(mcpServers = s.mcpServers.map { if (it.id == updated.id) updated else it })
                }
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "更新工具状态失败")) }
            }
        }
    }

    fun toggleMcpToolHitl(srv: McpServerItem, toolName: String) {
        val next = if (toolName in srv.hitlTools) {
            srv.hitlTools.filterNot { it == toolName }
        } else {
            srv.hitlTools + toolName
        }
        viewModelScope.launch {
            try {
                val updated = container.network.api.updateMcpServer(
                    srv.id,
                    McpServerUpdateRequest(hitlTools = next),
                )
                _ui.update { s ->
                    s.copy(mcpServers = s.mcpServers.map { if (it.id == updated.id) updated else it })
                }
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "更新人工确认开关失败")) }
            }
        }
    }

    fun deleteMcpServer(id: String) {
        viewModelScope.launch {
            try {
                val resp = container.network.api.deleteMcpServer(id)
                if (!resp.isSuccessful) {
                    throw com.glassous.whitz.core.network.ApiException(resp.code(), resp.errorBody()?.string() ?: "删除失败")
                }
                _ui.update { s ->
                    s.copy(
                        mcpServers = s.mcpServers.filterNot { it.id == id },
                        message = "已删除 MCP 服务",
                    )
                }
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "删除 MCP 服务失败")) }
            }
        }
    }

    // --- Memory ---
    fun loadMemory() {
        viewModelScope.launch {
            _ui.update { it.copy(loading = true) }
            try {
                val m = container.network.api.getMemory()
                _ui.update { it.copy(loading = false, memory = m) }
            } catch (t: Throwable) {
                _ui.update { it.copy(loading = false, error = extractErrorMessage(t, "加载记忆失败")) }
            }
        }
    }

    fun updateMemorySettings(
        enabled: Boolean? = null,
        requireConfirm: Boolean? = null,
        scheduleSkipMemory: Boolean? = null,
    ) {
        viewModelScope.launch {
            try {
                val m = container.network.api.updateMemorySettings(
                    MemorySettingsRequest(
                        enabled = enabled,
                        requireConfirm = requireConfirm,
                        scheduleSkipMemory = scheduleSkipMemory,
                        consent = enabled == true,
                    )
                )
                _ui.update { it.copy(memory = m) }
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "更新记忆设置失败")) }
            }
        }
    }

    fun selectMemoryCollection(slug: String?) {
        _ui.update { it.copy(selectedMemoryCollection = slug) }
    }

    fun createMemoryCollection(
        name: String,
        slug: String? = null,
        description: String = "",
        charLimit: Int = 12000,
        onSuccess: () -> Unit = {},
    ) {
        if (name.isBlank()) return
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, message = null, error = null) }
            try {
                val m = container.network.api.createMemoryCollection(
                    MemoryCollectionCreateRequest(
                        name = name.trim(),
                        slug = slug?.trim()?.takeIf { it.isNotEmpty() },
                        description = description.trim(),
                        charLimit = charLimit.coerceIn(1000, 100000),
                    )
                )
                _ui.update { it.copy(loading = false, memory = m, message = "已新建记忆集") }
                onSuccess()
            } catch (t: Throwable) {
                _ui.update { it.copy(loading = false, error = extractErrorMessage(t, "创建记忆集失败")) }
            }
        }
    }

    fun updateMemoryCollection(
        id: String,
        name: String,
        description: String,
        charLimit: Int,
        onSuccess: () -> Unit = {},
    ) {
        if (name.isBlank()) return
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, message = null, error = null) }
            try {
                val m = container.network.api.updateMemoryCollection(
                    id,
                    MemoryCollectionUpdateRequest(
                        name = name.trim(),
                        description = description.trim(),
                        charLimit = charLimit.coerceIn(1000, 100000),
                    ),
                )
                _ui.update { it.copy(loading = false, memory = m, message = "已更新记忆集") }
                onSuccess()
            } catch (t: Throwable) {
                _ui.update { it.copy(loading = false, error = extractErrorMessage(t, "更新记忆集失败")) }
            }
        }
    }

    fun toggleMemoryCollection(id: String, enabled: Boolean) {
        viewModelScope.launch {
            try {
                val m = container.network.api.updateMemoryCollection(
                    id,
                    MemoryCollectionUpdateRequest(enabled = enabled),
                )
                _ui.update { it.copy(memory = m) }
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "更新记忆集失败")) }
            }
        }
    }

    fun deleteMemoryCollection(id: String) {
        viewModelScope.launch {
            try {
                val m = container.network.api.deleteMemoryCollection(id)
                _ui.update { state ->
                    val stillExists = state.selectedMemoryCollection != null &&
                        m.collections.any { it.slug == state.selectedMemoryCollection }
                    state.copy(
                        memory = m,
                        selectedMemoryCollection = if (stillExists) state.selectedMemoryCollection else null,
                        message = "已删除记忆集",
                    )
                }
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "删除记忆集失败")) }
            }
        }
    }

    fun searchMemory(query: String) {
        val cleaned = query.trim()
        if (cleaned.isEmpty()) {
            _ui.update { it.copy(memorySearchResults = null, memorySearching = false) }
            return
        }
        viewModelScope.launch {
            _ui.update { it.copy(memorySearching = true, error = null) }
            try {
                val resp = container.network.api.searchMemory(
                    MemorySearchRequest(
                        query = cleaned,
                        collection = _ui.value.selectedMemoryCollection,
                    )
                )
                _ui.update { it.copy(memorySearching = false, memorySearchResults = resp.results) }
            } catch (t: Throwable) {
                _ui.update { it.copy(memorySearching = false, error = extractErrorMessage(t, "检索记忆失败")) }
            }
        }
    }

    fun clearMemorySearch() {
        _ui.update { it.copy(memorySearchResults = null, memorySearching = false) }
    }

    fun addMemoryEntry(
        content: String,
        target: String = "memory",
        title: String = "",
        tags: List<String> = emptyList(),
        onSuccess: () -> Unit = {},
    ) {
        if (content.isBlank()) return
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, message = null, error = null) }
            try {
                container.network.api.createMemoryEntry(
                    MemoryEntryRequest(content.trim(), target = target, title = title.trim(), tags = tags)
                )
                _ui.update { it.copy(loading = false, message = "已添加记忆") }
                loadMemory()
                onSuccess()
            } catch (t: Throwable) {
                _ui.update { it.copy(loading = false, error = extractErrorMessage(t, "添加记忆失败")) }
            }
        }
    }

    fun updateMemoryEntry(
        id: String,
        content: String,
        title: String? = null,
        target: String? = null,
        tags: List<String>? = null,
        onSuccess: () -> Unit = {},
    ) {
        if (content.isBlank()) return
        viewModelScope.launch {
            try {
                val overview = container.network.api.patchMemoryEntry(
                    id,
                    MemoryEntryPatchRequest(
                        content = content.trim(),
                        title = title?.trim(),
                        target = target,
                        tags = tags,
                    ),
                )
                _ui.update { it.copy(memory = overview, message = "已更新记忆") }
                onSuccess()
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "更新记忆失败")) }
            }
        }
    }

    fun togglePinMemoryEntry(entry: MemoryEntry) {
        if (_ui.value.pinningMemoryId != null) return
        val nextPinned = !entry.isPinned
        val nextPriority = if (nextPinned) maxOf(entry.priority, 8) else entry.priority
        viewModelScope.launch {
            _ui.update { it.copy(pinningMemoryId = entry.id, error = null, message = null) }
            try {
                val overview = container.network.api.patchMemoryEntry(
                    entry.id,
                    MemoryEntryPatchRequest(isPinned = nextPinned, priority = nextPriority),
                )
                _ui.update {
                    it.copy(
                        pinningMemoryId = null,
                        memory = overview,
                        message = if (nextPinned) "已设为 L0 常驻核心记忆" else "已取消常驻核心",
                    )
                }
            } catch (t: Throwable) {
                _ui.update {
                    it.copy(
                        pinningMemoryId = null,
                        error = extractErrorMessage(t, "更新常驻状态失败"),
                    )
                }
            }
        }
    }

    fun deleteMemoryEntry(id: String) {
        viewModelScope.launch {
            try {
                container.network.api.deleteMemoryEntry(id)
                loadMemory()
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "删除记忆失败")) }
            }
        }
    }

    fun resolveMemoryPending(id: String, action: String, content: String? = null) {
        viewModelScope.launch {
            try {
                container.network.api.resolveMemoryPending(id, PendingActionRequest(action, content = content))
                loadMemory()
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "处理待确认记忆失败")) }
            }
        }
    }

    fun clearAllMemory(collectionId: String? = null) {
        viewModelScope.launch {
            try {
                container.network.api.clearMemory(collectionId)
                loadMemory()
                _ui.update { it.copy(message = if (collectionId != null) "已清空当前记忆集" else "已清空全部记忆") }
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "清空记忆失败")) }
            }
        }
    }

    // --- Skills ---
    fun loadSkills() {
        viewModelScope.launch {
            _ui.update { it.copy(loading = true) }
            try {
                val list = container.network.api.getSkills()
                val pending = container.network.api.getPendingSkills()
                _ui.update { it.copy(loading = false, skills = list, pendingSkills = pending) }
            } catch (t: Throwable) {
                _ui.update { it.copy(loading = false, error = extractErrorMessage(t, "加载技能失败")) }
            }
        }
    }

    fun toggleSkill(name: String, enabled: Boolean) {
        viewModelScope.launch {
            try {
                container.network.api.patchSkill(name, SkillPatchRequest(enabled))
                loadSkills()
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "切换技能失败")) }
            }
        }
    }

    fun createSkill(
        name: String,
        description: String,
        content: String,
        category: String? = null,
        enabled: Boolean = true,
        onSuccess: () -> Unit = {},
    ) {
        if (name.isBlank() || content.isBlank()) return
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, message = null, error = null) }
            try {
                container.network.api.createSkill(
                    CreateSkillRequest(
                        name = name.trim(),
                        description = description.trim(),
                        category = category?.trim()?.takeIf { it.isNotEmpty() },
                        content = content,
                        enabled = enabled,
                    )
                )
                _ui.update { it.copy(loading = false, message = "技能已创建") }
                loadSkills()
                onSuccess()
            } catch (t: Throwable) {
                _ui.update { it.copy(loading = false, error = extractErrorMessage(t, "创建技能失败")) }
            }
        }
    }

    fun deleteSkill(name: String) {
        viewModelScope.launch {
            try {
                container.network.api.deleteSkill(name)
                loadSkills()
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "删除技能失败")) }
            }
        }
    }

    fun resolveSkillPending(id: String, action: String) {
        viewModelScope.launch {
            try {
                container.network.api.resolveSkillPending(id, PendingActionRequest(action))
                loadSkills()
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "处理待确认技能失败")) }
            }
        }
    }

    fun clearGithubPreview() {
        _ui.update { it.copy(githubPreview = null) }
    }

    fun previewGithubSkill(repoUrl: String, ref: String? = null, path: String? = null) {
        val url = repoUrl.trim()
        if (url.isBlank()) return
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, error = null, githubPreview = null) }
            try {
                val res = container.network.api.previewGithubSkill(
                    GithubPreviewRequest(
                        url = url,
                        ref = ref?.trim()?.ifBlank { null },
                        path = path?.trim()?.ifBlank { null },
                    )
                )
                _ui.update { it.copy(loading = false, githubPreview = res) }
            } catch (t: Throwable) {
                _ui.update { it.copy(loading = false, error = extractErrorMessage(t, "解析 GitHub 仓库失败")) }
            }
        }
    }

    fun installGithubSkill(
        repoUrl: String,
        name: String? = null,
        ref: String? = null,
        path: String? = null,
        enabled: Boolean = true,
        onSuccess: () -> Unit = {},
    ) {
        val url = repoUrl.trim()
        if (url.isBlank()) return
        viewModelScope.launch {
            _ui.update { it.copy(loading = true, error = null) }
            try {
                container.network.api.installGithubSkill(
                    GithubInstallRequest(
                        url = url,
                        name = name?.trim()?.ifBlank { null },
                        ref = ref?.trim()?.ifBlank { null },
                        path = path?.trim()?.ifBlank { null },
                        enabled = enabled,
                    )
                )
                _ui.update { it.copy(loading = false, githubPreview = null, message = "GitHub 技能安装成功") }
                loadSkills()
                onSuccess()
            } catch (t: Throwable) {
                _ui.update { it.copy(loading = false, error = extractErrorMessage(t, "安装技能失败")) }
            }
        }
    }

    // --- Devices / Sessions ---
    fun loadSessions() {
        viewModelScope.launch {
            _ui.update { it.copy(loading = true) }
            try {
                val list = container.network.api.getSessions()
                _ui.update { it.copy(loading = false, sessions = list) }
            } catch (t: Throwable) {
                _ui.update { it.copy(loading = false, error = extractErrorMessage(t, "加载设备列表失败")) }
            }
        }
    }

    fun deleteSession(id: String) {
        viewModelScope.launch {
            try {
                container.network.api.deleteSession(id)
                loadSessions()
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "下线设备失败")) }
            }
        }
    }

    fun deleteOtherSessions() {
        viewModelScope.launch {
            try {
                container.network.api.deleteOtherSessions()
                loadSessions()
                _ui.update { it.copy(message = "已下线全部其他设备") }
            } catch (t: Throwable) {
                _ui.update { it.copy(error = extractErrorMessage(t, "操作失败")) }
            }
        }
    }

    // --- Feedback & AI Positive Reactions ---
    fun toggleAiReactions(enabled: Boolean) {
        if (_ui.value.aiReactionSaving) return
        viewModelScope.launch {
            _ui.update { it.copy(aiReactionSaving = true, error = null, message = null) }
            try {
                val updated = container.network.api.updateAiReactions(UpdateAiReactionsRequest(enabled))
                container.authManager.updateUser(updated)
                _ui.update {
                    it.copy(
                        aiReactionSaving = false,
                        message = if (enabled) "已开启 AI 正向点赞互动" else "已关闭 AI 正向点赞互动",
                    )
                }
            } catch (t: Throwable) {
                _ui.update { it.copy(aiReactionSaving = false, error = extractErrorMessage(t, "更新偏好失败")) }
            }
        }
    }

    fun toggleAiPosts(enabled: Boolean) {
        if (_ui.value.aiPostsSaving) return
        viewModelScope.launch {
            _ui.update { it.copy(aiPostsSaving = true, error = null, message = null) }
            try {
                val updated = container.network.api.updateAiPosts(UpdateAiPostsRequest(enabled))
                container.authManager.updateUser(updated)
                _ui.update {
                    it.copy(
                        aiPostsSaving = false,
                        message = if (enabled) "已开启 AI 每日联网动态（正常消耗积分）" else "已关闭 AI 每日联网动态",
                    )
                }
            } catch (t: Throwable) {
                _ui.update { it.copy(aiPostsSaving = false, error = extractErrorMessage(t, "更新偏好失败")) }
            }
        }
    }

    fun loadFeedbacks() {
        viewModelScope.launch {
            try {
                val items = container.network.api.getMyFeedback()
                _ui.update { it.copy(feedbacks = items) }
            } catch (_: Throwable) {
            }
        }
    }

    fun submitFeedback(rating: Int, category: String, content: String, onSuccess: () -> Unit = {}) {
        val cleaned = content.trim()
        if (cleaned.isEmpty() || _ui.value.feedbackSubmitting) return
        viewModelScope.launch {
            _ui.update { it.copy(feedbackSubmitting = true, error = null, message = null) }
            try {
                val created = container.network.api.createMyFeedback(
                    UserFeedbackCreateRequest(rating = rating, category = category, content = cleaned)
                )
                _ui.update {
                    it.copy(
                        feedbackSubmitting = false,
                        feedbacks = listOf(created) + it.feedbacks,
                        message = "感谢你的评价与反馈！我们会持续改进产品体验。",
                    )
                }
                onSuccess()
            } catch (t: Throwable) {
                _ui.update { it.copy(feedbackSubmitting = false, error = extractErrorMessage(t, "提交失败，请稍后重试")) }
            }
        }
    }

    fun logout(onDone: () -> Unit) {
        viewModelScope.launch {
            container.authManager.revokeSession()
            onDone()
        }
    }
}
