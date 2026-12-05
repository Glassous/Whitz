<script setup lang="ts">
import { computed, onMounted, reactive, ref, useId } from "vue";
import { api, readableError } from "../api/client";
import type {
  AdminImageModelItem,
  AdminImageModelList,
  AdminImageModelPayload,
  AdminImageStats,
  AdminModelItem,
  AdminModelList,
  AdminModelProbeResult,
  MembershipTier,
} from "../types";
import BaseBadge from "../components/ui/BaseBadge.vue";
import BaseButton from "../components/ui/BaseButton.vue";
import BaseModal from "../components/ui/BaseModal.vue";
import Icon from "../components/ui/Icon.vue";
import ModelIcon, { MODEL_ICON_OPTIONS } from "../components/common/ModelIcon.vue";

const ALL_RATIOS = ["1:1", "3:4", "4:3", "9:16", "16:9"] as const;
const DEFAULT_SIZE_MAP: Record<string, string> = {
  "1:1": "1024x1024",
  "3:4": "1024x1365",
  "4:3": "1365x1024",
  "9:16": "1024x1792",
  "16:9": "1792x1024",
};

const TIER_META: Record<MembershipTier, { label: string; tone: "gray" | "brand" | "amber" }> = {
  free: { label: "Free 免费可用", tone: "gray" },
  plus: { label: "Plus 专属", tone: "brand" },
  pro: { label: "Pro 专属", tone: "amber" },
};

const fidPrefix = useId();
const listData = ref<AdminImageModelList | null>(null);
const llmModels = ref<AdminModelItem[]>([]);
const stats = ref<AdminImageStats | null>(null);
const displayCurrency = ref<"USD" | "CNY">("CNY");
const fxUsdToCny = 7.25;

const loading = ref(false);
const error = ref<string | null>(null);
const statusMessage = ref<string | null>(null);

const modalOpen = ref(false);
const editingItem = ref<AdminImageModelItem | null>(null);
const saving = ref(false);
const formError = ref<string | null>(null);
const showApiKey = ref(false);

const probingDraft = ref(false);
const probeResult = ref<AdminModelProbeResult | null>(null);
const probeError = ref<string | null>(null);
const probingRowId = ref<string | null>(null);

const deleteTarget = ref<AdminImageModelItem | null>(null);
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
  copy_api_key_from_model_id: "",
  clear_api_key: false,
  min_tier: "free" as MembershipTier,
  credits_per_image: "5",
  currency: "USD" as "USD" | "CNY",
  price_per_image: "0.04",
  supported_ratios: ["1:1", "3:4", "4:3", "9:16", "16:9"] as string[],
  size_map: { ...DEFAULT_SIZE_MAP } as Record<string, string>,
  supports_edits: true,
  is_default: false,
  is_user_selectable: true,
  is_enabled: true,
  sort_order: "100",
});

const items = computed(() => listData.value?.items ?? []);

interface ProviderPresetItem {
  id: string;
  sourceKind: "image" | "llm";
  display_name: string;
  provider_name: string;
  icon: string;
  base_url: string;
  has_api_key: boolean;
  api_key_hint: string;
  currency: "USD" | "CNY";
}

const providerPresets = computed<ProviderPresetItem[]>(() => {
  const imgPresets: ProviderPresetItem[] = items.value
    .filter((item) => !editingItem.value || item.id !== editingItem.value.id)
    .map((m) => ({
      id: m.id,
      sourceKind: "image",
      display_name: m.display_name,
      provider_name: m.provider_name,
      icon: m.icon,
      base_url: m.base_url,
      has_api_key: m.has_api_key,
      api_key_hint: m.api_key_hint,
      currency: m.currency,
    }));
  const llmPresets: ProviderPresetItem[] = llmModels.value.map((m) => ({
    id: m.id,
    sourceKind: "llm",
    display_name: m.display_name,
    provider_name: m.provider_name,
    icon: m.icon,
    base_url: m.base_url,
    has_api_key: m.has_api_key,
    api_key_hint: m.api_key_hint,
    currency: m.currency,
  }));
  return [...imgPresets, ...llmPresets];
});

