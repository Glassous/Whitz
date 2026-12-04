<script setup lang="ts">
import { computed, onMounted, reactive, ref, useId } from "vue";
import { api, readableError } from "../api/client";
import type {
  AdminModelItem,
  AdminModelList,
  AdminModelPayload,
  AdminModelProbeResult,
  MembershipTier,
  PricingMode,
  SystemModelRole,
  ThinkingParamStyle,
} from "../types";
import BaseBadge from "../components/ui/BaseBadge.vue";
import BaseButton from "../components/ui/BaseButton.vue";
import BaseModal from "../components/ui/BaseModal.vue";
import Icon from "../components/ui/Icon.vue";
import ModelIcon, { MODEL_ICON_OPTIONS } from "../components/common/ModelIcon.vue";

const ROLE_META: Array<{ key: SystemModelRole; label: string; hint: string }> = [
  { key: "default", label: "默认主模型", hint: "常规对话与兜底执行" },
  { key: "fast", label: "极速内部", hint: "标题生成 / 记忆提取 / 检索改写" },
  { key: "reasoning", label: "深度推理", hint: "复杂推理升级与思考链" },
  { key: "vision", label: "多模态视觉", hint: "图片输入自动路由" },
  { key: "desktop", label: "桌面代理", hint: "Desktop OpenCode 本地网关默认" },
];

const TIER_META: Record<MembershipTier, { label: string; tone: "gray" | "brand" | "amber" }> = {
  free: { label: "Free 免费可用", tone: "gray" },
  plus: { label: "Plus 专属", tone: "brand" },
  pro: { label: "Pro 专属", tone: "amber" },
};

const THINKING_STYLES: Array<{ value: ThinkingParamStyle; label: string }> = [
  { value: "auto", label: "Auto (按模型名自动推断)" },
  { value: "deepseek", label: "DeepSeek (`thinking: {type}`)" },
  { value: "qwen", label: "Qwen / SiliconFlow (`enable_thinking`)" },
  { value: "openai", label: "OpenAI / xAI Grok (`reasoning_effort`)" },
  { value: "anthropic", label: "Anthropic Claude (`thinking.budget_tokens`)" },
  { value: "gemini", label: "Google Gemini (`reasoning_effort`)" },
  { value: "gemini_config", label: "Google Gemini (`google.thinking_config`)" },
  { value: "openrouter", label: "OpenRouter (`reasoning: {enabled, effort}`)" },
  { value: "doubao", label: "火山方舟 Doubao (`thinking: {type}`)" },
  { value: "glm", label: "智谱 GLM (`thinking: {type}`)" },
  { value: "kimi", label: "Moonshot Kimi (`thinking: {type}`)" },
  { value: "minimax", label: "MiniMax (`thinking` + `reasoning_split`)" },
  { value: "none", label: "不注入额外思考参数" },
];

const fidPrefix = useId();
const listData = ref<AdminModelList | null>(null);
const loading = ref(false);
const error = ref<string | null>(null);
const statusMessage = ref<string | null>(null);

const modalOpen = ref(false);
const editingItem = ref<AdminModelItem | null>(null);
const saving = ref(false);
const normalizingSort = ref(false);
const formError = ref<string | null>(null);
const showApiKey = ref(false);

/**
 * 密钥输入框不再使用 type="password"（否则浏览器会把整个表单当成登录表单，
 * 把「上游模型 ID」当用户名自动填充），改用 CSS 遮挡明文。
 * Firefox 不支持 -webkit-text-security，此时回退到 type="password"。
 */
type StyleWithTextSecurity = CSSStyleDeclaration & { webkitTextSecurity?: string };
const canMaskPlainText = (() => {
  if (typeof document === "undefined") return false;
  const style = document.createElement("input").style as StyleWithTextSecurity;
  style.webkitTextSecurity = "disc";
  return style.webkitTextSecurity === "disc";
})();
const probingDraft = ref(false);
const probeResult = ref<AdminModelProbeResult | null>(null);
const probeError = ref<string | null>(null);
const probingRowId = ref<string | null>(null);

const deleteTarget = ref<AdminModelItem | null>(null);
const deleting = ref(false);

const form = reactive({
  display_name: "",
  slug: "",
  provider_name: "",
  icon: "",
  description: "",
  base_url: "",
  upstream_model: "",
  api_key: "",
  copy_api_key_from_model_id: "" as string,
  clear_api_key: false,
  min_tier: "free" as MembershipTier,
  credit_multiplier: "1.0",
  currency: "USD" as "USD" | "CNY",
  input_usd_per_1m: "0",
  cached_input_usd_per_1m: "0",
  output_usd_per_1m: "0",
  pricing_mode: "standard" as PricingMode,
  offpeak_discount_ratio: "0.5",
  supports_vision: false,
  supports_thinking: false,
  thinking_param_style: "auto" as ThinkingParamStyle,
  supports_native_pdf: false,
  supports_tools: true,
  context_window: "128000",
  max_output_tokens: "8192",
  system_roles: [] as SystemModelRole[],
  is_user_selectable: true,
  desktop_enabled: true,
  is_enabled: true,
  sort_order: "100",
});

const items = computed(() => listData.value?.items ?? []);
const rolesSummary = computed(() => listData.value?.roles);
const providerPresets = computed(() =>
  items.value.filter((item) => !editingItem.value || item.id !== editingItem.value.id),
);
const copiedKeySource = computed(() =>
  form.copy_api_key_from_model_id
    ? items.value.find((m) => m.id === form.copy_api_key_from_model_id) ?? null
    : null,
);
const selectedPresetId = ref("");

function applyProviderPreset(sourceId: string) {
  selectedPresetId.value = sourceId;
  const src = items.value.find((m) => m.id === sourceId);
  if (!src) return;
  form.provider_name = src.provider_name || "";
  form.base_url = src.base_url || "";
  form.icon = src.icon || "";
  form.currency = src.currency === "CNY" ? "CNY" : "USD";
  form.thinking_param_style = src.thinking_param_style || "auto";
  form.pricing_mode = src.pricing_mode ?? "standard";
  form.offpeak_discount_ratio = String(src.offpeak_discount_ratio ?? 1.0);
  if (src.has_api_key) {
    form.copy_api_key_from_model_id = src.id;
    form.api_key = "";
    form.clear_api_key = false;
  } else {
    form.copy_api_key_from_model_id = "";
  }
}

