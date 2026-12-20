package com.glassous.whitz.ui.theme

import androidx.compose.ui.unit.dp
import com.glassous.glescompose.navigation.SecondarySharedOrigin as GlesSecondarySharedOrigin

/**
 * 次级页面共享元素来源标识：每个可展开为次级页面的入口卡片 / 列表行 / 按钮对应独立枚举项。
 *
 * 共享转场实现由 GlesCompose 提供，这里只保留 Whitz 自己的入口来源枚举：
 * @param containerKey 容器共享键（卡片/按钮 ↔ 次级页面 Surface）
 * @param titleKey 标题共享键（卡片标题 ↔ 折叠顶栏标题）；为 null 表示仅共享容器
 * @param cornerRadius 入口容器的原始圆角半径，供共享裁剪参考
 */
enum class SecondarySharedOrigin(
    override val containerKey: String,
    override val titleKey: String?,
    override val cornerRadius: androidx.compose.ui.unit.Dp,
    override val scaleOriginContent: Boolean = true,
) : GlesSecondarySharedOrigin {
    // 手机抽屉和宽屏常驻侧栏的一级入口
    SIDEBAR_POSTS("card_sidebar_posts", "title_sidebar_posts", 12.dp),
    SIDEBAR_LIBRARY("card_sidebar_library", "title_sidebar_library", 12.dp),
    SIDEBAR_SCHEDULES("card_sidebar_schedules", "title_sidebar_schedules", 12.dp),
    SIDEBAR_SETTINGS("card_sidebar_settings", null, 14.dp),

    // 设置主页入口卡片（12 项 + 顶部资料/助手大卡）
    SETTINGS_PROFILE("card_settings_profile", null, 18.dp),
    SETTINGS_PROFILE_ROW("card_settings_profile_row", "title_settings_profile_row", 14.dp),
    SETTINGS_PASSWORD("card_settings_password", "title_settings_password", 14.dp),
    SETTINGS_ASSISTANT("card_settings_assistant", null, 18.dp),
    SETTINGS_LIBRARY("card_settings_library", "title_settings_library", 14.dp),
    SETTINGS_MEMORY("card_settings_memory", "title_settings_memory", 14.dp),
    SETTINGS_SKILLS("card_settings_skills", "title_settings_skills", 14.dp),
    SETTINGS_MODELS("card_settings_models", "title_settings_models", 14.dp),
    SETTINGS_MEMBERSHIP("card_settings_membership", "title_settings_membership", 14.dp),
    SETTINGS_MCP("card_settings_mcp", "title_settings_mcp", 14.dp),
    SETTINGS_PROACTIVE("card_settings_proactive", "title_settings_proactive", 14.dp),
    SETTINGS_PERSONA("card_settings_persona", "title_settings_persona", 14.dp),
    SETTINGS_DEVICES("card_settings_devices", "title_settings_devices", 14.dp),
    SETTINGS_FEEDBACK("card_settings_feedback", "title_settings_feedback", 14.dp),
    SETTINGS_ONE_HANDED("card_settings_one_handed", "title_settings_one_handed", 14.dp),

    // 三级 / 四级页面入口
    PROFILE_PASSWORD("card_profile_password", "title_profile_password", 16.dp),
    MEMORY_ADD("card_memory_add", null, 20.dp, scaleOriginContent = false),
    SKILLS_CREATE("card_skills_create", "title_skills_create", 16.dp),
    SKILLS_GITHUB("card_skills_github", "title_skills_github", 16.dp),
    MODELS_MEMBERSHIP("card_models_membership", "title_models_membership", 14.dp),
    PERSONA_ASSISTANT("card_persona_assistant", null, 16.dp),
    POSTS_COMPOSE("card_posts_compose", null, 20.dp, scaleOriginContent = false),
    POSTS_GUIDE("card_posts_guide", null, 20.dp, scaleOriginContent = false),
    POSTS_GUIDE_MEMORY("card_posts_guide_memory", "title_posts_guide_memory", 14.dp),
    SCHEDULES_ADD("card_schedules_add", null, 20.dp, scaleOriginContent = false);

    override val id: String get() = name
}

internal val SecondarySharedOrigin.isSidebar: Boolean
    get() = when (this) {
        SecondarySharedOrigin.SIDEBAR_SETTINGS, SecondarySharedOrigin.SIDEBAR_LIBRARY,
        SecondarySharedOrigin.SIDEBAR_SCHEDULES, SecondarySharedOrigin.SIDEBAR_POSTS -> true
        else -> false
    }