const copiedKeySource = computed(() =>
  form.copy_api_key_from_model_id
    ? providerPresets.value.find((m) => m.id === form.copy_api_key_from_model_id) ?? null
    : null,
);
const selectedPresetId = ref("");

function applyProviderPreset(sourceId: string) {
  selectedPresetId.value = sourceId;
  const src = providerPresets.value.find((m) => m.id === sourceId);
  if (!src) return;
  form.provider_name = src.provider_name || "";
  form.base_url = src.base_url;
  form.icon = src.icon || "";
  form.currency = src.currency === "CNY" ? "CNY" : "USD";
  if (src.has_api_key) {
    form.copy_api_key_from_model_id = src.id;
    form.api_key = "";
    form.clear_api_key = false;
  } else {
    form.copy_api_key_from_model_id = "";
  }
}

const convertedTotalCost = computed(() => {
  if (!stats.value) return "0.00";
  const usd = stats.value.total_cost_usd || 0;
  const cny = stats.value.total_cost_cny || 0;
  if (displayCurrency.value === "CNY") {
    return (cny + usd * fxUsdToCny).toFixed(2);
  }
  return (usd + cny / fxUsdToCny).toFixed(4);
});

async function loadAll() {
  loading.value = true;
  error.value = null;
  try {
    const [mRes, sRes, llmRes] = await Promise.all([
      api.get<AdminImageModelList>("/api/admin/image-models"),
      api.get<AdminImageStats>("/api/admin/image-models/stats?days=30"),
      api.get<AdminModelList>("/api/admin/models").catch(() => ({ items: [] as AdminModelItem[] })),
    ]);
    listData.value = mRes;
    stats.value = sRes;
    llmModels.value = llmRes.items ?? [];
  } catch (err) {
    error.value = readableError(err);
  } finally {
    loading.value = false;
  }
}

function openCreate() {
  editingItem.value = null;
  form.display_name = "";
  form.slug = "";
  form.provider_name = "";
  form.icon = "openai";
  form.description = "";
  form.base_url = "https://api.openai.com/v1";
  form.upstream_model = "gpt-image-1";
  form.api_key = "";
  form.copy_api_key_from_model_id = "";
  selectedPresetId.value = "";
  form.clear_api_key = false;
  form.min_tier = "free";
  form.credits_per_image = "5";
  form.currency = "USD";
  form.price_per_image = "0.04";
  form.supported_ratios = [...ALL_RATIOS];
  form.size_map = { ...DEFAULT_SIZE_MAP };
  form.supports_edits = true;
  form.is_default = items.value.length === 0;
  form.is_user_selectable = true;
  form.is_enabled = true;
  form.sort_order = String((items.value.length + 1) * 10);
  formError.value = null;
  probeResult.value = null;
  probeError.value = null;
  showApiKey.value = false;
  modalOpen.value = true;
}

function openEdit(item: AdminImageModelItem) {
  editingItem.value = item;
  form.display_name = item.display_name;
  form.slug = item.slug;
  form.provider_name = item.provider_name;
  form.icon = item.icon || "";
  form.description = item.description;
  form.base_url = item.base_url;
  form.upstream_model = item.upstream_model;
  form.api_key = "";
  form.copy_api_key_from_model_id = "";
  selectedPresetId.value = "";
  form.clear_api_key = false;
  form.min_tier = item.min_tier;
  form.credits_per_image = String(item.credits_per_image);
  form.currency = item.currency === "CNY" ? "CNY" : "USD";
  form.price_per_image = String(item.price_per_image);
  form.supported_ratios = [...item.supported_ratios];
  form.size_map = { ...DEFAULT_SIZE_MAP, ...item.size_map };
  form.supports_edits = item.supports_edits;
  form.is_default = item.is_default;
  form.is_user_selectable = item.is_user_selectable;
  form.is_enabled = item.is_enabled;
  form.sort_order = String(item.sort_order);
  formError.value = null;
  probeResult.value = null;
  probeError.value = null;
  showApiKey.value = false;
  modalOpen.value = true;
}

