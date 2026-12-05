<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../api/client";
import type { ImageModelItem } from "../types";
import { clearChromeBack, isDesktopShell, setChromeBack } from "../host/chrome";
import { useTheme, type ThemePreference } from "../lib/theme";
import { useAuthStore } from "../stores/auth";
import { useConversationsStore } from "../stores/conversations";
import { useCreditsStore } from "../stores/credits";
import BaseButton from "../components/ui/BaseButton.vue";
import BaseBadge from "../components/ui/BaseBadge.vue";
import BaseModal from "../components/ui/BaseModal.vue";
import AppIcon from "../components/ui/AppIcon.vue";
import PersonaEditor from "../components/settings/PersonaEditor.vue";
import MembershipPanel from "../components/settings/MembershipPanel.vue";
import MemoryPanel from "../components/settings/MemoryPanel.vue";
import SkillsPanel from "../components/settings/SkillsPanel.vue";
import McpServersPanel from "../components/settings/McpServersPanel.vue";
import LibraryPanel from "../components/settings/LibraryPanel.vue";
import DevicesPanel from "../components/settings/DevicesPanel.vue";
import FeedbackPanel from "../components/settings/FeedbackPanel.vue";
import AvatarCropModal from "../components/settings/AvatarCropModal.vue";
import AssistantProfileModal from "../components/chat/AssistantProfileModal.vue";

type SettingsTab = "profile" | "library" | "memory" | "skills" | "mcp" | "membership" | "persona" | "devices" | "feedback";
type SettingsPage = SettingsTab | "password";

const VALID_TABS: readonly SettingsTab[] = [
  "profile",
  "library",
  "memory",
  "skills",
  "mcp",
  "membership",
  "persona",
  "devices",
  "feedback",
];

function parseTabQuery(raw: unknown): SettingsTab | null {
  const val = Array.isArray(raw) ? raw[0] : raw;
  return typeof val === "string" && (VALID_TABS as readonly string[]).includes(val) ? (val as SettingsTab) : null;
}

const auth = useAuthStore();
const conversations = useConversationsStore();
const credits = useCreditsStore();
const route = useRoute();
const router = useRouter();
const { preference, set: setTheme } = useTheme();
const adminUrl = import.meta.env.VITE_ADMIN_URL;

const initialQueryTab = parseTabQuery(route.query.tab);
const activePage = ref<SettingsPage>(initialQueryTab ?? "profile");
const mobileAtRoot = ref(!initialQueryTab);
const isDesktop = ref(typeof window !== "undefined" ? window.innerWidth >= 768 : true);
let mediaQuery: MediaQueryList | null = null;

function onMediaChange(e: MediaQueryListEvent) {
  isDesktop.value = e.matches;
}

onMounted(() => {
  if (typeof window !== "undefined") {
    mediaQuery = window.matchMedia("(min-width: 768px)");
    isDesktop.value = mediaQuery.matches;
    mediaQuery.addEventListener("change", onMediaChange);
  }
  const tab = parseTabQuery(route.query.tab);
  if (tab) {
    activePage.value = tab;
    mobileAtRoot.value = false;
  }
  void credits.fetch();
  void auth.refreshUser().catch(() => {});
});

watch(
  () => route.query.tab,
  (raw) => {
    const tab = parseTabQuery(raw);
    if (tab) {
      activePage.value = tab;
      mobileAtRoot.value = false;
    }
  },
);

const desktopShell = isDesktopShell();
let chromeBackToken: number | null = null;

watch(
  () => activePage.value,
  (page) => {
    if (!desktopShell) return;
    chromeBackToken = setChromeBack({
      label: page === "password" ? "返回用户信息" : "返回对话",
      run: page === "password" ? goBackFromMobilePage : goBackToChat,
    });
  },
  { immediate: true },
);

onBeforeUnmount(() => {
  mediaQuery?.removeEventListener("change", onMediaChange);
  if (chromeBackToken !== null) clearChromeBack(chromeBackToken);
});

const showMobileMenu = computed(() => !isDesktop.value && mobileAtRoot.value);

function selectMainPage(page: SettingsTab) {
  activePage.value = page;
  mobileAtRoot.value = false;
  if (parseTabQuery(route.query.tab) !== page) {
    void router.replace({ query: { ...route.query, tab: page } });
  }
}

function openPasswordPage() {
  activePage.value = "password";
  mobileAtRoot.value = false;
}

function goBackFromMobilePage() {
  if (activePage.value === "password") {
    activePage.value = "profile";
  } else {
    mobileAtRoot.value = true;
  }
}

const themeOptions: { value: ThemePreference; label: string }[] = [
  { value: "system", label: "跟随系统" },
  { value: "light", label: "浅色" },
  { value: "dark", label: "深色" },
];

const navItems: { key: SettingsTab; label: string; desc: string }[] = [
  { key: "profile", label: "用户信息", desc: "头像、个人资料与隐私上下文" },
  { key: "library", label: "资料库", desc: "统一管理全部聊天文件与 AI 产出" },
  { key: "memory", label: "长期记忆", desc: "记忆开关、待确认与条目管理" },
  { key: "skills", label: "技能管理", desc: "内置、自定义与 GitHub 技能" },
  { key: "mcp", label: "外部 MCP", desc: "接入远程 HTTP/SSE MCP 工具与审批策略" },
  { key: "membership", label: "会员与额度", desc: "当前档位、用量与兑换码" },
  { key: "persona", label: "专属助手", desc: "助手头像、昵称与人设风格" },
  { key: "devices", label: "登录设备", desc: "管理活跃会话与设备安全" },
  { key: "feedback", label: "反馈与评价", desc: "产品满意度评价与 AI 正向点赞设置" },
];

const assistantProfileOpen = ref(false);
const assistantNameDisplay = computed(() => auth.user?.assistant_name?.trim() || "Whitz");
const assistantAvatarUrl = computed(() => auth.user?.assistant_avatar_url ?? null);
const assistantAvatarLoadFailed = ref(false);
watch(assistantAvatarUrl, () => {
  assistantAvatarLoadFailed.value = false;
});

const pageTitle = computed(() => {
  if (activePage.value === "password") return "修改密码";
  if (activePage.value === "devices") return "登录设备管理";
  return navItems.find((n) => n.key === activePage.value)?.label ?? "用户信息";
});

const initials = computed(() => {
  const name = auth.user?.display_name?.trim();
  if (name) return Array.from(name)[0]?.toUpperCase() ?? "U";
  return auth.user?.email?.slice(0, 1).toUpperCase() ?? "U";
});

const joinedAt = computed(() => {
  if (!auth.user?.created_at) return "—";
  return new Date(auth.user.created_at).toLocaleDateString();
});

const tierBadgeClass = computed(() => {
  if (credits.tier === "pro") return "bg-primary text-primary-fg";
  if (credits.tier === "plus") return "bg-active text-fg";
  return "bg-surface text-fg-muted";
});

function goBackToChat() {
  const id = conversations.current?.id;
  if (id) {
    void router.push({ name: "chat-conversation", params: { id } });
  } else {
    void router.push({ name: "chat" });
  }
}

const logoutModalOpen = ref(false);
const loggingOut = ref(false);

async function confirmLogout() {
  loggingOut.value = true;
  try {
    await auth.logout();
    await router.push("/login");
  } finally {
    loggingOut.value = false;
    logoutModalOpen.value = false;
  }
}

// Avatar upload & 1:1 crop
const avatarFileInput = ref<HTMLInputElement | null>(null);
const cropModalOpen = ref(false);
const pendingAvatarFile = ref<File | null>(null);
const avatarLoadFailed = ref(false);
const avatarDeleting = ref(false);
const avatarFeedback = ref<string | null>(null);

watch(
  () => auth.user?.avatar_url,
  () => {
    avatarLoadFailed.value = false;
  },
);

function triggerAvatarPick() {
  avatarFeedback.value = null;
  avatarFileInput.value?.click();
}

function onAvatarFileChange(e: Event) {
  const input = e.target as HTMLInputElement;
  const file = input.files?.[0] ?? null;
  input.value = "";
  if (!file) return;
  if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
    avatarFeedback.value = "请选择 PNG、JPEG 或 WebP 格式的图片";
    return;
  }
  pendingAvatarFile.value = file;
  cropModalOpen.value = true;
}

function onAvatarUploaded() {
  avatarFeedback.value = "头像已更新";
}