function resetForm(item?: AdminModelItem) {
  formError.value = null;
  probeResult.value = null;
  probeError.value = null;
  showApiKey.value = false;
  if (!item) {
    editingItem.value = null;
    selectedPresetId.value = "";
    form.display_name = "";
    form.slug = "";
    form.provider_name = "";
    form.icon = "";
    form.description = "";
    form.base_url = "";
    form.upstream_model = "";
    form.api_key = "";
    form.copy_api_key_from_model_id = "";
    form.clear_api_key = false;
    form.min_tier = "free";
    form.credit_multiplier = "1.0";
    form.currency = "USD";
    form.input_usd_per_1m = "0";
    form.cached_input_usd_per_1m = "0";
    form.output_usd_per_1m = "0";
    form.pricing_mode = "standard";
    form.offpeak_discount_ratio = "0.5";
    form.supports_vision = false;
    form.supports_thinking = false;
    form.thinking_param_style = "auto";
    form.supports_native_pdf = false;
    form.supports_tools = true;
    form.context_window = "128000";
    form.max_output_tokens = "8192";
    form.system_roles = items.value.length === 0 ? ["default"] : [];
    form.is_user_selectable = true;
    form.desktop_enabled = true;
    form.is_enabled = true;
    form.sort_order = String((items.value.length + 1) * 10);
    return;
  }
  editingItem.value = item;
  selectedPresetId.value = "";
  form.display_name = item.display_name;
  form.slug = item.slug;
  form.provider_name = item.provider_name;
  form.icon = item.icon || "";
  form.description = item.description;
  form.base_url = item.base_url;
  form.upstream_model = item.upstream_model;
  form.api_key = "";
  form.copy_api_key_from_model_id = "";
  form.clear_api_key = false;
  form.min_tier = item.min_tier;
  form.credit_multiplier = String(item.credit_multiplier);
  form.currency = item.currency === "CNY" ? "CNY" : "USD";
  form.input_usd_per_1m = String(item.input_usd_per_1m);
  form.cached_input_usd_per_1m = String(item.cached_input_usd_per_1m ?? 0);
  form.output_usd_per_1m = String(item.output_usd_per_1m);
  form.pricing_mode = item.pricing_mode ?? "standard";
  form.offpeak_discount_ratio = String(item.offpeak_discount_ratio ?? 1.0);
  form.supports_vision = item.supports_vision;
  form.supports_thinking = item.supports_thinking;
  form.thinking_param_style = item.thinking_param_style;
  form.supports_native_pdf = item.supports_native_pdf;
  form.supports_tools = item.supports_tools;
  form.context_window = String(item.context_window);
  form.max_output_tokens = String(item.max_output_tokens);
  form.system_roles = [...item.system_roles];
  form.is_user_selectable = item.is_user_selectable;
  form.desktop_enabled = item.desktop_enabled;
  form.is_enabled = item.is_enabled;
  form.sort_order = String(item.sort_order);
}

function openCreate() {
  resetForm();
  modalOpen.value = true;
}

function openEdit(item: AdminModelItem) {
  resetForm(item);
  modalOpen.value = true;
}

function closeModal() {
  modalOpen.value = false;
}

async function loadModels() {
  loading.value = true;
  error.value = null;
  try {
    listData.value = await api.get<AdminModelList>("/admin/models");
  } catch (e: unknown) {
    error.value = readableError(e);
  } finally {
    loading.value = false;
  }
}

async function normalizeSortOrder() {
  if (items.value.length === 0) return;
  normalizingSort.value = true;
  error.value = null;
  statusMessage.value = null;
  try {
    const res = await api.post<{ ok: boolean; total: number; changed: number }>(
      "/admin/models/normalize-sort",
      { ordered_ids: items.value.map((m) => m.id) },
    );
    await loadModels();
    statusMessage.value = res.changed
      ? `排序权重已按当前顺序规整为 10 的整数倍：共 ${res.total} 个模型，调整 ${res.changed} 个。`
      : `当前顺序的排序权重已是 10 的整数倍（共 ${res.total} 个模型），无需调整。`;
  } catch (e: unknown) {
    error.value = readableError(e);
  } finally {
    normalizingSort.value = false;
  }
}

function buildPayload(): AdminModelPayload {
  const mult = Number(form.credit_multiplier);
  const inUsd = Number(form.input_usd_per_1m);
  const cachedInUsd = Number(form.cached_input_usd_per_1m);
  const outUsd = Number(form.output_usd_per_1m);
  const offpeakRatio = Number(form.offpeak_discount_ratio);
  const ctxWin = Number(form.context_window);
  const maxOut = Number(form.max_output_tokens);
  const sortOrder = Number(form.sort_order);

  const payload: AdminModelPayload = {
    slug: form.slug.trim() || undefined,
    display_name: form.display_name.trim(),
    description: form.description.trim(),
    provider_name: form.provider_name.trim(),
    icon: form.icon.trim(),
    base_url: form.base_url.trim(),
    upstream_model: form.upstream_model.trim(),
    min_tier: form.min_tier,
    credit_multiplier: Number.isFinite(mult) && mult > 0 ? mult : 1.0,
    currency: form.currency,
    input_usd_per_1m: Number.isFinite(inUsd) && inUsd >= 0 ? inUsd : 0,
    cached_input_usd_per_1m: Number.isFinite(cachedInUsd) && cachedInUsd >= 0 ? cachedInUsd : 0,
    output_usd_per_1m: Number.isFinite(outUsd) && outUsd >= 0 ? outUsd : 0,
    pricing_mode: form.pricing_mode,
    offpeak_discount_ratio:
      form.pricing_mode === "standard"
        ? 1.0
        : Number.isFinite(offpeakRatio) && offpeakRatio >= 0.01 && offpeakRatio <= 1.0
          ? offpeakRatio
          : 0.5,
    supports_vision: form.supports_vision,
    supports_thinking: form.supports_thinking,
    thinking_param_style: form.thinking_param_style,
    supports_native_pdf: form.supports_native_pdf,
    supports_tools: form.supports_tools,
    context_window: Number.isFinite(ctxWin) && ctxWin >= 1024 ? Math.round(ctxWin) : 128000,
    max_output_tokens: Number.isFinite(maxOut) && maxOut >= 256 ? Math.round(maxOut) : 8192,
    system_roles: [...form.system_roles],
    is_user_selectable: form.is_user_selectable,
    desktop_enabled: form.desktop_enabled,
    is_enabled: form.is_enabled,
    sort_order: Number.isFinite(sortOrder) && sortOrder >= 0 ? Math.round(sortOrder) : 100,
  };
  if (form.api_key.trim()) {
    payload.api_key = form.api_key.trim();
  } else if (form.copy_api_key_from_model_id && !form.clear_api_key) {
    payload.copy_api_key_from_model_id = form.copy_api_key_from_model_id;
  }
  if (editingItem.value && form.clear_api_key) {
    payload.clear_api_key = true;
  }
  return payload;
}