function toggleRatio(ratio: string) {
  if (form.supported_ratios.includes(ratio)) {
    if (form.supported_ratios.length <= 1) return;
    form.supported_ratios = form.supported_ratios.filter((r) => r !== ratio);
  } else {
    form.supported_ratios = [...form.supported_ratios, ratio];
  }
}

function buildPayload(): AdminImageModelPayload {
  const credits = Number(form.credits_per_image);
  const price = Number(form.price_per_image);
  const sortOrder = Number(form.sort_order);
  const payload: AdminImageModelPayload = {
    slug: form.slug.trim() || undefined,
    display_name: form.display_name.trim(),
    description: form.description.trim(),
    provider_name: form.provider_name.trim(),
    icon: form.icon.trim(),
    base_url: form.base_url.trim(),
    upstream_model: form.upstream_model.trim(),
    min_tier: form.min_tier,
    credits_per_image: Number.isFinite(credits) && credits >= 0 ? credits : 5,
    currency: form.currency,
    price_per_image: Number.isFinite(price) && price >= 0 ? price : 0,
    supported_ratios: form.supported_ratios.length ? form.supported_ratios : ["1:1"],
    size_map: { ...form.size_map },
    supports_edits: form.supports_edits,
    is_default: form.is_default,
    is_user_selectable: form.is_user_selectable,
    is_enabled: form.is_enabled,
    sort_order: Number.isFinite(sortOrder) ? Math.max(0, Math.round(sortOrder)) : 100,
  };
  if (form.clear_api_key) {
    payload.clear_api_key = true;
  } else if (form.api_key.trim()) {
    payload.api_key = form.api_key.trim();
  } else if (form.copy_api_key_from_model_id) {
    payload.copy_api_key_from_model_id = form.copy_api_key_from_model_id;
  }
  return payload;
}

async function saveModel() {
  formError.value = null;
  if (!form.display_name.trim() || !form.base_url.trim() || !form.upstream_model.trim()) {
    formError.value = "请填写显示名称、API Base URL 与上游模型 ID。";
    return;
  }
  saving.value = true;
  try {
    const payload = buildPayload();
    if (editingItem.value) {
      await api.patch(`/api/admin/image-models/${editingItem.value.id}`, payload);
      statusMessage.value = `已更新生图模型「${payload.display_name}」`;
    } else {
      await api.post("/api/admin/image-models", payload);
      statusMessage.value = `已新增生图模型「${payload.display_name}」`;
    }
    modalOpen.value = false;
    await loadAll();
  } catch (err) {
    formError.value = readableError(err);
  } finally {
    saving.value = false;
  }
}

async function probeDraft() {
  probeResult.value = null;
  probeError.value = null;
  probingDraft.value = true;
  try {
    const data = await api.post<AdminModelProbeResult>("/api/admin/image-models/probe", {
      model_id: editingItem.value?.id ?? null,
      copy_api_key_from_model_id: form.copy_api_key_from_model_id || null,
      base_url: form.base_url.trim(),
      upstream_model: form.upstream_model.trim(),
      api_key: form.api_key.trim(),
    });
    probeResult.value = data;
  } catch (err) {
    probeError.value = readableError(err);
  } finally {
    probingDraft.value = false;
  }
}

async function probeRow(item: AdminImageModelItem) {
  probingRowId.value = item.id;
  statusMessage.value = null;
  error.value = null;
  try {
    const data = await api.post<AdminModelProbeResult>("/api/admin/image-models/probe", {
      model_id: item.id,
      base_url: item.base_url,
      upstream_model: item.upstream_model,
      api_key: "",
    });
    if (data.ok) {
      statusMessage.value = `「${item.display_name}」${data.detail} (${data.latency_ms}ms)`;
    } else {
      error.value = `「${item.display_name}」测试未通过：${data.detail}`;
    }
  } catch (err) {
    error.value = readableError(err);
  } finally {
    probingRowId.value = null;
  }
}