async function removeAvatar() {
  avatarFeedback.value = null;
  avatarDeleting.value = true;
  try {
    await api.delete("/users/me/avatar");
    await auth.refreshUser();
    avatarFeedback.value = "已移除头像";
  } catch (e: any) {
    avatarFeedback.value = typeof e?.detail?.detail === "string" ? e.detail.detail : (e?.message ?? "移除失败");
  } finally {
    avatarDeleting.value = false;
  }
}

// Profile fields
const PRESET_GENDERS = ["", "男", "女", "保密"] as const;
const languageOptions = [
  { value: "zh-CN", label: "简体中文" },
  { value: "zh-TW", label: "繁體中文" },
  { value: "en-US", label: "English" },
  { value: "ja-JP", label: "日本語" },
];
const timezoneOptions = [
  { value: "Asia/Shanghai", label: "中国标准时间 (UTC+8)" },
  { value: "Asia/Tokyo", label: "东京 (UTC+9)" },
  { value: "Asia/Singapore", label: "新加坡 (UTC+8)" },
  { value: "Europe/London", label: "伦敦 (UTC+0/+1)" },
  { value: "America/New_York", label: "纽约 (UTC-5/-4)" },
  { value: "America/Los_Angeles", label: "洛杉矶 (UTC-8/-7)" },
  { value: "UTC", label: "协调世界时 (UTC)" },
];

const displayName = ref(auth.user?.display_name ?? "");
const genderSelect = ref<string>("");
const customGender = ref("");
const birthday = ref(auth.user?.birthday ?? "");
const occupation = ref(auth.user?.occupation ?? "");
const location = ref(auth.user?.location ?? "");
const phone = ref(auth.user?.phone ?? "");
const website = ref(auth.user?.website ?? "");
const preferredLanguage = ref(auth.user?.preferred_language || "zh-CN");
const timezone = ref(auth.user?.timezone || "Asia/Shanghai");
const preferredImageModelId = ref<string>(auth.user?.preferred_image_model_id || "");
const imageModels = ref<ImageModelItem[]>([]);
const imageDefaultModelId = ref<string | null>(null);
const bio = ref(auth.user?.bio ?? "");

const profileDirty = ref(false);
const profileMsg = ref<string | null>(null);
const profileErr = ref<string | null>(null);
const profileInvalidField = ref<"displayName" | "phone" | "website" | null>(null);
const profileSaving = ref(false);

const displayNameInput = ref<HTMLInputElement | null>(null);
const phoneInput = ref<HTMLInputElement | null>(null);
const websiteInput = ref<HTMLInputElement | null>(null);

function syncGenderFromUser(raw: string | null | undefined) {
  const val = (raw ?? "").trim();
  if (!val) {
    genderSelect.value = "";
    customGender.value = "";
  } else if ((PRESET_GENDERS as readonly string[]).includes(val)) {
    genderSelect.value = val;
    customGender.value = "";
  } else {
    genderSelect.value = "__custom__";
    customGender.value = val;
  }
}

syncGenderFromUser(auth.user?.gender);

watch(
  () => auth.user,
  (u) => {
    if (u && !profileDirty.value) {
      displayName.value = u.display_name ?? "";
      syncGenderFromUser(u.gender);
      birthday.value = u.birthday ?? "";
      occupation.value = u.occupation ?? "";
      location.value = u.location ?? "";
      phone.value = u.phone ?? "";
      website.value = u.website ?? "";
      preferredLanguage.value = u.preferred_language || "zh-CN";
      timezone.value = u.timezone || "Asia/Shanghai";
      preferredImageModelId.value = u.preferred_image_model_id || "";
      bio.value = u.bio ?? "";
    }
  },
);

async function loadImageModels() {
  try {
    const imgData = await api.get<{
      default_model_id: string | null;
      preferred_model_id: string | null;
      items: ImageModelItem[];
    }>("/api/models/image");
    imageModels.value = imgData.items ?? [];
    imageDefaultModelId.value = imgData.default_model_id ?? null;
    if (imgData.preferred_model_id) {
      preferredImageModelId.value = imgData.preferred_model_id;
    }
  } catch {
    // ignore if image models endpoint unavailable
  }
}

onMounted(() => {
  void loadImageModels();
});

function onProfileInput() {
  profileDirty.value = true;
  profileErr.value = null;
  profileMsg.value = null;
  profileInvalidField.value = null;
}

const resolvedGender = computed(() => {
  if (genderSelect.value === "__custom__") return customGender.value.trim();
  return genderSelect.value;
});

async function saveProfile() {
  profileMsg.value = null;
  profileErr.value = null;
  profileInvalidField.value = null;

  const trimmedName = displayName.value.trim();
  const trimmedPhone = phone.value.trim();
  const trimmedWebsite = website.value.trim();

  if (!trimmedName) {
    profileErr.value = "请输入用户名";
    profileInvalidField.value = "displayName";
    displayNameInput.value?.focus();
    return;
  }
  if (trimmedName.includes("@")) {
    profileErr.value = "用户名不能包含 @ 符号";
    profileInvalidField.value = "displayName";
    displayNameInput.value?.focus();
    return;
  }
  if (trimmedPhone && !/^[+\d\s\-()]{5,32}$/.test(trimmedPhone)) {
    profileErr.value = "请输入有效的联系电话";
    profileInvalidField.value = "phone";
    phoneInput.value?.focus();
    return;
  }
  if (trimmedWebsite && !(trimmedWebsite.startsWith("https://") || trimmedWebsite.startsWith("http://"))) {
    profileErr.value = "个人主页需以 http:// 或 https:// 开头";
    profileInvalidField.value = "website";
    websiteInput.value?.focus();
    return;
  }

  profileSaving.value = true;
  try {
    await api.patch("/users/me", {
      display_name: trimmedName,
      gender: resolvedGender.value || null,
      birthday: birthday.value || null,
      occupation: occupation.value.trim() || null,
      location: location.value.trim() || null,
      phone: trimmedPhone || null,
      website: trimmedWebsite || null,
      preferred_language: preferredLanguage.value || "zh-CN",
      timezone: timezone.value || "Asia/Shanghai",
      preferred_image_model_id: preferredImageModelId.value || null,
      bio: bio.value.trim(),
    });
    await auth.refreshUser();
    displayName.value = trimmedName;
    phone.value = trimmedPhone;
    website.value = trimmedWebsite;
    occupation.value = occupation.value.trim();
    location.value = location.value.trim();
    bio.value = bio.value.trim();
    profileDirty.value = false;
    profileMsg.value = "个人资料已保存";
  } catch (e: any) {
    profileErr.value = typeof e?.detail?.detail === "string" ? e.detail.detail : (e?.message ?? "保存失败");
    displayNameInput.value?.focus();
  } finally {
    profileSaving.value = false;
  }
}

// Password sub-page
const oldPassword = ref("");
const newPassword = ref("");
const confirmPassword = ref("");
const showPasswords = ref(false);
const pwdMsg = ref<string | null>(null);
const pwdErr = ref<string | null>(null);
const pwdInvalidField = ref<"old" | "new" | "confirm" | null>(null);
const pwdSaving = ref(false);

const oldPwdInput = ref<HTMLInputElement | null>(null);
const newPwdInput = ref<HTMLInputElement | null>(null);
const confirmPwdInput = ref<HTMLInputElement | null>(null);

function clearPasswordError() {
  pwdErr.value = null;
  pwdMsg.value = null;
  pwdInvalidField.value = null;
}

function validateNewPasswordBlur() {
  if (newPassword.value && newPassword.value.length < 8) {
    pwdErr.value = "新密码至少需要 8 位字符";
    pwdInvalidField.value = "new";
  }
}

function validateConfirmPasswordBlur() {
  if (confirmPassword.value && newPassword.value && confirmPassword.value !== newPassword.value) {
    pwdErr.value = "两次输入的新密码不一致";
    pwdInvalidField.value = "confirm";
  }
}