async function saveModel() {
  formError.value = null;
  if (!form.display_name.trim() || !form.base_url.trim() || !form.upstream_model.trim()) {
    formError.value = "请填写模型名称、Base URL 和上游模型标识。";
    return;
  }
  const mult = Number(form.credit_multiplier);
  if (!Number.isFinite(mult) || mult <= 0 || mult > 100) {
    formError.value = "积分倍率必须在 0.01 到 100 之间。";
    return;
  }
  saving.value = true;
  try {
    const payload = buildPayload();
    if (editingItem.value) {
      await api.patch<AdminModelItem>(`/admin/models/${editingItem.value.id}`, payload);
      statusMessage.value = `已更新模型 ${payload.display_name}`;
    } else {
      await api.post<AdminModelItem>("/admin/models", payload);
      statusMessage.value = `已添加模型 ${payload.display_name}`;
    }
    modalOpen.value = false;
    await loadModels();
  } catch (e: unknown) {
    formError.value = readableError(e);
  } finally {
    saving.value = false;
  }
}

async function testDraftConnection() {
  probeResult.value = null;
  probeError.value = null;
  if (!form.base_url.trim() || !form.upstream_model.trim()) {
    probeError.value = "请先填写 Base URL 和上游模型标识后再测试连通性。";
    return;
  }
  probingDraft.value = true;
  try {
    const res = await api.post<AdminModelProbeResult>("/admin/models/test-draft", {
      base_url: form.base_url.trim(),
      upstream_model: form.upstream_model.trim(),
      api_key: form.api_key.trim(),
      model_id: form.copy_api_key_from_model_id || editingItem.value?.id || null,
    });
    if (!res.ok) {
      probeError.value = res.detail || "连通性测试失败：上游没有返回有效回复。";
      return;
    }
    probeResult.value = res;
  } catch (e: unknown) {
    probeError.value = readableError(e);
  } finally {
    probingDraft.value = false;
  }
}

async function testSavedRow(item: AdminModelItem) {
  probingRowId.value = item.id;
  statusMessage.value = null;
  error.value = null;
  try {
    const res = await api.post<AdminModelProbeResult>(`/admin/models/${item.id}/test`);
    if (!res.ok) {
      error.value = `${item.display_name} 连通失败：${res.detail || "上游没有返回有效回复"}`;
      return;
    }
    statusMessage.value = `${item.display_name} 连通正常（${res.latency_ms} ms）：${res.preview || res.model}`;
  } catch (e: unknown) {
    error.value = `${item.display_name} 连通失败：${readableError(e)}`;
  } finally {
    probingRowId.value = null;
  }
}

async function toggleEnabled(item: AdminModelItem) {
  error.value = null;
  try {
    await api.patch(`/admin/models/${item.id}`, { is_enabled: !item.is_enabled });
    statusMessage.value = `${item.display_name} 已${item.is_enabled ? "停用" : "启用"}`;
    await loadModels();
  } catch (e: unknown) {
    error.value = readableError(e);
  }
}

async function confirmDelete() {
  const target = deleteTarget.value;
  if (!target) return;
  deleting.value = true;
  error.value = null;
  try {
    await api.delete(`/admin/models/${target.id}`);
    deleteTarget.value = null;
    statusMessage.value = `已删除模型 ${target.display_name}`;
    await loadModels();
  } catch (e: unknown) {
    error.value = readableError(e);
  } finally {
    deleting.value = false;
  }
}

onMounted(() => {
  void loadModels();
});
</script>