async function toggleEnabled(item: AdminImageModelItem) {
  try {
    await api.patch(`/api/admin/image-models/${item.id}`, { is_enabled: !item.is_enabled });
    await loadAll();
  } catch (err) {
    error.value = readableError(err);
  }
}

async function confirmDelete() {
  if (!deleteTarget.value) return;
  deleting.value = true;
  try {
    await api.delete(`/api/admin/image-models/${deleteTarget.value.id}`);
    statusMessage.value = `已删除生图模型「${deleteTarget.value.display_name}」`;
    deleteTarget.value = null;
    await loadAll();
  } catch (err) {
    error.value = readableError(err);
  } finally {
    deleting.value = false;
  }
}

onMounted(loadAll);
</script>

<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 class="text-xl font-semibold tracking-tight text-fg">生图模型管理</h1>
        <p class="mt-1 text-sm text-fg-muted">
          管理 OpenAI-Images 协议生图模型、单次积分定价、多币种真实成本与会员等级可用性。
        </p>
      </div>
      <div class="flex items-center gap-2">
        <div class="inline-flex rounded-xl border border-line bg-surface p-0.5 text-xs">
          <button
            type="button"
            class="rounded-lg px-2.5 py-1 font-medium transition"
            :class="displayCurrency === 'CNY' ? 'bg-accent text-white' : 'text-fg-muted hover:text-fg'"
            @click="displayCurrency = 'CNY'"
          >
            CNY ¥
          </button>
          <button
            type="button"
            class="rounded-lg px-2.5 py-1 font-medium transition"
            :class="displayCurrency === 'USD' ? 'bg-accent text-white' : 'text-fg-muted hover:text-fg'"
            @click="displayCurrency = 'USD'"
          >
            USD $
          </button>
        </div>
        <BaseButton variant="secondary" @click="loadAll" :disabled="loading">刷新</BaseButton>
        <BaseButton @click="openCreate">
          <Icon name="plus" class="mr-1.5 h-4 w-4" />
          新增生图模型
        </BaseButton>
      </div>
    </div>

    <div v-if="stats" class="grid grid-cols-2 gap-3 sm:grid-cols-4">
      <div class="rounded-2xl border border-line bg-surface p-4">
        <p class="text-xs text-fg-muted">近 30 天生图调用</p>
        <p class="mt-1 text-xl font-semibold tabular-nums text-fg">{{ stats.total_calls }}</p>
      </div>
      <div class="rounded-2xl border border-line bg-surface p-4">
        <p class="text-xs text-fg-muted">成功出图</p>
        <p class="mt-1 text-xl font-semibold tabular-nums text-fg">{{ stats.completed_calls }}</p>
      </div>
      <div class="rounded-2xl border border-line bg-surface p-4">
        <p class="text-xs text-fg-muted">累计消耗积分</p>
        <p class="mt-1 text-xl font-semibold tabular-nums text-fg">{{ stats.total_credits }}</p>
      </div>
      <div class="rounded-2xl border border-line bg-surface p-4">
        <p class="text-xs text-fg-muted">折算真实成本 ({{ displayCurrency }})</p>
        <p class="mt-1 text-xl font-semibold tabular-nums text-fg">
          {{ displayCurrency === "CNY" ? "¥" : "$" }}{{ convertedTotalCost }}
        </p>
      </div>
    </div>

    <div v-if="statusMessage" class="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-sm text-emerald-700 dark:text-emerald-300">
      {{ statusMessage }}
    </div>
    <div v-if="error" class="rounded-xl border border-danger/30 bg-danger-weak px-4 py-2.5 text-sm text-danger">
      {{ error }}
    </div>

    <div class="overflow-hidden rounded-2xl border border-line bg-surface">
      <div v-if="loading && !items.length" class="p-8 text-center text-sm text-fg-muted">加载中…</div>
      <div v-else-if="!items.length" class="p-8 text-center text-sm text-fg-muted">
        暂无生图模型，请点击右上角「新增生图模型」接入 OpenAI-Images 协议模型。
      </div>
      <div v-else class="overflow-x-auto">
        <table class="w-full text-left text-sm">
          <thead class="border-b border-line bg-canvas/60 text-xs text-fg-muted">
            <tr>
              <th class="px-4 py-3 font-medium">模型</th>
              <th class="px-4 py-3 font-medium">会员门槛</th>
              <th class="px-4 py-3 font-medium">单次积分 / 真实成本</th>
              <th class="px-4 py-3 font-medium">比例与能力</th>
              <th class="px-4 py-3 font-medium">状态</th>
              <th class="px-4 py-3 text-right font-medium">操作</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-line">
            <tr v-for="item in items" :key="item.id" class="hover:bg-canvas/40">
              <td class="px-4 py-3">
                <div class="flex items-center gap-2.5">
                  <ModelIcon :icon="item.icon" :size="20" />
                  <div>
                    <div class="flex items-center gap-1.5 font-medium text-fg">
                      <span>{{ item.display_name }}</span>
                      <BaseBadge v-if="item.is_default" tone="brand">默认</BaseBadge>
                    </div>
                    <div class="text-xs text-fg-faint">
                      {{ item.upstream_model }} · {{ item.provider_name || item.slug }}
                    </div>
                  </div>
                </div>
              </td>
              <td class="px-4 py-3">
                <BaseBadge :tone="TIER_META[item.min_tier].tone">{{ TIER_META[item.min_tier].label }}</BaseBadge>
              </td>
              <td class="px-4 py-3">
                <div class="font-medium text-fg">{{ item.credits_per_image }} 积分/次</div>
                <div class="text-xs text-fg-faint">
                  成本 {{ item.currency === "CNY" ? "¥" : "$" }}{{ item.price_per_image }}/次
                </div>
              </td>
              <td class="px-4 py-3 text-xs text-fg-muted">
                <div>{{ item.supported_ratios.join(", ") }}</div>
                <div class="mt-0.5 text-fg-faint">
                  {{ item.supports_edits ? "支持改图 (/edits)" : "仅文生图" }}
                </div>
              </td>
              <td class="px-4 py-3">
                <button
                  type="button"
                  class="rounded-full px-2.5 py-0.5 text-xs font-medium"
                  :class="item.is_enabled ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300' : 'bg-canvas text-fg-faint'"
                  @click="toggleEnabled(item)"
                >
                  {{ item.is_enabled ? "已启用" : "已停用" }}
                </button>
              </td>
              <td class="px-4 py-3 text-right">
                <div class="inline-flex items-center gap-1.5">
                  <BaseButton size="sm" variant="secondary" :loading="probingRowId === item.id" @click="probeRow(item)">
                    测试
                  </BaseButton>
                  <BaseButton size="sm" variant="secondary" @click="openEdit(item)">编辑</BaseButton>
                  <BaseButton size="sm" variant="secondary" @click="deleteTarget = item">删除</BaseButton>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <BaseModal :open="modalOpen" :title="editingItem ? '编辑生图模型' : '新增生图模型'" @close="modalOpen = false">
      <div class="space-y-4">
        <div v-if="formError" class="rounded-xl bg-danger-weak px-3 py-2 text-xs text-danger">{{ formError }}</div>

        <div
          v-if="providerPresets.length > 0"
          class="rounded-xl border border-line bg-sidebar/60 p-3"
        >
          <label :for="`${fidPrefix}-preset`" class="mb-1 block text-xs font-medium text-fg-muted">
            重复供应商一键填充（自动带出 Base URL、密钥、服务商与图标，支持复用 LLM 模型配置）
          </label>
          <select
            :id="`${fidPrefix}-preset`"
            :value="selectedPresetId"
            class="h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg"
            @change="applyProviderPreset(($event.target as HTMLSelectElement).value)"
          >
            <option value="">选择已有生图 / LLM 模型以复用 Base URL 与密钥...</option>
            <option v-for="preset in providerPresets" :key="`${preset.sourceKind}-${preset.id}`" :value="preset.id">
              [{{ preset.sourceKind === "llm" ? "LLM" : "生图" }}] {{ preset.provider_name || "未分组" }} · {{ preset.display_name }} ({{ preset.base_url }}){{ preset.has_api_key ? ` · 含密钥 ${preset.api_key_hint}` : "" }}
            </option>
          </select>
        </div>

        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label :for="`${fidPrefix}-name`" class="mb-1 block text-xs font-medium text-fg-muted">显示名称</label>
            <input :id="`${fidPrefix}-name`" v-model="form.display_name" class="h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg" placeholder="GPT Image 1" />
          </div>
          <div>
            <label :for="`${fidPrefix}-slug`" class="mb-1 block text-xs font-medium text-fg-muted">Slug</label>
            <input :id="`${fidPrefix}-slug`" v-model="form.slug" class="h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg" placeholder="留空自动生成" />
          </div>
          <div>
            <label :for="`${fidPrefix}-provider`" class="mb-1 block text-xs font-medium text-fg-muted">服务商</label>
            <input :id="`${fidPrefix}-provider`" v-model="form.provider_name" class="h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg" placeholder="OpenAI / SiliconFlow" />
          </div>
          <div>
            <label :for="`${fidPrefix}-icon`" class="mb-1 block text-xs font-medium text-fg-muted">图标</label>
            <select :id="`${fidPrefix}-icon`" v-model="form.icon" class="h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg">
              <option value="">默认</option>
              <option v-for="opt in MODEL_ICON_OPTIONS" :key="opt.key" :value="opt.key">{{ opt.label }}</option>
            </select>
          </div>
        </div>

        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label :for="`${fidPrefix}-url`" class="mb-1 block text-xs font-medium text-fg-muted">Base URL</label>
            <input :id="`${fidPrefix}-url`" v-model="form.base_url" class="h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg" placeholder="https://api.openai.com/v1" />
          </div>
          <div>
            <label :for="`${fidPrefix}-upstream`" class="mb-1 block text-xs font-medium text-fg-muted">上游模型 ID</label>
            <input :id="`${fidPrefix}-upstream`" v-model="form.upstream_model" class="h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg" placeholder="gpt-image-1 / dall-e-3" />
          </div>
        </div>

        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label :for="`${fidPrefix}-key`" class="mb-1 block text-xs font-medium text-fg-muted">
              API Key
              <template v-if="copiedKeySource && !form.api_key.trim()">
                （已关联复用「{{ copiedKeySource.display_name }}」的密钥 {{ copiedKeySource.api_key_hint }}，留空即可）
              </template>
              <template v-else-if="editingItem?.has_api_key">
                （已保存 {{ editingItem.api_key_hint }}，留空保持不变）
              </template>
            </label>
            <input
              :id="`${fidPrefix}-key`"
              v-model="form.api_key"
              :type="showApiKey ? 'text' : 'password'"
              class="h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg"
              :placeholder="copiedKeySource ? '已关联复用密钥，留空即可' : editingItem?.has_api_key ? '留空保持不变' : 'sk-...'"
            />
          </div>
          <div>
            <label :for="`${fidPrefix}-copy`" class="mb-1 block text-xs font-medium text-fg-muted">或仅复用已有密钥（生图 / LLM）</label>
            <select :id="`${fidPrefix}-copy`" v-model="form.copy_api_key_from_model_id" class="h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg">
              <option value="">不复用</option>
              <option v-for="p in providerPresets" :key="`key-${p.sourceKind}-${p.id}`" :value="p.id">
                [{{ p.sourceKind === "llm" ? "LLM" : "生图" }}] {{ p.display_name }}{{ p.has_api_key ? ` (${p.api_key_hint})` : " (无密钥)" }}
              </option>
            </select>
          </div>
        </div>

        <div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div>
            <label class="mb-1 block text-xs font-medium text-fg-muted">会员门槛</label>
            <select v-model="form.min_tier" class="h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg">
              <option value="free">Free</option>
              <option value="plus">Plus</option>
              <option value="pro">Pro</option>
            </select>
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium text-fg-muted">单次积分</label>
            <input v-model="form.credits_per_image" type="number" min="0" step="0.5" class="h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium text-fg-muted">成本币种</label>
            <select v-model="form.currency" class="h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg">
              <option value="USD">USD $</option>
              <option value="CNY">CNY ¥</option>
            </select>
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium text-fg-muted">单次真实成本</label>
            <input v-model="form.price_per_image" type="number" min="0" step="0.001" class="h-10 w-full rounded-xl border border-line bg-canvas px-3 text-sm text-fg" />
          </div>
        </div>

        <div>
          <label class="mb-1.5 block text-xs font-medium text-fg-muted">支持比例与像素映射</label>
          <div class="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <div v-for="r in ALL_RATIOS" :key="r" class="flex items-center gap-2 rounded-xl border border-line bg-canvas px-3 py-1.5">
              <input type="checkbox" :checked="form.supported_ratios.includes(r)" @change="toggleRatio(r)" />
              <span class="w-10 text-xs font-medium text-fg">{{ r }}</span>
              <input v-model="form.size_map[r]" class="h-7 min-w-0 flex-1 rounded-lg border border-line bg-surface px-2 text-xs text-fg" />
            </div>
          </div>
        </div>

        <div class="flex flex-wrap gap-4 text-xs text-fg">
          <label class="inline-flex items-center gap-1.5"><input v-model="form.supports_edits" type="checkbox" /> 支持改图 (/images/edits)</label>
          <label class="inline-flex items-center gap-1.5"><input v-model="form.is_default" type="checkbox" /> 设为默认生图模型</label>
          <label class="inline-flex items-center gap-1.5"><input v-model="form.is_user_selectable" type="checkbox" /> 允许用户在设置中选定</label>
          <label class="inline-flex items-center gap-1.5"><input v-model="form.is_enabled" type="checkbox" /> 启用</label>
        </div>

        <div v-if="probeResult" class="rounded-xl px-3 py-2 text-xs" :class="probeResult.ok ? 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-300' : 'bg-danger-weak text-danger'">
          {{ probeResult.detail }} ({{ probeResult.latency_ms }}ms)
        </div>
        <div v-if="probeError" class="rounded-xl bg-danger-weak px-3 py-2 text-xs text-danger">{{ probeError }}</div>

        <div class="flex items-center justify-between pt-2">
          <BaseButton variant="secondary" :loading="probingDraft" @click="probeDraft">测试连通性</BaseButton>
          <div class="flex gap-2">
            <BaseButton variant="secondary" @click="modalOpen = false">取消</BaseButton>
            <BaseButton :loading="saving" @click="saveModel">保存</BaseButton>
          </div>
        </div>
      </div>
    </BaseModal>

    <BaseModal :open="!!deleteTarget" title="确认删除生图模型" @close="deleteTarget = null">
      <p class="text-sm text-fg-muted">确定要删除「{{ deleteTarget?.display_name }}」吗？</p>
      <div class="mt-4 flex justify-end gap-2">
        <BaseButton variant="secondary" @click="deleteTarget = null">取消</BaseButton>
        <BaseButton :loading="deleting" @click="confirmDelete">确认删除</BaseButton>
      </div>
    </BaseModal>
  </div>
</template>