async function savePassword() {
  pwdMsg.value = null;
  pwdErr.value = null;
  pwdInvalidField.value = null;

  if (!oldPassword.value) {
    pwdErr.value = "请输入当前密码";
    pwdInvalidField.value = "old";
    oldPwdInput.value?.focus();
    return;
  }
  if (newPassword.value.length < 8) {
    pwdErr.value = "新密码至少需要 8 位字符";
    pwdInvalidField.value = "new";
    newPwdInput.value?.focus();
    return;
  }
  if (newPassword.value !== confirmPassword.value) {
    pwdErr.value = "两次输入的新密码不一致";
    pwdInvalidField.value = "confirm";
    confirmPwdInput.value?.focus();
    return;
  }

  pwdSaving.value = true;
  try {
    await api.put("/users/me/password", { old_password: oldPassword.value, new_password: newPassword.value });
    oldPassword.value = "";
    newPassword.value = "";
    confirmPassword.value = "";
    showPasswords.value = false;
    pwdMsg.value = "密码已更新，其他设备登录已失效";
  } catch (e: any) {
    pwdErr.value = typeof e?.detail?.detail === "string" ? e.detail.detail : (e?.message ?? "修改失败");
    pwdInvalidField.value = "old";
    oldPwdInput.value?.focus();
  } finally {
    pwdSaving.value = false;
  }
}

// Profile context injection toggle + consent modal
const profileContextEnabled = computed(() => Boolean(auth.user?.profile_context_enabled));
const profileContextSaving = ref(false);
const profileContextMsg = ref<string | null>(null);
const profileContextErr = ref<string | null>(null);
const profileConsentModalOpen = ref(false);
const profileConsentErr = ref<string | null>(null);