<template>
  <section class="mx-auto max-w-6xl space-y-6">
    <header class="flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1 class="text-xl font-semibold tracking-tight text-fg">模型与权限倍率管理</h1>
        <p class="mt-1 text-sm text-fg-muted">
          动态托管上游 LLM 模型、API 密钥、自定义积分倍率、会员等级门槛（Free / Plus / Pro）与系统角色绑定，立即热生效。
        </p>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <BaseButton
          variant="secondary"
          size="sm"
          :loading="normalizingSort"
          :disabled="loading || items.length === 0"
          title="按当前展示顺序把排序权重改为 10、20、30…，方便之后再手工插值"
          @click="normalizeSortOrder"
        >
          <Icon name="layers" :size="15" />
          规整排序权重
        </BaseButton>
        <BaseButton variant="secondary" size="sm" :loading="loading" @click="loadModels">
          <Icon name="refresh" :size="15" />
          刷新
        </BaseButton>
        <BaseButton variant="primary" size="sm" @click="openCreate">
          <Icon name="plus" :size="15" />
          新增模型
        </BaseButton>
      </div>
    </header>

    <div
      v-if="statusMessage"
      role="status"
      aria-live="polite"
      class="flex items-center justify-between gap-3 rounded-xl border border-success/30 bg-success-weak px-4 py-2.5 text-sm text-success"
    >
      <span>{{ statusMessage }}</span>
      <button type="button" class="text-xs underline" @click="statusMessage = null">关闭</button>
    </div>

    <div
      v-if="error"
      role="alert"
      class="flex items-start justify-between gap-3 rounded-xl border border-danger/30 bg-danger-weak px-4 py-2.5 text-sm text-danger"
    >
      <span class="min-w-0 flex-1 whitespace-pre-wrap break-all">{{ error }}</span>
      <button type="button" class="shrink-0 text-xs underline" @click="error = null">关闭</button>
    </div>

    <!-- System Role Binding Summary -->
    <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
      <div
        v-for="role in ROLE_META"
        :key="role.key"
        class="rounded-2xl border border-line bg-surface p-3.5"
      >
        <div class="flex items-center justify-between gap-2">
          <span class="text-xs font-medium text-fg-muted">{{ role.label }}</span>
          <code class="rounded bg-canvas px-1.5 py-0.5 text-[11px] text-fg-faint">{{ role.key }}</code>
        </div>
        <div class="mt-2 truncate text-sm font-semibold text-fg">
          {{ rolesSummary?.[role.key]?.display_name || "未绑定（回退默认）" }}
        </div>
        <div class="mt-1 flex items-center justify-between gap-2">
          <span class="truncate text-[11px] text-fg-faint">{{ role.hint }}</span>
          <BaseBadge v-if="rolesSummary?.[role.key]" :tone="TIER_META[rolesSummary[role.key]!.min_tier].tone">
            {{ rolesSummary[role.key]!.min_tier.toUpperCase() }}
          </BaseBadge>
        </div>
      </div>
    </div>

    <!-- Responsive Models Table -->
    <div
      tabindex="0"
      role="region"
      aria-labelledby="models-table-caption"
      class="models-table-wrapper rounded-2xl border border-line bg-surface"
    >
      <table class="models-table w-full text-left text-sm">
        <caption id="models-table-caption" class="sr-only">
          已配置的 LLM 模型列表、会员等级要求、积分倍率与系统角色
        </caption>
        <thead>
          <tr class="border-b border-line bg-sidebar text-xs font-medium text-fg-muted">
            <th scope="col" class="px-4 py-3">模型 / 标识</th>
            <th scope="col" class="px-4 py-3">最低会员等级</th>
            <th scope="col" class="px-4 py-3">积分倍率</th>
            <th scope="col" class="px-4 py-3">能力与上下文</th>
            <th scope="col" class="px-4 py-3">角色 / 状态</th>
            <th scope="col" class="px-4 py-3 text-right">操作</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-line">
          <tr v-if="!loading && items.length === 0">
            <td colspan="6" class="px-4 py-10 text-center text-sm text-fg-muted">
              暂未配置模型，点击右上角「新增模型」即可添加（或等待环境变量自动导入）。
            </td>
          </tr>
          <tr v-for="item in items" :key="item.id" class="hover:bg-hover/40">
            <th scope="row" class="px-4 py-3.5 align-top font-normal">
              <div class="flex flex-wrap items-center gap-2">
                <ModelIcon :name="item.icon" :fallback-text="item.provider_name || item.display_name" size-class="h-4 w-4" />
                <span class="font-medium text-fg">{{ item.display_name }}</span>
                <code class="rounded bg-canvas px-1.5 py-0.5 text-[11px] text-fg-muted">{{ item.slug }}</code>
                <span v-if="item.provider_name" class="text-xs text-fg-faint">{{ item.provider_name }}</span>
              </div>
              <div class="mt-1 truncate text-xs text-fg-faint" :title="`${item.upstream_model} @ ${item.base_url}`">
                {{ item.upstream_model }} · {{ item.base_url }}
              </div>
              <div class="mt-1 text-[11px] text-fg-faint">
                API Key：{{ item.has_api_key ? item.api_key_hint : "未设置" }}
              </div>
            </th>

            <td class="px-4 py-3.5 align-top">
              <BaseBadge :tone="TIER_META[item.min_tier].tone">
                {{ TIER_META[item.min_tier].label }}
              </BaseBadge>
              <div class="mt-1.5 text-[11px] text-fg-faint">
                {{ item.is_user_selectable ? "对话可选" : "仅内部任务" }} · {{ item.desktop_enabled ? "Desktop 可用" : "Desktop 禁用" }}
              </div>
            </td>

            <td class="px-4 py-3.5 align-top tabular-nums">
              <span class="inline-flex items-center rounded-lg bg-canvas px-2 py-0.5 text-xs font-semibold text-fg">
                {{ item.credit_multiplier }}x
              </span>
              <div v-if="item.input_usd_per_1m > 0 || item.cached_input_usd_per_1m > 0 || item.output_usd_per_1m > 0" class="mt-1 text-[11px] text-fg-faint">
                {{ item.currency === "CNY" ? "¥" : "$" }}{{ item.input_usd_per_1m }}<span v-if="item.cached_input_usd_per_1m > 0"> (缓存 {{ item.currency === "CNY" ? "¥" : "$" }}{{ item.cached_input_usd_per_1m }})</span> / {{ item.currency === "CNY" ? "¥" : "$" }}{{ item.output_usd_per_1m }} per 1M
                <span v-if="item.pricing_mode && item.pricing_mode !== 'standard'" class="ml-1 text-accent">
                  · {{ item.pricing_mode === "offpeak" ? "空闲" : "分时" }} {{ item.offpeak_discount_ratio }}x
                </span>
              </div>
            </td>

            <td class="px-4 py-3.5 align-top">
              <div class="flex flex-wrap gap-1">
                <BaseBadge v-if="item.supports_thinking" tone="blue">推理 ({{ item.thinking_param_style }})</BaseBadge>
                <BaseBadge v-if="item.supports_vision" tone="green">视觉</BaseBadge>
                <BaseBadge v-if="item.supports_native_pdf" tone="gray">原生PDF</BaseBadge>
                <BaseBadge v-if="item.supports_tools" tone="gray">工具调用</BaseBadge>
              </div>
              <div class="mt-1 text-[11px] tabular-nums text-fg-faint">
                {{ Math.round(item.context_window / 1000) }}k ctx / {{ item.max_output_tokens }} out
              </div>
            </td>

            <td class="px-4 py-3.5 align-top">
              <div class="flex flex-wrap gap-1">
                <BaseBadge :tone="item.is_enabled ? 'green' : 'red'">
                  {{ item.is_enabled ? "已启用" : "已停用" }}
                </BaseBadge>
                <BaseBadge v-for="r in item.system_roles" :key="r" tone="brand">
                  {{ r }}
                </BaseBadge>
              </div>
              <div class="mt-1 text-[11px] tabular-nums text-fg-faint">排序权重 {{ item.sort_order }}</div>
            </td>

            <td class="px-4 py-3.5 align-top text-right">
              <div class="inline-flex flex-wrap justify-end gap-1.5">
                <BaseButton
                  variant="secondary"
                  size="sm"
                  :loading="probingRowId === item.id"
                  @click="testSavedRow(item)"
                >
                  测试
                </BaseButton>
                <BaseButton variant="secondary" size="sm" @click="openEdit(item)">编辑</BaseButton>
                <BaseButton variant="ghost" size="sm" @click="toggleEnabled(item)">
                  {{ item.is_enabled ? "停用" : "启用" }}
                </BaseButton>
                <BaseButton variant="ghost" size="sm" @click="deleteTarget = item">删除</BaseButton>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Create / Edit Modal -->
    <BaseModal :open="modalOpen" :title="editingItem ? `编辑模型 · ${editingItem.display_name}` : '新增模型配置'" width="720px" @close="closeModal">
      <form class="space-y-5" autocomplete="off" data-form-type="other" @submit.prevent="saveModel">
        <div
          v-if="formError"
          role="alert"
          class="rounded-xl border border-danger/30 bg-danger-weak px-3.5 py-2.5 text-sm text-danger"
        >
          {{ formError }}
        </div>

        <div
          v-if="providerPresets.length > 0"
          class="rounded-xl border border-line bg-sidebar/60 p-3"
        >
          <label :for="`${fidPrefix}-preset`" class="mb-1 block text-xs font-medium text-fg-muted">
            重复供应商一键填充（自动带出 Base URL、密钥、图标与协议）
          </label>
          <select
            :id="`${fidPrefix}-preset`"
            :value="selectedPresetId"
            class="focus-ring h-9 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg"
            @change="applyProviderPreset(($event.target as HTMLSelectElement).value)"
          >
            <option value="">选择已有供应商 / 模型以复用配置...</option>
            <option v-for="preset in providerPresets" :key="preset.id" :value="preset.id">
              {{ preset.provider_name || "未分组" }} · {{ preset.display_name }} ({{ preset.base_url }}){{ preset.has_api_key ? ` · 含密钥 ${preset.api_key_hint}` : "" }}
            </option>
          </select>
        </div>

        <fieldset class="space-y-3 rounded-xl border border-line p-4">
          <legend class="px-1.5 text-xs font-semibold uppercase tracking-wide text-fg-muted">基本信息与上游接口</legend>
          <div class="grid gap-3 sm:grid-cols-2">
            <div>
              <label :for="`${fidPrefix}-name`" class="mb-1 block text-xs font-medium text-fg-muted">
                展示名称 <span aria-hidden="true" class="text-danger">*</span>
              </label>
              <input
                :id="`${fidPrefix}-name`"
                v-model="form.display_name"
                name="display_name"
                type="text"
                required
                placeholder="例如 DeepSeek R1"
                class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg"
              />
            </div>
            <div>
              <label :for="`${fidPrefix}-slug`" class="mb-1 block text-xs font-medium text-fg-muted">
                唯一标识 Slug
              </label>
              <input
                :id="`${fidPrefix}-slug`"
                v-model="form.slug"
                name="slug"
                type="text"
                autocorrect="off"
                autocapitalize="none"
                spellcheck="false"
                placeholder="留空自动生成，如 deepseek-r1"
                class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg"
              />
            </div>
            <div>
              <label :for="`${fidPrefix}-provider`" class="mb-1 block text-xs font-medium text-fg-muted">
                供应商标签
              </label>
              <input
                :id="`${fidPrefix}-provider`"
                v-model="form.provider_name"
                name="provider_name"
                type="text"
                placeholder="例如 DeepSeek / OpenAI / Qwen"
                class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg"
              />
            </div>
            <div>
              <label :for="`${fidPrefix}-upstream`" class="mb-1 block text-xs font-medium text-fg-muted">
                上游模型 ID <span aria-hidden="true" class="text-danger">*</span>
              </label>
              <input
                :id="`${fidPrefix}-upstream`"
                v-model="form.upstream_model"
                name="upstream_model"
                type="text"
                required
                autocomplete="off"
                aria-autocomplete="none"
                data-1p-ignore
                data-lpignore="true"
                data-bwignore="true"
                data-form-type="other"
                autocorrect="off"
                autocapitalize="none"
                spellcheck="false"
                placeholder="例如 deepseek-reasoner"
                class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg"
              />
            </div>
          </div>

          <div>
            <label :for="`${fidPrefix}-baseurl`" class="mb-1 block text-xs font-medium text-fg-muted">
              OpenAI 兼容 Base URL <span aria-hidden="true" class="text-danger">*</span>
            </label>
            <input
              :id="`${fidPrefix}-baseurl`"
              v-model="form.base_url"
              name="base_url"
              type="url"
              required
              autocorrect="off"
              autocapitalize="none"
              spellcheck="false"
              placeholder="https://api.deepseek.com/v1"
              class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg"
            />
          </div>

          <div>
            <div class="mb-1 flex items-center justify-between gap-2">
              <label :for="`${fidPrefix}-apikey`" class="text-xs font-medium text-fg-muted">
                API Key
                <template v-if="copiedKeySource && !form.api_key.trim()">
                  （已关联复用「{{ copiedKeySource.display_name }}」的密钥 {{ copiedKeySource.api_key_hint }}，留空即可）
                </template>
                <template v-else-if="editingItem?.has_api_key">
                  （已保存 {{ editingItem.api_key_hint }}，留空保持不变）
                </template>
              </label>
              <button
                type="button"
                class="text-xs text-fg-muted underline"
                :aria-pressed="showApiKey"
                @click="showApiKey = !showApiKey"
              >
                {{ showApiKey ? "隐藏" : "显示" }}
              </button>
            </div>
            <input
              :id="`${fidPrefix}-apikey`"
              v-model="form.api_key"
              name="api_key"
              :type="showApiKey || canMaskPlainText ? 'text' : 'password'"
              autocomplete="new-password"
              aria-autocomplete="none"
              data-1p-ignore
              data-lpignore="true"
              data-bwignore="true"
              data-form-type="other"
              autocorrect="off"
              autocapitalize="none"
              spellcheck="false"
              :placeholder="showApiKey || !canMaskPlainText ? 'sk-...' : ''"
              class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg"
              :class="{ 'secret-masked': !showApiKey && canMaskPlainText }"
            />
            <div v-if="editingItem?.has_api_key" class="mt-1.5 flex items-center gap-2">
              <input
                :id="`${fidPrefix}-clear-key`"
                v-model="form.clear_api_key"
                type="checkbox"
                class="h-4 w-4 rounded border-line accent-primary"
              />
              <label :for="`${fidPrefix}-clear-key`" class="text-xs text-fg-muted">清空已保存的 API Key</label>
            </div>
          </div>

          <div>
            <span class="mb-1.5 block text-xs font-medium text-fg-muted">模型图标</span>
            <div class="grid grid-cols-4 gap-1.5 sm:grid-cols-6">
              <button
                type="button"
                class="focus-ring flex items-center gap-1.5 rounded-xl border px-2 py-1.5 text-xs transition-colors"
                :class="!form.icon ? 'border-primary bg-accent-weak/40 font-medium text-fg' : 'border-line bg-canvas text-fg-muted hover:text-fg'"
                @click="form.icon = ''"
              >
                <ModelIcon name="" :fallback-text="form.provider_name || form.display_name" size-class="h-4 w-4" />
                <span class="truncate">自动</span>
              </button>
              <button
                v-for="opt in MODEL_ICON_OPTIONS"
                :key="opt.key"
                type="button"
                class="focus-ring flex items-center gap-1.5 rounded-xl border px-2 py-1.5 text-xs transition-colors"
                :class="form.icon === opt.key ? 'border-primary bg-accent-weak/40 font-medium text-fg' : 'border-line bg-canvas text-fg-muted hover:text-fg'"
                @click="form.icon = opt.key"
              >
                <ModelIcon :name="opt.key" size-class="h-4 w-4" />
                <span class="truncate">{{ opt.label }}</span>
              </button>
            </div>
          </div>

          <div>
            <label :for="`${fidPrefix}-desc`" class="mb-1 block text-xs font-medium text-fg-muted">面向用户的模型简介</label>
            <input
              :id="`${fidPrefix}-desc`"
              v-model="form.description"
              name="description"
              type="text"
              maxlength="300"
              placeholder="例如 擅长深度推理、数学与复杂代码分析"
              class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg"
            />
          </div>

          <div class="flex flex-wrap items-center gap-3 pt-1">
            <BaseButton type="button" variant="secondary" size="sm" :loading="probingDraft" @click="testDraftConnection">
              测试连通性
            </BaseButton>
            <span class="text-[11px] text-fg-faint">会真实发送一句「你好」，只有拿到回复才算通过</span>
          </div>
          <div v-if="probeResult || probeError" aria-live="polite" class="rounded-xl px-3 py-2 text-xs leading-relaxed">
            <div v-if="probeResult" class="text-success">
              <p class="font-medium">
                连通正常（{{ probeResult.latency_ms }} ms）· 上游模型 {{ probeResult.model }}
              </p>
              <p class="mt-1 whitespace-pre-wrap break-words text-fg-muted">
                回复：{{ probeResult.preview || probeResult.reply || "（空白回复）" }}
              </p>
            </div>
            <div v-else class="text-danger">
              <p class="font-medium">连通失败</p>
              <p class="mt-1 whitespace-pre-wrap break-all text-fg-muted">{{ probeError }}</p>
            </div>
          </div>
        </fieldset>

        <div
          v-if="providerPresets.length > 0"
          class="rounded-xl border border-line bg-sidebar/60 p-3"
        >
          <label :for="`${fidPrefix}-preset`" class="mb-1 block text-xs font-medium text-fg-muted">
            重复供应商一键填充（自动带出 Base URL、密钥、图标与协议）
          </label>
          <select
            :id="`${fidPrefix}-preset`"
            :value="selectedPresetId"
            class="focus-ring h-9 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg"
            @change="applyProviderPreset(($event.target as HTMLSelectElement).value)"
          >
            <option value="">选择已有供应商 / 模型以复用配置...</option>
            <option v-for="preset in providerPresets" :key="preset.id" :value="preset.id">
              {{ preset.provider_name || "未分组" }} · {{ preset.display_name }} ({{ preset.base_url }}){{ preset.has_api_key ? ` · 含密钥 ${preset.api_key_hint}` : "" }}
            </option>
          </select>
        </div>

        <fieldset class="space-y-3 rounded-xl border border-line p-4">
          <legend class="px-1.5 text-xs font-semibold uppercase tracking-wide text-fg-muted">会员门槛与积分倍率</legend>
          <div>
            <span class="mb-1.5 block text-xs font-medium text-fg-muted">最低可用会员等级</span>
            <div class="grid gap-2 sm:grid-cols-3">
              <label
                v-for="tierKey in (['free', 'plus', 'pro'] as MembershipTier[])"
                :key="tierKey"
                :for="`${fidPrefix}-tier-${tierKey}`"
                class="flex cursor-pointer items-center gap-2 rounded-xl border border-line bg-canvas px-3 py-2 text-sm"
                :class="form.min_tier === tierKey ? 'border-primary font-medium text-fg' : 'text-fg-muted'"
              >
                <input
                  :id="`${fidPrefix}-tier-${tierKey}`"
                  v-model="form.min_tier"
                  type="radio"
                  name="min_tier"
                  :value="tierKey"
                  class="h-4 w-4 accent-primary"
                />
                <span>{{ TIER_META[tierKey].label }}</span>
              </label>
            </div>
          </div>

          <div class="grid gap-3 sm:grid-cols-6">
            <div>
              <label :for="`${fidPrefix}-mult`" class="mb-1 block text-xs font-medium text-fg-muted">
                积分倍率 <span aria-hidden="true" class="text-danger">*</span>
              </label>
              <input
                :id="`${fidPrefix}-mult`"
                v-model="form.credit_multiplier"
                name="credit_multiplier"
                type="number"
                step="0.01"
                min="0.01"
                max="100"
                required
                class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg tabular-nums"
              />
            </div>
            <div>
              <label :for="`${fidPrefix}-currency`" class="mb-1 block text-xs font-medium text-fg-muted">计价币种</label>
              <select
                :id="`${fidPrefix}-currency`"
                v-model="form.currency"
                name="currency"
                class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg"
              >
                <option value="USD">美元 (USD $)</option>
                <option value="CNY">人民币 (CNY ¥)</option>
              </select>
            </div>
            <div>
              <label :for="`${fidPrefix}-in-usd`" class="mb-1 block text-xs font-medium text-fg-muted">
                输入 {{ form.currency === "CNY" ? "¥" : "$" }}/1M
              </label>
              <input
                :id="`${fidPrefix}-in-usd`"
                v-model="form.input_usd_per_1m"
                name="input_usd_per_1m"
                type="number"
                step="0.001"
                min="0"
                class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg tabular-nums"
              />
            </div>
            <div>
              <label :for="`${fidPrefix}-cached-usd`" class="mb-1 block text-xs font-medium text-fg-muted" title="为 0 时按输入原价计费">
                缓存命中 {{ form.currency === "CNY" ? "¥" : "$" }}/1M
              </label>
              <input
                :id="`${fidPrefix}-cached-usd`"
                v-model="form.cached_input_usd_per_1m"
                name="cached_input_usd_per_1m"
                type="number"
                step="0.001"
                min="0"
                class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg tabular-nums"
              />
            </div>
            <div>
              <label :for="`${fidPrefix}-out-usd`" class="mb-1 block text-xs font-medium text-fg-muted">
                输出 {{ form.currency === "CNY" ? "¥" : "$" }}/1M
              </label>
              <input
                :id="`${fidPrefix}-out-usd`"
                v-model="form.output_usd_per_1m"
                name="output_usd_per_1m"
                type="number"
                step="0.001"
                min="0"
                class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg tabular-nums"
              />
            </div>
            <div>
              <label :for="`${fidPrefix}-sort`" class="mb-1 block text-xs font-medium text-fg-muted">排序权重</label>
              <input
                :id="`${fidPrefix}-sort`"
                v-model="form.sort_order"
                name="sort_order"
                type="number"
                min="0"
                max="10000"
                class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg tabular-nums"
              />
            </div>
          </div>

          <div class="grid gap-3 sm:grid-cols-2">
            <div>
              <label :for="`${fidPrefix}-pricing-mode`" class="mb-1 block text-xs font-medium text-fg-muted">
                分时计价模式（仅影响后台成本统计，不改变积分倍率）
              </label>
              <select
                :id="`${fidPrefix}-pricing-mode`"
                v-model="form.pricing_mode"
                name="pricing_mode"
                class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg"
              >
                <option value="standard">标准全天（不按时段打折）</option>
                <option value="auto_offpeak">DeepSeek 自动分时（工作日 9:00–12:00 / 14:00–18:00 高峰，其余空闲）</option>
                <option value="offpeak">强制空闲优惠价（全天按空闲折扣计价）</option>
              </select>
            </div>
            <div v-if="form.pricing_mode !== 'standard'">
              <label :for="`${fidPrefix}-offpeak-ratio`" class="mb-1 block text-xs font-medium text-fg-muted">
                空闲时段折扣系数（0.01–1，如半价填 0.5）
              </label>
              <input
                :id="`${fidPrefix}-offpeak-ratio`"
                v-model="form.offpeak_discount_ratio"
                name="offpeak_discount_ratio"
                type="number"
                step="0.01"
                min="0.01"
                max="1"
                class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg tabular-nums"
              />
            </div>
          </div>
        </fieldset>

        <div
          v-if="providerPresets.length > 0"
          class="rounded-xl border border-line bg-sidebar/60 p-3"
        >
          <label :for="`${fidPrefix}-preset`" class="mb-1 block text-xs font-medium text-fg-muted">
            重复供应商一键填充（自动带出 Base URL、密钥、图标与协议）
          </label>
          <select
            :id="`${fidPrefix}-preset`"
            :value="selectedPresetId"
            class="focus-ring h-9 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg"
            @change="applyProviderPreset(($event.target as HTMLSelectElement).value)"
          >
            <option value="">选择已有供应商 / 模型以复用配置...</option>
            <option v-for="preset in providerPresets" :key="preset.id" :value="preset.id">
              {{ preset.provider_name || "未分组" }} · {{ preset.display_name }} ({{ preset.base_url }}){{ preset.has_api_key ? ` · 含密钥 ${preset.api_key_hint}` : "" }}
            </option>
          </select>
        </div>

        <fieldset class="space-y-3 rounded-xl border border-line p-4">
          <legend class="px-1.5 text-xs font-semibold uppercase tracking-wide text-fg-muted">系统角色与能力参数</legend>
          <div>
            <span class="mb-1.5 block text-xs font-medium text-fg-muted">系统内置角色（独占绑定，保存后自动替换旧绑定）</span>
            <div class="flex flex-wrap gap-3">
              <div v-for="role in ROLE_META" :key="role.key" class="flex items-center gap-1.5">
                <input
                  :id="`${fidPrefix}-role-${role.key}`"
                  v-model="form.system_roles"
                  type="checkbox"
                  :value="role.key"
                  class="h-4 w-4 rounded border-line accent-primary"
                />
                <label :for="`${fidPrefix}-role-${role.key}`" class="text-sm text-fg">
                  {{ role.label }} <span class="text-xs text-fg-faint">({{ role.key }})</span>
                </label>
              </div>
            </div>
          </div>

          <div class="grid gap-3 sm:grid-cols-3">
            <div>
              <label :for="`${fidPrefix}-think-style`" class="mb-1 block text-xs font-medium text-fg-muted">思考参数协议</label>
              <select
                :id="`${fidPrefix}-think-style`"
                v-model="form.thinking_param_style"
                name="thinking_param_style"
                class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg"
              >
                <option v-for="st in THINKING_STYLES" :key="st.value" :value="st.value">{{ st.label }}</option>
              </select>
            </div>
            <div>
              <label :for="`${fidPrefix}-ctx`" class="mb-1 block text-xs font-medium text-fg-muted">上下文窗口 (tokens)</label>
              <input
                :id="`${fidPrefix}-ctx`"
                v-model="form.context_window"
                type="number"
                min="1024"
                class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg tabular-nums"
              />
            </div>
            <div>
              <label :for="`${fidPrefix}-max-out`" class="mb-1 block text-xs font-medium text-fg-muted">最大输出 (tokens)</label>
              <input
                :id="`${fidPrefix}-max-out`"
                v-model="form.max_output_tokens"
                type="number"
                min="256"
                class="focus-ring h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg tabular-nums"
              />
            </div>
          </div>

          <div class="flex flex-wrap gap-x-5 gap-y-2 pt-1 text-sm text-fg">
            <label class="inline-flex items-center gap-1.5">
              <input v-model="form.supports_thinking" type="checkbox" class="h-4 w-4 accent-primary" />
              支持深度思考
            </label>
            <label class="inline-flex items-center gap-1.5">
              <input v-model="form.supports_vision" type="checkbox" class="h-4 w-4 accent-primary" />
              支持视觉图像
            </label>
            <label class="inline-flex items-center gap-1.5">
              <input v-model="form.supports_native_pdf" type="checkbox" class="h-4 w-4 accent-primary" />
              支持原生 PDF
            </label>
            <label class="inline-flex items-center gap-1.5">
              <input v-model="form.supports_tools" type="checkbox" class="h-4 w-4 accent-primary" />
              支持工具调用
            </label>
            <label class="inline-flex items-center gap-1.5">
              <input v-model="form.is_user_selectable" type="checkbox" class="h-4 w-4 accent-primary" />
              前端模型切换器可见
            </label>
            <label class="inline-flex items-center gap-1.5">
              <input v-model="form.desktop_enabled" type="checkbox" class="h-4 w-4 accent-primary" />
              允许 Desktop 网关调用
            </label>
            <label class="inline-flex items-center gap-1.5">
              <input v-model="form.is_enabled" type="checkbox" class="h-4 w-4 accent-primary" />
              启用此模型
            </label>
          </div>
        </fieldset>

        <div class="flex justify-end gap-2 pt-2">
          <BaseButton type="button" variant="secondary" @click="closeModal">取消</BaseButton>
          <BaseButton type="submit" variant="primary" :loading="saving">
            {{ editingItem ? "保存修改" : "创建模型" }}
          </BaseButton>
        </div>
      </form>
    </BaseModal>

    <!-- Delete Confirmation Modal -->
    <BaseModal :open="!!deleteTarget" title="确认删除模型" width="420px" @close="deleteTarget = null">
      <p class="text-sm text-fg-muted">
        确定要删除模型 <strong class="text-fg">{{ deleteTarget?.display_name }}</strong>（<code>{{ deleteTarget?.slug }}</code>）吗？历史账单记录将保留，但用户将无法再选择该模型。
      </p>
      <div class="mt-5 flex justify-end gap-2">
        <BaseButton type="button" variant="secondary" autofocus @click="deleteTarget = null">取消</BaseButton>
        <BaseButton type="button" variant="danger" :loading="deleting" @click="confirmDelete">确认删除</BaseButton>
      </div>
    </BaseModal>
  </section>
</template>

<style scoped>
.models-table-wrapper {
  overflow: auto;
  max-inline-size: 100%;
  container-type: inline-size;
}

.models-table {
  border-collapse: separate;
  border-spacing: 0;
}

.models-table thead {
  position: sticky;
  inset-block-start: 0;
  z-index: 1;
}

@container (width < 760px) {
  .models-table,
  .models-table thead,
  .models-table tbody,
  .models-table tr,
  .models-table th,
  .models-table td {
    display: block;
    width: 100%;
    text-align: left;
  }

  .models-table thead {
    display: none;
  }

  .models-table tr {
    margin-block-end: 0.75rem;
    border-bottom: 1px solid var(--color-line, #e5e7eb);
    padding: 0.5rem 0;
  }

  .models-table {
    --label-tier: "最低等级";
    --label-mult: "积分倍率";
    --label-cap: "能力";
    --label-role: "角色与状态";
    --label-actions: "操作";
  }

  .models-table td:nth-child(2)::before {
    content: var(--label-tier) ": ";
    font-weight: 500;
    color: var(--color-fg-muted, #6b7280);
  }
  .models-table td:nth-child(3)::before {
    content: var(--label-mult) ": ";
    font-weight: 500;
    color: var(--color-fg-muted, #6b7280);
  }
  .models-table td:nth-child(4)::before {
    content: var(--label-cap) ": ";
    font-weight: 500;
    color: var(--color-fg-muted, #6b7280);
  }
  .models-table td:nth-child(5)::before {
    content: var(--label-role) ": ";
    font-weight: 500;
    color: var(--color-fg-muted, #6b7280);
  }
  .models-table td:nth-child(6)::before {
    content: var(--label-actions) ": ";
    font-weight: 500;
    color: var(--color-fg-muted, #6b7280);
  }
}
</style>