function formatConsentedAt(value: string | null | undefined): string {
  if (!value) return "";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

function onToggleProfileContext() {
  if (profileContextSaving.value) return;
  profileContextMsg.value = null;
  profileContextErr.value = null;
  profileConsentErr.value = null;
  if (!profileContextEnabled.value) {
    profileConsentModalOpen.value = true;
  } else {
    void disableProfileContext();
  }
}

async function confirmEnableProfileContext() {
  profileContextSaving.value = true;
  profileConsentErr.value = null;
  profileContextMsg.value = null;
  profileContextErr.value = null;
  try {
    await api.patch("/users/me/profile-context", { enabled: true, consent: true });
    await auth.refreshUser();
    profileConsentModalOpen.value = false;
    profileContextMsg.value = "已开启个人资料注入上下文";
  } catch (e: any) {
    profileConsentErr.value = typeof e?.detail?.detail === "string" ? e.detail.detail : (e?.message ?? "开启失败");
  } finally {
    profileContextSaving.value = false;
  }
}

async function disableProfileContext() {
  profileContextSaving.value = true;
  profileContextMsg.value = null;
  profileContextErr.value = null;
  try {
    await api.patch("/users/me/profile-context", { enabled: false, consent: false });
    await auth.refreshUser();
    profileContextMsg.value = "已关闭个人资料注入上下文";
  } catch (e: any) {
    profileContextErr.value = typeof e?.detail?.detail === "string" ? e.detail.detail : (e?.message ?? "关闭失败");
  } finally {
    profileContextSaving.value = false;
  }
}

// Share sensitive-info AI check toggle + billing confirmation modal
const shareSensitiveCheckEnabled = computed(() =>
  Boolean(auth.user?.share_sensitive_check_enabled),
);
const shareSensitiveSaving = ref(false);
const shareSensitiveMsg = ref<string | null>(null);
const shareSensitiveErr = ref<string | null>(null);
const shareSensitiveModalOpen = ref(false);
const shareSensitiveModalErr = ref<string | null>(null);

function onToggleShareSensitiveCheck() {
  if (shareSensitiveSaving.value) return;
  shareSensitiveMsg.value = null;
  shareSensitiveErr.value = null;
  shareSensitiveModalErr.value = null;
  if (!shareSensitiveCheckEnabled.value) {
    shareSensitiveModalOpen.value = true;
  } else {
    void disableShareSensitiveCheck();
  }
}

async function confirmEnableShareSensitiveCheck() {
  shareSensitiveSaving.value = true;
  shareSensitiveModalErr.value = null;
  shareSensitiveMsg.value = null;
  shareSensitiveErr.value = null;
  try {
    await api.put("/users/me/share-sensitive-check", {
      enabled: true,
      acknowledged_billing: true,
    });
    await auth.refreshUser();
    shareSensitiveModalOpen.value = false;
    shareSensitiveMsg.value = "已开启分享前 AI 敏感信息检测";
  } catch (e: any) {
    shareSensitiveModalErr.value =
      typeof e?.detail?.detail === "string" ? e.detail.detail : (e?.message ?? "开启失败");
  } finally {
    shareSensitiveSaving.value = false;
  }
}

async function disableShareSensitiveCheck() {
  shareSensitiveSaving.value = true;
  shareSensitiveMsg.value = null;
  shareSensitiveErr.value = null;
  try {
    await api.put("/users/me/share-sensitive-check", {
      enabled: false,
      acknowledged_billing: false,
    });
    await auth.refreshUser();
    shareSensitiveMsg.value = "已关闭分享前 AI 敏感信息检测";
  } catch (e: any) {
    shareSensitiveErr.value =
      typeof e?.detail?.detail === "string" ? e.detail.detail : (e?.message ?? "关闭失败");
  } finally {
    shareSensitiveSaving.value = false;
  }
}
</script>

<template>
  <div class="settings-touch-target flex h-dvh w-full overflow-hidden bg-canvas text-fg">
    <!-- Hidden file input for avatar upload -->
    <input
      ref="avatarFileInput"
      type="file"
      accept="image/png,image/jpeg,image/webp"
      class="visually-hidden"
      @change="onAvatarFileChange"
    />

    <!-- Desktop Fixed Wide Sidebar (hidden on independent password sub-page) -->
    <aside
      v-if="activePage !== 'password'"
      aria-label="设置导航"
      class="hidden w-[300px] shrink-0 flex-col bg-sidebar p-4 md:flex lg:w-[320px]"
    >
      <!-- Top Back to Chat button (desktop moves this into the title bar) -->
      <div v-if="!desktopShell" class="mb-3 flex items-center justify-between">
        <button
          type="button"
          class="focus-ring inline-flex h-9 items-center gap-1.5 rounded-xl px-2.5 text-[13.5px] font-medium text-fg-muted transition-colors hover:bg-hover/80 hover:text-fg"
          @click="goBackToChat"
        >
          <AppIcon name="chevron-left" class="h-4 w-4" :stroke-width="2.1" />
          <span>返回对话</span>
        </button>
      </div>

      <!-- Theme Switcher in sidebar -->
      <fieldset class="m-0 mb-5 border-0 p-0">
        <legend class="visually-hidden">外观主题</legend>
        <div class="grid grid-cols-3 gap-1 rounded-xl bg-surface p-1 dark:bg-canvas">
          <label
            v-for="opt in themeOptions"
            :key="opt.value"
            class="theme-segment-option flex h-8.5 cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-lg px-2 text-[12.5px] transition-all has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-1 has-[:focus-visible]:outline-accent"
            :class="
              preference === opt.value
                ? 'bg-canvas font-medium text-fg shadow-xs dark:bg-active'
                : 'text-fg-muted hover:text-fg'
            "
          >
            <input
              type="radio"
              name="desktop_theme_preference"
              class="visually-hidden"
              :value="opt.value"
              :checked="preference === opt.value"
              @change="setTheme(opt.value, 'top-left')"
            />
            <AppIcon
              v-if="opt.value === 'system'"
              name="monitor"
              :active="preference === opt.value"
              class="h-3.5 w-3.5 shrink-0"
              :stroke-width="1.85"
            />
            <AppIcon
              v-else-if="opt.value === 'light'"
              name="sun"
              :active="preference === opt.value"
              class="h-3.5 w-3.5 shrink-0"
              :stroke-width="1.85"
            />
            <AppIcon
              v-else
              name="moon"
              :active="preference === opt.value"
              class="h-3.5 w-3.5 shrink-0"
              :stroke-width="1.85"
            />
            <span>{{ opt.label }}</span>
          </label>
        </div>
      </fieldset>

      <!-- User compact card -->
      <div class="mb-4 flex items-center gap-3 rounded-2xl bg-canvas/80 p-3 dark:bg-surface/70">
        <img
          v-if="auth.user?.avatar_url && !avatarLoadFailed"
          :src="auth.user.avatar_url"
          alt=""
          class="h-10 w-10 shrink-0 rounded-full bg-surface object-cover"
          @error="avatarLoadFailed = true"
        />
        <span
          v-else
          class="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-surface text-[14px] font-semibold text-fg dark:bg-active"
          aria-hidden="true"
        >
          {{ initials }}
        </span>
        <div class="min-w-0 flex-1">
          <div class="flex items-center gap-1.5">
            <span class="truncate text-[14px] font-semibold text-fg">{{ auth.user?.display_name || "用户" }}</span>
            <span class="shrink-0 rounded-full px-2 py-0.5 text-[10.5px] font-semibold leading-none" :class="tierBadgeClass">
              {{ credits.tierLabel }}
            </span>
          </div>
          <p class="mt-0.5 truncate text-[12px] text-fg-faint">{{ auth.user?.email }}</p>
        </div>
      </div>

      <!-- Main Section Tabs -->
      <nav v-scrollbar class="custom-scrollbar flex-1 space-y-1.5 overflow-y-auto pr-0.5">
        <button
          v-for="item in navItems"
          :key="item.key"
          type="button"
          class="focus-ring flex w-full items-center gap-3 rounded-2xl px-3.5 py-2.5 text-left transition-colors"
          :class="
            activePage === item.key
              ? 'bg-hover/90 text-fg dark:bg-active'
              : 'text-fg-muted hover:bg-hover/65 hover:text-fg'
          "
          @click="selectMainPage(item.key)"
        >
          <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-canvas/80 text-fg dark:bg-surface">
            <AppIcon v-if="item.key === 'profile'" name="user" :active="activePage === item.key" class="h-4.5 w-4.5" :stroke-width="1.85" />
            <AppIcon v-else-if="item.key === 'library'" name="folder" :active="activePage === item.key" class="h-4.5 w-4.5" :stroke-width="1.85" />
            <AppIcon v-else-if="item.key === 'memory'" name="book" :active="activePage === item.key" class="h-4.5 w-4.5" :stroke-width="1.85" />
            <AppIcon v-else-if="item.key === 'skills'" name="wrench" :active="activePage === item.key" class="h-4.5 w-4.5" :stroke-width="1.85" />
            <AppIcon v-else-if="item.key === 'membership'" name="crown" :active="activePage === item.key" class="h-4.5 w-4.5" :stroke-width="1.85" />
            <AppIcon v-else-if="item.key === 'persona'" name="sparkles" :active="activePage === item.key" class="h-4.5 w-4.5" :stroke-width="1.85" />
            <AppIcon v-else-if="item.key === 'feedback'" name="message-plus" :active="activePage === item.key" class="h-4.5 w-4.5" :stroke-width="1.85" />
            <AppIcon v-else name="monitor" :active="activePage === item.key" class="h-4.5 w-4.5" :stroke-width="1.85" />
          </span>
          <span class="min-w-0 flex-1">
            <span class="block text-[14.5px] font-medium">{{ item.label }}</span>
            <span class="block truncate text-[12px] text-fg-faint">{{ item.desc }}</span>
          </span>
        </button>
      </nav>

      <!-- Sidebar Footer Actions (no top divider) -->
      <div class="mt-4 space-y-1.5 pt-2">
        <a
          v-if="auth.isAdmin && adminUrl"
          :href="adminUrl"
          class="focus-ring flex h-10 w-full items-center gap-2.5 rounded-xl px-3 text-[13.5px] font-medium text-fg-muted transition-colors hover:bg-hover/70 hover:text-fg"
        >
          <AppIcon name="shield" class="h-4 w-4" :stroke-width="1.85" />
          <span>管理后台</span>
        </a>

        <button
          type="button"
          class="focus-ring flex h-10 w-full items-center gap-2.5 rounded-xl px-3 text-[13.5px] font-medium text-danger transition-colors hover:bg-danger-weak"
          @click="logoutModalOpen = true"
        >
          <AppIcon name="logout" class="h-4 w-4" :stroke-width="1.85" />
          <span>退出登录</span>
        </button>
      </div>
    </aside>

    <!-- Mobile Level 1: Settings Root Menu (No sidebar on mobile) -->
    <div
      v-if="showMobileMenu"
      v-scrollbar
      class="custom-scrollbar flex flex-1 flex-col overflow-y-auto bg-canvas [scrollbar-gutter:auto] md:hidden"
    >
      <header class="sticky top-0 z-20 flex h-14 shrink-0 items-center gap-2.5 bg-canvas/90 px-3.5 backdrop-blur-md">
        <button
          type="button"
          class="focus-ring flex h-10 w-10 items-center justify-center rounded-xl text-fg-muted transition-colors hover:bg-hover hover:text-fg"
          aria-label="返回对话"
          @click="goBackToChat"
        >
          <AppIcon name="chevron-left" class="h-5 w-5" :stroke-width="2.1" />
        </button>
        <h1 class="text-[16px] font-semibold text-fg">设置</h1>
      </header>

      <div class="flex flex-1 flex-col gap-4 px-4 pb-6 pt-2">
        <!-- First row: 3-way Theme Switcher -->
        <fieldset class="m-0 border-0 p-0">
          <legend class="visually-hidden">外观主题</legend>
          <div class="grid grid-cols-3 gap-1 rounded-2xl bg-surface p-1">
            <label
              v-for="opt in themeOptions"
              :key="opt.value"
              class="theme-segment-option flex h-10 cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-xl px-2 text-[13px] transition-all has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-1 has-[:focus-visible]:outline-accent"
              :class="
                preference === opt.value
                  ? 'bg-canvas font-medium text-fg shadow-xs dark:bg-active'
                  : 'text-fg-muted hover:text-fg'
              "
            >
              <input
                type="radio"
                name="mobile_theme_preference"
                class="visually-hidden"
                :value="opt.value"
                :checked="preference === opt.value"
                @change="setTheme(opt.value, 'top-left')"
              />
              <span>{{ opt.label }}</span>
            </label>
          </div>
        </fieldset>

        <!-- Account brief -->
        <div class="flex items-center gap-3 rounded-2xl bg-sidebar p-3.5 dark:bg-surface">
          <img
            v-if="auth.user?.avatar_url && !avatarLoadFailed"
            :src="auth.user.avatar_url"
            alt=""
            class="h-12 w-12 shrink-0 rounded-full bg-surface object-cover"
            @error="avatarLoadFailed = true"
          />
          <span
            v-else
            class="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-surface text-[16px] font-semibold text-fg dark:bg-active"
            aria-hidden="true"
          >
            {{ initials }}
          </span>
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-1.5">
              <span class="truncate text-[15px] font-semibold text-fg">{{ auth.user?.display_name || "用户" }}</span>
              <span class="shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold leading-none" :class="tierBadgeClass">
                {{ credits.tierLabel }}
              </span>
            </div>
            <p class="mt-0.5 truncate text-[12.5px] text-fg-faint">{{ auth.user?.email }}</p>
          </div>
        </div>

        <!-- Level 1 menu entries -->
        <nav aria-label="设置分类" class="space-y-2">
          <button
            v-for="item in navItems"
            :key="item.key"
            type="button"
            class="focus-ring flex w-full items-center gap-3 rounded-2xl bg-sidebar px-4 py-3.5 text-left transition-colors active:bg-hover dark:bg-surface"
            @click="selectMainPage(item.key)"
          >
            <span class="min-w-0 flex-1">
              <span class="block text-[15px] font-medium text-fg">{{ item.label }}</span>
              <span class="mt-0.5 block truncate text-[12.5px] text-fg-faint">{{ item.desc }}</span>
            </span>
            <AppIcon name="chevron-right" class="h-4.5 w-4.5 shrink-0 text-fg-faint" :stroke-width="2" />
          </button>
        </nav>

        <div class="mt-auto space-y-2 pt-3">
          <a
            v-if="auth.isAdmin && adminUrl"
            :href="adminUrl"
            class="focus-ring flex h-11 w-full items-center justify-center rounded-2xl bg-sidebar text-[14px] font-medium text-fg-muted transition-colors hover:bg-hover dark:bg-surface"
          >
            管理后台
          </a>
          <button
            type="button"
            class="focus-ring flex h-11 w-full items-center justify-center rounded-2xl bg-danger-weak text-[14px] font-medium text-danger transition-opacity hover:opacity-90"
            @click="logoutModalOpen = true"
          >
            退出登录
          </button>
        </div>
      </div>
    </div>

    <!-- Main Content Area (Desktop right pane OR Mobile Level 2 sub-page) -->
    <main
      v-else
      class="flex min-w-0 flex-1 flex-col overflow-hidden bg-canvas"
    >
      <!-- Mobile Level 2 Sticky Header with Back Button -->
      <header class="sticky top-0 z-20 flex h-14 shrink-0 items-center gap-2.5 bg-canvas/90 px-3.5 backdrop-blur-md md:hidden">
        <button
          type="button"
          class="focus-ring flex h-10 w-10 items-center justify-center rounded-xl text-fg-muted transition-colors hover:bg-hover hover:text-fg"
          :aria-label="activePage === 'password' ? '返回用户信息' : '返回设置'"
          @click="goBackFromMobilePage"
        >
          <AppIcon name="chevron-left" class="h-5 w-5" :stroke-width="2.1" />
        </button>
        <h1 class="truncate text-[16px] font-semibold text-fg">{{ pageTitle }}</h1>
      </header>

      <div v-scrollbar class="custom-scrollbar flex-1 overflow-y-auto px-4 pb-8 pt-3 [scrollbar-gutter:auto] md:px-8 md:py-7 lg:px-10">
        <!-- Page 1: Profile -->
        <div v-if="activePage === 'profile'" class="w-full space-y-5">
          <div class="hidden md:block">
            <h1 class="text-[20px] font-semibold tracking-tight text-fg">用户信息</h1>
            <p class="mt-1 text-[13.5px] text-fg-muted">点击头像更换照片，完善你的个人资料与账号安全设置。</p>
          </div>

          <!-- Avatar & Identity Card (click avatar to upload) -->
          <section class="flex flex-col gap-4 rounded-[24px] bg-sidebar p-5 sm:flex-row sm:items-center dark:bg-surface">
            <div class="flex items-center gap-4">
              <button
                type="button"
                class="focus-ring group relative h-16 w-16 shrink-0 overflow-hidden rounded-full ring-1 ring-line transition-transform active:scale-95"
                aria-label="点击上传或更换头像"
                title="点击更换头像"
                @click="triggerAvatarPick"
              >
                <img
                  v-if="auth.user?.avatar_url && !avatarLoadFailed"
                  :src="auth.user.avatar_url"
                  alt=""
                  class="h-full w-full bg-surface object-cover"
                  @error="avatarLoadFailed = true"
                />
                <span
                  v-else
                  class="flex h-full w-full items-center justify-center bg-surface text-[20px] font-semibold text-fg dark:bg-active"
                  aria-hidden="true"
                >
                  {{ initials }}
                </span>
                <span
                  class="absolute inset-0 flex items-center justify-center bg-black/45 text-white opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100"
                  aria-hidden="true"
                >
                  <AppIcon name="camera" class="h-5 w-5 scale-90 transition-transform duration-200 group-hover:scale-100" :stroke-width="1.9" />
                </span>
              </button>

              <div class="min-w-0">
                <div class="flex flex-wrap items-center gap-1.5">
                  <span class="truncate text-[15.5px] font-semibold text-fg">{{ auth.user?.display_name }}</span>
                  <BaseBadge v-if="auth.user?.email_verified_at" tone="green">已验证</BaseBadge>
                  <BaseBadge v-if="auth.isAdmin" tone="brand">管理员</BaseBadge>
                </div>
                <p class="mt-0.5 truncate text-[13px] text-fg-muted">{{ auth.user?.email }}</p>
                <p class="mt-0.5 text-[12px] text-fg-faint">注册于 {{ joinedAt }}</p>
              </div>
            </div>

            <div class="flex flex-wrap items-center gap-2 sm:ml-auto">
              <BaseButton
                v-if="auth.user?.avatar_url"
                variant="ghost"
                size="sm"
                rounded="full"
                :loading="avatarDeleting"
                @click="removeAvatar"
              >
                移除头像
              </BaseButton>
              <span v-if="avatarFeedback" role="status" class="text-[12px] text-fg-muted">
                {{ avatarFeedback }}
              </span>
            </div>
          </section>

          <!-- Extended Profile Form -->
          <form
            method="POST"
            action="/api/users/me"
            aria-label="个人资料"
            class="rounded-[24px] bg-sidebar p-5 dark:bg-surface"
            @submit.prevent="saveProfile"
          >
            <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
              <div class="min-w-0">
                <label for="settings-display-name" class="mb-1.5 block text-[13px] font-medium text-fg-muted">
                  用户名（可用于登录，全局唯一）
                </label>
                <input
                  id="settings-display-name"
                  ref="displayNameInput"
                  v-model="displayName"
                  name="display_name"
                  type="text"
                  maxlength="80"
                  autocomplete="username"
                  autocorrect="off"
                  autocapitalize="none"
                  :spellcheck="false"
                  enterkeyhint="next"
                  placeholder="设置唯一用户名"
                  :aria-invalid="profileInvalidField === 'displayName' ? 'true' : undefined"
                  class="focus-ring h-10 w-full rounded-xl border bg-canvas px-3.5 text-[14px] text-fg transition-colors placeholder:text-fg-faint hover:border-line-strong"
                  :class="profileInvalidField === 'displayName' ? 'border-danger' : 'border-line/80'"
                  @input="onProfileInput"
                />
              </div>

              <div class="min-w-0">
                <label for="settings-gender" class="mb-1.5 block text-[13px] font-medium text-fg-muted">性别</label>
                <div class="flex gap-2">
                  <select
                    id="settings-gender"
                    v-model="genderSelect"
                    name="gender"
                    class="focus-ring h-10 min-w-0 flex-1 rounded-xl border border-line/80 bg-canvas px-3 text-[14px] text-fg transition-colors hover:border-line-strong"
                    @change="onProfileInput"
                  >
                    <option value="">未设置</option>
                    <option value="男">男</option>
                    <option value="女">女</option>
                    <option value="保密">保密</option>
                    <option value="__custom__">自定义…</option>
                  </select>
                  <input
                    v-if="genderSelect === '__custom__'"
                    v-model="customGender"
                    type="text"
                    maxlength="40"
                    aria-label="自定义性别"
                    placeholder="输入自定义性别"
                    class="focus-ring h-10 min-w-0 flex-1 rounded-xl border border-line/80 bg-canvas px-3 text-[14px] text-fg transition-colors placeholder:text-fg-faint hover:border-line-strong"
                    @input="onProfileInput"
                  />
                </div>
              </div>

              <div class="min-w-0">
                <label for="settings-birthday" class="mb-1.5 block text-[13px] font-medium text-fg-muted">生日</label>
                <input
                  id="settings-birthday"
                  v-model="birthday"
                  name="birthday"
                  type="date"
                  autocomplete="bday"
                  class="focus-ring h-10 w-full rounded-xl border border-line/80 bg-canvas px-3.5 text-[14px] text-fg transition-colors hover:border-line-strong"
                  @input="onProfileInput"
                />
              </div>

              <div class="min-w-0">
                <label for="settings-occupation" class="mb-1.5 block text-[13px] font-medium text-fg-muted">
                  职业 / 头衔
                </label>
                <input
                  id="settings-occupation"
                  v-model="occupation"
                  name="occupation"
                  type="text"
                  maxlength="80"
                  autocomplete="organization-title"
                  enterkeyhint="next"
                  placeholder="例如：产品经理 / 工程师"
                  class="focus-ring h-10 w-full rounded-xl border border-line/80 bg-canvas px-3.5 text-[14px] text-fg transition-colors placeholder:text-fg-faint hover:border-line-strong"
                  @input="onProfileInput"
                />
              </div>

              <div class="min-w-0">
                <label for="settings-location" class="mb-1.5 block text-[13px] font-medium text-fg-muted">所在地区</label>
                <input
                  id="settings-location"
                  v-model="location"
                  name="location"
                  type="text"
                  maxlength="80"
                  autocomplete="address-level2"
                  enterkeyhint="next"
                  placeholder="例如：上海 / 北京"
                  class="focus-ring h-10 w-full rounded-xl border border-line/80 bg-canvas px-3.5 text-[14px] text-fg transition-colors placeholder:text-fg-faint hover:border-line-strong"
                  @input="onProfileInput"
                />
              </div>

              <div class="min-w-0">
                <label for="settings-phone" class="mb-1.5 block text-[13px] font-medium text-fg-muted">联系电话</label>
                <input
                  id="settings-phone"
                  ref="phoneInput"
                  v-model="phone"
                  name="phone"
                  type="tel"
                  maxlength="32"
                  autocomplete="tel"
                  inputmode="tel"
                  enterkeyhint="next"
                  placeholder="+86 138 0000 0000"
                  :aria-invalid="profileInvalidField === 'phone' ? 'true' : undefined"
                  class="focus-ring h-10 w-full rounded-xl border bg-canvas px-3.5 text-[14px] text-fg transition-colors placeholder:text-fg-faint hover:border-line-strong"
                  :class="profileInvalidField === 'phone' ? 'border-danger' : 'border-line/80'"
                  @input="onProfileInput"
                />
              </div>

              <div class="min-w-0">
                <label for="settings-website" class="mb-1.5 block text-[13px] font-medium text-fg-muted">个人主页</label>
                <input
                  id="settings-website"
                  ref="websiteInput"
                  v-model="website"
                  name="website"
                  type="url"
                  maxlength="255"
                  autocomplete="url"
                  autocorrect="off"
                  autocapitalize="none"
                  :spellcheck="false"
                  enterkeyhint="next"
                  placeholder="https://example.com"
                  :aria-invalid="profileInvalidField === 'website' ? 'true' : undefined"
                  class="focus-ring h-10 w-full rounded-xl border bg-canvas px-3.5 text-[14px] text-fg transition-colors placeholder:text-fg-faint hover:border-line-strong"
                  :class="profileInvalidField === 'website' ? 'border-danger' : 'border-line/80'"
                  @input="onProfileInput"
                />
              </div>

              <div class="min-w-0">
                <label for="settings-language" class="mb-1.5 block text-[13px] font-medium text-fg-muted">偏好语言</label>
                <select
                  id="settings-language"
                  v-model="preferredLanguage"
                  name="preferred_language"
                  class="focus-ring h-10 w-full rounded-xl border border-line/80 bg-canvas px-3 text-[14px] text-fg transition-colors hover:border-line-strong"
                  @change="onProfileInput"
                >
                  <option v-for="lang in languageOptions" :key="lang.value" :value="lang.value">{{ lang.label }}</option>
                </select>
              </div>

              <div class="min-w-0">
                <label for="settings-timezone" class="mb-1.5 block text-[13px] font-medium text-fg-muted">时区</label>
                <select
                  id="settings-timezone"
                  v-model="timezone"
                  name="timezone"
                  class="focus-ring h-10 w-full rounded-xl border border-line/80 bg-canvas px-3 text-[14px] text-fg transition-colors hover:border-line-strong"
                  @change="onProfileInput"
                >
                  <option v-for="tz in timezoneOptions" :key="tz.value" :value="tz.value">{{ tz.label }}</option>
                </select>
              </div>

              <div v-if="imageModels.length" class="col-span-full min-w-0">
                <label for="settings-image-model" class="mb-1.5 block text-[13px] font-medium text-fg-muted">
                  默认生图模型
                </label>
                <select
                  id="settings-image-model"
                  v-model="preferredImageModelId"
                  name="preferred_image_model_id"
                  class="focus-ring h-10 w-full rounded-xl border border-line/80 bg-canvas px-3 text-[14px] text-fg transition-colors hover:border-line-strong"
                  @change="onProfileInput"
                >
                  <option value="">跟随系统默认</option>
                  <option
                    v-for="m in imageModels"
                    :key="m.id"
                    :value="m.id"
                    :disabled="!m.accessible"
                  >
                    {{ m.display_name }}（{{ m.credits_per_image }} 积分/次{{ !m.accessible ? ` · 需 ${m.min_tier.toUpperCase()} 会员` : "" }}）
                  </option>
                </select>
                <p class="mt-1 text-[12px] text-fg-faint">
                  对话中触发图片生成时将使用此处选定的模型，主页无需额外选择。
                </p>
              </div>

              <div class="col-span-full min-w-0">
                <div class="mb-1.5 flex items-center justify-between gap-2">
                  <label for="settings-bio" class="text-[13px] font-medium text-fg-muted">个人简介</label>
                  <span class="text-[12px] tabular-nums text-fg-faint">{{ bio.length }} / 300</span>
                </div>
                <textarea
                  id="settings-bio"
                  v-model="bio"
                  name="bio"
                  rows="3"
                  maxlength="300"
                  placeholder="介绍一下你自己、专业背景或常用工作流…"
                  class="focus-ring w-full resize-y rounded-xl border border-line/80 bg-canvas px-3.5 py-2.5 text-[14px] leading-relaxed text-fg transition-colors placeholder:text-fg-faint hover:border-line-strong"
                  @input="onProfileInput"
                />
              </div>
            </div>

            <div class="mt-4 flex items-center justify-between gap-3">
              <div class="min-w-0 flex-1">
                <p v-if="profileErr" role="alert" class="text-[13px] text-danger">{{ profileErr }}</p>
                <p v-else-if="profileMsg" role="status" aria-live="polite" class="text-[13px] text-success">
                  {{ profileMsg }}
                </p>
              </div>
              <BaseButton type="submit" rounded="full" :loading="profileSaving" class="shrink-0">保存资料</BaseButton>
            </div>
          </form>

          <!-- Profile Context Injection Switch Card -->
          <section class="rounded-[24px] bg-sidebar p-5 dark:bg-surface">
            <div class="flex items-start justify-between gap-4">
              <div class="min-w-0">
                <div class="flex flex-wrap items-center gap-2">
                  <h2 class="text-[15px] font-semibold text-fg">个人资料注入上下文</h2>
                  <BaseBadge :tone="profileContextEnabled ? 'green' : 'gray'">
                    {{ profileContextEnabled ? "已开启" : "未开启" }}
                  </BaseBadge>
                </div>
                <p class="mt-1 text-[13px] leading-relaxed text-fg-muted">
                  允许 AI 助理在对话中参考你的用户名、语言偏好、时区、职业、所在地区、性别与个人简介，提供更贴合个人背景的回复。邮箱、手机号、生日等敏感隐私绝不会被注入。
                </p>
                <p
                  v-if="profileContextEnabled && auth.user?.profile_context_consented_at"
                  class="mt-1 text-[12px] text-fg-faint"
                >
                  授权时间：{{ formatConsentedAt(auth.user.profile_context_consented_at) }}
                </p>
              </div>

              <button
                type="button"
                role="switch"
                :aria-checked="profileContextEnabled"
                aria-label="个人资料注入上下文"
                :disabled="profileContextSaving"
                class="focus-ring relative mt-0.5 inline-flex h-7 w-12 shrink-0 cursor-pointer items-center rounded-full p-0.5 transition-colors disabled:cursor-not-allowed disabled:opacity-50"
                :class="profileContextEnabled ? 'bg-primary' : 'bg-line-strong'"
                @click="onToggleProfileContext"
              >
                <span
                  class="h-6 w-6 rounded-full bg-canvas shadow-xs transition-transform"
                  :class="profileContextEnabled ? 'translate-x-5' : 'translate-x-0'"
                />
              </button>
            </div>

            <p v-if="profileContextErr" role="alert" class="mt-2.5 text-[12.5px] text-danger">
              {{ profileContextErr }}
            </p>
            <p v-else-if="profileContextMsg" role="status" aria-live="polite" class="mt-2.5 text-[12.5px] text-success">
              {{ profileContextMsg }}
            </p>
          </section>

          <!-- Share Sensitive Info AI Check Switch Card -->
          <section class="rounded-[24px] bg-sidebar p-5 dark:bg-surface">
            <div class="flex items-start justify-between gap-4">
              <div class="min-w-0">
                <div class="flex flex-wrap items-center gap-2">
                  <h2 class="text-[15px] font-semibold text-fg">分享前 AI 敏感信息检测</h2>
                  <BaseBadge :tone="shareSensitiveCheckEnabled ? 'green' : 'gray'">
                    {{ shareSensitiveCheckEnabled ? "已开启" : "未开启" }}
                  </BaseBadge>
                </div>
                <p class="mt-1 text-[13px] leading-relaxed text-fg-muted">
                  手动开启后，每次生成对话只读分享链接前，系统会将已勾选的上下文打包交由 AI 识别是否存在隐私、密钥凭据或风险内容并给出提示（会产生额外模型计费）。
                </p>
              </div>

              <button
                type="button"
                role="switch"
                :aria-checked="shareSensitiveCheckEnabled"
                aria-label="分享前 AI 敏感信息检测"
                :disabled="shareSensitiveSaving"
                class="focus-ring relative mt-0.5 inline-flex h-7 w-12 shrink-0 cursor-pointer items-center rounded-full p-0.5 transition-colors disabled:cursor-not-allowed disabled:opacity-50"
                :class="shareSensitiveCheckEnabled ? 'bg-primary' : 'bg-line-strong'"
                @click="onToggleShareSensitiveCheck"
              >
                <span
                  class="h-6 w-6 rounded-full bg-canvas shadow-xs transition-transform"
                  :class="shareSensitiveCheckEnabled ? 'translate-x-5' : 'translate-x-0'"
                />
              </button>
            </div>

            <p v-if="shareSensitiveErr" role="alert" class="mt-2.5 text-[12.5px] text-danger">
              {{ shareSensitiveErr }}
            </p>
            <p v-else-if="shareSensitiveMsg" role="status" aria-live="polite" class="mt-2.5 text-[12.5px] text-success">
              {{ shareSensitiveMsg }}
            </p>
          </section>

          <!-- Login Devices entry -> Devices tab -->
          <section class="flex items-center justify-between gap-4 rounded-[24px] bg-sidebar p-5 dark:bg-surface">
            <div class="min-w-0">
              <h2 class="text-[15px] font-semibold text-fg">登录设备管理</h2>
              <p class="mt-0.5 text-[13px] text-fg-muted">查看当前登录的浏览器与终端会话，支持远程下线异常或闲置设备。</p>
            </div>
            <BaseButton variant="secondary" rounded="full" class="shrink-0" @click="selectMainPage('devices')">
              <span>管理设备</span>
              <AppIcon name="chevron-right" class="h-4 w-4" :stroke-width="2" />
            </BaseButton>
          </section>

          <!-- Security entry -> independent Password sub-page -->
          <section class="flex items-center justify-between gap-4 rounded-[24px] bg-sidebar p-5 dark:bg-surface">
            <div class="min-w-0">
              <h2 class="text-[15px] font-semibold text-fg">账号安全 · 修改密码</h2>
              <p class="mt-0.5 text-[13px] text-fg-muted">定期更新密码以保障账号安全，修改后其他设备将自动下线。</p>
            </div>
            <BaseButton variant="secondary" rounded="full" class="shrink-0" @click="openPasswordPage">
              <span>修改密码</span>
              <AppIcon name="chevron-right" class="h-4 w-4" :stroke-width="2" />
            </BaseButton>
          </section>
        </div>

        <!-- Sub-page under Profile: Password (with Back Button) -->
        <div v-else-if="activePage === 'password'" class="w-full space-y-5">
          <div class="hidden items-center gap-3 md:flex">
            <button
              v-if="!desktopShell"
              type="button"
              class="focus-ring inline-flex h-9 items-center gap-1.5 rounded-full bg-sidebar px-3.5 text-[13.5px] font-medium text-fg-muted transition-colors hover:bg-hover hover:text-fg dark:bg-surface"
              @click="activePage = 'profile'"
            >
              <AppIcon name="chevron-left" class="h-4 w-4" :stroke-width="2.1" />
              <span>返回用户信息</span>
            </button>
            <h1 class="text-[20px] font-semibold tracking-tight text-fg">修改密码</h1>
          </div>

          <form
            method="POST"
            action="/api/users/me/password"
            aria-label="修改密码"
            class="rounded-[24px] bg-sidebar p-5 sm:p-6 dark:bg-surface"
            @submit.prevent="savePassword"
          >
            <input
              type="email"
              name="username"
              :value="auth.user?.email ?? ''"
              autocomplete="username"
              tabindex="-1"
              aria-hidden="true"
              class="visually-hidden"
            />

            <div class="mb-4 flex items-center justify-between gap-2">
              <p class="text-[13.5px] text-fg-muted">修改密码后，其他已登录设备的会话将立即失效。</p>
              <button
                type="button"
                class="focus-ring inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg px-2.5 text-[12.5px] font-medium text-fg-muted transition-colors hover:bg-hover hover:text-fg"
                :aria-pressed="showPasswords"
                @click="showPasswords = !showPasswords"
              >
                <span>{{ showPasswords ? "隐藏密码" : "显示密码" }}</span>
              </button>
            </div>

            <div class="grid grid-cols-1 gap-4 md:grid-cols-3">
              <div class="min-w-0">
                <label for="settings-old-password" class="mb-1.5 block text-[13px] font-medium text-fg-muted">
                  当前密码
                </label>
                <input
                  id="settings-old-password"
                  ref="oldPwdInput"
                  v-model="oldPassword"
                  name="old_password"
                  :type="showPasswords ? 'text' : 'password'"
                  autocomplete="current-password"
                  enterkeyhint="next"
                  placeholder="输入当前密码"
                  :aria-invalid="pwdInvalidField === 'old' ? 'true' : undefined"
                  class="focus-ring h-10 w-full rounded-xl border bg-canvas px-3.5 text-[14px] text-fg transition-colors placeholder:text-fg-faint hover:border-line-strong"
                  :class="pwdInvalidField === 'old' ? 'border-danger' : 'border-line/80'"
                  @input="clearPasswordError"
                />
              </div>

              <div class="min-w-0">
                <label for="settings-new-password" class="mb-1.5 block text-[13px] font-medium text-fg-muted">
                  新密码（至少 8 位）
                </label>
                <input
                  id="settings-new-password"
                  ref="newPwdInput"
                  v-model="newPassword"
                  name="new_password"
                  :type="showPasswords ? 'text' : 'password'"
                  minlength="8"
                  maxlength="128"
                  autocomplete="new-password"
                  enterkeyhint="next"
                  placeholder="设置新密码"
                  :aria-invalid="pwdInvalidField === 'new' ? 'true' : undefined"
                  class="focus-ring h-10 w-full rounded-xl border bg-canvas px-3.5 text-[14px] text-fg transition-colors placeholder:text-fg-faint hover:border-line-strong"
                  :class="pwdInvalidField === 'new' ? 'border-danger' : 'border-line/80'"
                  @input="clearPasswordError"
                  @blur="validateNewPasswordBlur"
                />
              </div>

              <div class="min-w-0">
                <label for="settings-confirm-password" class="mb-1.5 block text-[13px] font-medium text-fg-muted">
                  确认新密码
                </label>
                <input
                  id="settings-confirm-password"
                  ref="confirmPwdInput"
                  v-model="confirmPassword"
                  name="confirm_password"
                  :type="showPasswords ? 'text' : 'password'"
                  minlength="8"
                  maxlength="128"
                  autocomplete="new-password"
                  enterkeyhint="done"
                  placeholder="再次输入新密码"
                  :aria-invalid="pwdInvalidField === 'confirm' ? 'true' : undefined"
                  class="focus-ring h-10 w-full rounded-xl border bg-canvas px-3.5 text-[14px] text-fg transition-colors placeholder:text-fg-faint hover:border-line-strong"
                  :class="pwdInvalidField === 'confirm' ? 'border-danger' : 'border-line/80'"
                  @input="clearPasswordError"
                  @blur="validateConfirmPasswordBlur"
                />
              </div>
            </div>

            <div class="mt-5 flex items-center justify-between gap-3">
              <div class="min-w-0 flex-1">
                <p v-if="pwdErr" role="alert" class="text-[13px] text-danger">{{ pwdErr }}</p>
                <p v-else-if="pwdMsg" role="status" aria-live="polite" class="text-[13px] text-success">{{ pwdMsg }}</p>
              </div>
              <BaseButton type="submit" rounded="full" :loading="pwdSaving" class="shrink-0">更新密码</BaseButton>
            </div>
          </form>
        </div>

        <!-- Page 2: Library -->
        <div v-else-if="activePage === 'library'" class="w-full space-y-5">
          <div class="hidden md:block">
            <h1 class="text-[20px] font-semibold tracking-tight text-fg">资料库</h1>
            <p class="mt-1 text-[13.5px] text-fg-muted">集中管理主聊天与旁聊中的所有上传文件与 AI 产出，所有文件默认全局可参考。</p>
          </div>
          <LibraryPanel />
        </div>

        <!-- Page 3: Long-Term Memory -->
        <div v-else-if="activePage === 'memory'" class="w-full space-y-5">
          <div class="hidden md:block">
            <h1 class="text-[20px] font-semibold tracking-tight text-fg">长期记忆</h1>
            <p class="mt-1 text-[13.5px] text-fg-muted">管理长期记忆开关、待确认写入提议，以及助理笔记与个人偏好条目。</p>
          </div>
          <MemoryPanel />
        </div>

        <!-- Page 4: Skills Management -->
        <div v-else-if="activePage === 'skills'" class="w-full space-y-5">
          <div class="hidden md:block">
            <h1 class="text-[20px] font-semibold tracking-tight text-fg">技能管理</h1>
            <p class="mt-1 text-[13.5px] text-fg-muted">管理内置技能、编写自定义技能，或从 GitHub 仓库预览并安全安装技能。</p>
          </div>
          <SkillsPanel />
        </div>

        <!-- Page 4.5: External Remote MCP -->
        <div v-else-if="activePage === 'mcp'" class="w-full space-y-5">
          <div class="hidden md:block">
            <h1 class="text-[20px] font-semibold tracking-tight text-fg">外部 MCP 服务</h1>
            <p class="mt-1 text-[13.5px] text-fg-muted">接入外部 Remote MCP 工具并配置单工具人工审批策略。</p>
          </div>
          <McpServersPanel />
        </div>

        <!-- Page 5: Membership -->
        <div v-else-if="activePage === 'membership'" class="w-full space-y-5">
          <div class="hidden md:block">
            <h1 class="text-[20px] font-semibold tracking-tight text-fg">会员与额度</h1>
            <p class="mt-1 text-[13.5px] text-fg-muted">查看当前会员档位、滚动额度剩余与兑换邀请码。</p>
          </div>
          <div class="rounded-[24px] bg-sidebar p-5 sm:p-6 dark:bg-surface">
            <MembershipPanel />
          </div>
        </div>

        <!-- Page 6: Assistant Profile & Persona -->
        <div v-else-if="activePage === 'persona'" class="w-full space-y-5">
          <div class="hidden md:block">
            <h1 class="text-[20px] font-semibold tracking-tight text-fg">专属助手</h1>
            <p class="mt-1 text-[13.5px] text-fg-muted">自定义主聊天助手的头像、昵称，以及个人 AI 助理的语气与回答规范。</p>
          </div>
          <div class="flex flex-wrap items-center justify-between gap-4 rounded-[24px] bg-sidebar p-5 sm:p-6 dark:bg-surface">
            <div class="flex min-w-0 items-center gap-3.5">
              <span class="flex h-13 w-13 shrink-0 items-center justify-center overflow-hidden rounded-2xl bg-canvas ring-1 ring-line">
                <img
                  v-if="assistantAvatarUrl && !assistantAvatarLoadFailed"
                  :src="assistantAvatarUrl"
                  :alt="assistantNameDisplay"
                  class="h-full w-full object-cover"
                  @error="assistantAvatarLoadFailed = true"
                />
                <span v-else class="brand-mark-tight h-[17px] w-[26px] text-fg" aria-hidden="true" />
              </span>
              <div class="min-w-0">
                <p class="truncate text-[15px] font-semibold text-fg">{{ assistantNameDisplay }}</p>
                <p class="mt-0.5 text-[12.5px] text-fg-muted">主聊天助手头像与昵称，默认显示 Whitz 图标与名称。</p>
              </div>
            </div>
            <BaseButton variant="secondary" size="sm" rounded="full" @click="assistantProfileOpen = true">
              自定义头像与昵称
            </BaseButton>
          </div>
          <div class="rounded-[24px] bg-sidebar p-5 sm:p-6 dark:bg-surface">
            <PersonaEditor :persona="auth.user?.persona ?? ''" />
          </div>
        </div>

        <!-- Page 7: Devices -->
        <div v-else-if="activePage === 'devices'" class="w-full space-y-5">
          <div class="hidden md:block">
            <h1 class="text-[20px] font-semibold tracking-tight text-fg">登录设备管理</h1>
            <p class="mt-1 text-[13.5px] text-fg-muted">查看当前所有活跃登录会话，可随时将异常或不再使用的设备下线。</p>
          </div>
          <DevicesPanel />
        </div>

        <!-- Page 8: Feedback -->
        <div v-else-if="activePage === 'feedback'" class="w-full space-y-5">
          <div class="hidden md:block">
            <h1 class="text-[20px] font-semibold tracking-tight text-fg">反馈与评价</h1>
            <p class="mt-1 text-[13.5px] text-fg-muted">提交产品评分与改进建议，并管理 AI 对你消息的正向点赞互动。</p>
          </div>
          <FeedbackPanel />
        </div>
      </div>
    </main>

    <!-- Profile Context Injection Consent Modal -->
    <BaseModal
      :open="profileConsentModalOpen"
      title="开启个人资料注入上下文"
      width="34rem"
      @close="profileConsentModalOpen = false"
    >
      <div class="space-y-3.5 text-[13.5px] leading-relaxed text-fg-muted">
        <p>开启后，系统在发起 AI 对话时会将以下个人资料字段注入上下文，帮助助理更准确地理解你的背景与偏好：</p>

        <div class="rounded-2xl bg-surface/75 p-3.5">
          <p class="mb-2 text-[12.5px] font-semibold text-fg">将共享给 AI 助理的字段：</p>
          <div class="flex flex-wrap gap-1.5">
            <BaseBadge tone="gray">用户名</BaseBadge>
            <BaseBadge tone="gray">偏好语言</BaseBadge>
            <BaseBadge tone="gray">时区</BaseBadge>
            <BaseBadge tone="gray">职业</BaseBadge>
            <BaseBadge tone="gray">所在地区</BaseBadge>
            <BaseBadge tone="gray">性别</BaseBadge>
            <BaseBadge tone="gray">个人简介</BaseBadge>
          </div>
        </div>

        <div class="rounded-2xl bg-success-weak px-3.5 py-3 text-[13px] text-success">
          <strong>隐私保护说明：</strong>你的<strong>邮箱、手机号、生日不会被注入</strong>到 AI 上下文中；你可以随时在「用户信息」页面关闭此开关。
        </div>

        <p v-if="profileConsentErr" role="alert" class="text-[13px] text-danger">
          {{ profileConsentErr }}
        </p>
      </div>

      <template #footer>
        <BaseButton
          variant="soft"
          rounded="full"
          :disabled="profileContextSaving"
          @click="profileConsentModalOpen = false"
        >
          取消
        </BaseButton>
        <BaseButton
          rounded="full"
          :loading="profileContextSaving"
          @click="confirmEnableProfileContext"
        >
          确认同意并开启
        </BaseButton>
      </template>
    </BaseModal>

    <!-- Avatar Cropper Modal -->
    <AvatarCropModal
      :open="cropModalOpen"
      :file="pendingAvatarFile"
      @close="cropModalOpen = false"
      @uploaded="onAvatarUploaded"
    />

    <!-- Assistant Profile Modal -->
    <AssistantProfileModal
      :open="assistantProfileOpen"
      @close="assistantProfileOpen = false"
    />

    <!-- Logout Confirmation Modal -->
    <BaseModal :open="logoutModalOpen" title="退出登录" @close="logoutModalOpen = false">
      <p class="text-[14.5px] leading-relaxed text-fg-muted">
        确定要退出当前账号吗？退出后需要重新登录才能继续使用。
      </p>
      <template #footer>
        <BaseButton variant="soft" rounded="full" :disabled="loggingOut" @click="logoutModalOpen = false">
          取消
        </BaseButton>
        <BaseButton variant="danger" rounded="full" :loading="loggingOut" @click="confirmLogout">
          确认退出
        </BaseButton>
      </template>
    </BaseModal>

    <!-- Share Sensitive Check Billing Consent Modal -->
    <BaseModal
      :open="shareSensitiveModalOpen"
      title="开启分享前 AI 敏感信息检测"
      @close="shareSensitiveModalOpen = false"
    >
      <div class="space-y-3 text-[13.5px] leading-relaxed text-fg-muted">
        <p>
          开启后，每次生成对话只读分享链接前，系统会将您勾选的对话上下文打包发送给 AI 模型，自动识别可能包含的：
        </p>
        <ul class="list-disc space-y-1 pl-5">
          <li>API Key、Token、密码、数据库连接串等密钥凭据；</li>
          <li>手机号、身份证号、邮箱、住址、财务等个人隐私信息；</li>
          <li>内部机密或其它潜在高风险内容。</li>
        </ul>
        <p class="rounded-xl bg-surface-2 px-3 py-2 text-[12.5px] font-medium text-fg">
          计费说明：每次检测会发起一次独立的 AI 模型调用，并按实际消耗的 Token 正常计费（扣减您的可用额度/积分）。检测出风险后，您仍可选择确认继续分享。
        </p>
        <p v-if="shareSensitiveModalErr" role="alert" class="text-[12.5px] text-danger">
          {{ shareSensitiveModalErr }}
        </p>
      </div>
      <template #footer>
        <BaseButton
          variant="soft"
          rounded="full"
          :disabled="shareSensitiveSaving"
          @click="shareSensitiveModalOpen = false"
        >
          取消
        </BaseButton>
        <BaseButton
          variant="primary"
          rounded="full"
          :loading="shareSensitiveSaving"
          @click="confirmEnableShareSensitiveCheck"
        >
          我已知晓额外计费并开启
        </BaseButton>
      </template>
    </BaseModal>
  </div>
</template>
