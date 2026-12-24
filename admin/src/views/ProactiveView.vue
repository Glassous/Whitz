<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { api } from "../api/client";
import BaseBadge from "../components/ui/BaseBadge.vue";
import BaseButton from "../components/ui/BaseButton.vue";
import BaseModal from "../components/ui/BaseModal.vue";
import FormError from "../components/ui/FormError.vue";
import {
  CATEGORY_LABELS,
  TRIGGER_TYPE_LABELS,
  budgetRatioPct,
  degradedReasonLabel,
  formatPct,
} from "../lib/proactive";

interface GlobalConfig {
  enabled: boolean;
  image_enabled: boolean;
  default_weekly_limit: number;
  monthly_global_budget_usd: number;
  monthly_global_budget_cny: number;
  monthly_user_budget_usd: number;
  monthly_user_budget_cny: number;
  image_model_id: string | null;
  max_images_per_tick: number;
}

interface ImageModelOption {
  id: string;
  display_name: string;
  supports_edits: boolean;
  is_enabled: boolean;
  is_default: boolean;
  currency: string;
  price_per_image: number;
}

interface TriggerStats {
  sent: number;
  opened: number;
  replied: number;
  opted_out: number;
  images_generated: number;
  avatar_blended: number;
  degraded_count: number;
  open_rate_pct: number;
  reply_rate_pct: number;
  opt_out_rate_pct: number;
}

interface TemplateVariant {
  key: string;
  title: string;
  body: string;
}

interface TriggerItem {
  id: string;
  slug: string;
  name: string;
  category: "festival" | "milestone" | "reactivation" | "campaign";
  trigger_type: "solar" | "lunar" | "birthday" | "anniversary" | "reactivation" | "manual";
  calendar_rule: Record<string, any>;
  date_overrides: Record<string, string>;
  schedule_date: string | null;
  theme: string;
  emoji: string;
  badge_text: string;
  send_window_start: string;
  send_window_end: string;
  priority: number;
  enabled: boolean;
  allow_image: boolean;
  image_min_tier: "free" | "plus" | "pro";
  llm_min_tier: "free" | "plus" | "pro";
  avatar_blend_enabled: boolean;
  templates: TemplateVariant[];
  llm_prompt_hint: string;
  image_prompt_template: string;
  target_tiers: ("free" | "plus" | "pro")[];
  target_user_ids: string[] | null;
  stats: TriggerStats;
}

interface CalendarRow {
  date: string;
  year: string;
  lunar_label: string;
  trigger_id: string;
  slug: string;
  name: string;
  category: string;
  trigger_type: string;
  emoji: string;
  priority: number;
  enabled: boolean;
  overridden: boolean;
  send_window: string;
}

interface AdminEventRow {
  id: string;
  user_email: string | null;
  user_display_name: string | null;
  topic: string;
  tier: string | null;
  variant_key: string | null;
  summary: string;
  avatar_blended: boolean;
  image_file_id: string | null;
  degraded_reason: string | null;
  cost_currency: string | null;
  cost_amount: number;
  opened_at: string | null;
  replied_at: string | null;
  opted_out_at: string | null;
  created_at: string | null;
}

interface VariantStat {
  variant_key: string;
  title: string;
  body: string;
  sent: number;
  opened: number;
  replied: number;
  opted_out: number;
  open_rate_pct: number;
  reply_rate_pct: number;
  opt_out_rate_pct: number;
}

const activeTab = ref<"triggers" | "calendar" | "events">("triggers");
const loading = ref(true);
const error = ref<string | null>(null);
const toast = ref<string | null>(null);

const config = ref<GlobalConfig>({
  enabled: true,
  image_enabled: true,
  default_weekly_limit: 2,
  monthly_global_budget_usd: 20,
  monthly_global_budget_cny: 140,
  monthly_user_budget_usd: 1,
  monthly_user_budget_cny: 7,
  image_model_id: null,
  max_images_per_tick: 4,
});
const monthlySpend = ref<{ USD: number; CNY: number }>({ USD: 0, CNY: 0 });
const imageModels = ref<ImageModelOption[]>([]);
const overview = ref({
  sent: 0,
  opened: 0,
  replied: 0,
  opted_out: 0,
  open_rate_pct: 0,
  reply_rate_pct: 0,
  opt_out_rate_pct: 0,
  images_generated: 0,
  avatar_blended: 0,
  degraded_count: 0,
});
const triggers = ref<TriggerItem[]>([]);
const calendarRows = ref<CalendarRow[]>([]);
const events = ref<AdminEventRow[]>([]);
const eventsTotal = ref(0);
const degradedOnly = ref(false);

const configModalOpen = ref(false);
const savingConfig = ref(false);
const configDraft = ref<GlobalConfig>({ ...config.value });

const editModalOpen = ref(false);
const editingId = ref<string | null>(null);
const savingTrigger = ref(false);
const triggerDraft = ref({
  slug: "",
  name: "",
  category: "campaign" as TriggerItem["category"],
  trigger_type: "manual" as TriggerItem["trigger_type"],
  schedule_date: "",
  theme: "campaign_brand",
  emoji: "✨",
  badge_text: "专属彩蛋",
  send_window_start: "09:00",
  send_window_end: "21:00",
  priority: 50,
  enabled: true,
  allow_image: true,
  image_min_tier: "pro" as "free" | "plus" | "pro",
  llm_min_tier: "plus" as "free" | "plus" | "pro",
  avatar_blend_enabled: true,
  llm_prompt_hint: "",
  image_prompt_template: "",
  templates_json: '[{"key":"v1","title":"专属问候","body":"{user_name}，为你准备了一份今日份小彩蛋！"}]',
  date_overrides_json: "{}",
});

const previewModalOpen = ref(false);
const previewTarget = ref<TriggerItem | null>(null);
const previewTier = ref<"free" | "plus" | "pro">("pro");
const previewIncludeImage = ref(true);
const previewEmail = ref("");
const previewLoading = ref(false);
const previewSending = ref(false);
const previewResult = ref<Record<string, any> | null>(null);
const variantStats = ref<VariantStat[]>([]);

const usdPct = computed(() => budgetRatioPct(monthlySpend.value.USD, config.value.monthly_global_budget_usd));
const cnyPct = computed(() => budgetRatioPct(monthlySpend.value.CNY, config.value.monthly_global_budget_cny));

function flash(msg: string) {
  toast.value = msg;
  window.setTimeout(() => {
    if (toast.value === msg) toast.value = null;
  }, 4500);
}

async function loadAll() {
  loading.value = true;
  error.value = null;
  try {
    const [cfgRes, ovRes, trRes, calRes] = await Promise.all([
      api.get<{ config: GlobalConfig; monthly_spend: { USD: number; CNY: number }; image_models: ImageModelOption[] }>(
        "/admin/proactive/config",
      ),
      api.get<any>("/admin/proactive/overview?days=30"),
      api.get<TriggerItem[]>("/admin/proactive/triggers?days=30"),
      api.get<CalendarRow[]>("/admin/proactive/calendar-preview?days=90"),
    ]);
    config.value = cfgRes.config;
    monthlySpend.value = cfgRes.monthly_spend;
    imageModels.value = cfgRes.image_models;
    overview.value = ovRes;
    triggers.value = trRes;
    calendarRows.value = calRes;
    await loadEvents();
  } catch (e: any) {
    error.value = e?.detail?.detail ?? e?.message ?? "加载主动消息看板失败";
  } finally {
    loading.value = false;
  }
}

async function loadEvents() {
  try {
    const q = degradedOnly.value ? "&degraded_only=true" : "";
    const res = await api.get<{ total: number; items: AdminEventRow[] }>(`/admin/proactive/events?limit=50${q}`);
    eventsTotal.value = res.total;
    events.value = res.items;
  } catch {
    /* ignore */
  }
}

async function toggleKillSwitch(field: "enabled" | "image_enabled") {
  error.value = null;
  try {
    const next = !config.value[field];
    const updated = await api.patch<GlobalConfig>("/admin/proactive/config", { [field]: next });
    config.value = updated;
    flash(
      field === "enabled"
        ? next
          ? "全局主动消息已恢复"
          : "已触发全局 Kill Switch（停止一切主动发送）"
        : next
          ? "主动生图已恢复"
          : "已熔断主动生图（仅发纯文案）",
    );
  } catch (e: any) {
    error.value = e?.detail?.detail ?? e?.message ?? "操作失败";
  }
}

function openConfigModal() {
  configDraft.value = { ...config.value };
  configModalOpen.value = true;
}

async function saveConfig() {
  savingConfig.value = true;
  error.value = null;
  try {
    const payload = {
      ...configDraft.value,
      clear_image_model: !configDraft.value.image_model_id,
      image_model_id: configDraft.value.image_model_id || null,
    };
    config.value = await api.patch<GlobalConfig>("/admin/proactive/config", payload);
    configModalOpen.value = false;
    flash("全局护栏与预算配置已保存");
  } catch (e: any) {
    error.value = e?.detail?.detail ?? e?.message ?? "保存失败";
  } finally {
    savingConfig.value = false;
  }
}

async function toggleTriggerEnabled(tr: TriggerItem) {
  try {
    const updated = await api.patch<TriggerItem>(`/admin/proactive/triggers/${tr.id}`, {
      enabled: !tr.enabled,
    });
    tr.enabled = updated.enabled;
    flash(`「${tr.name}」已${updated.enabled ? "启用" : "停用"}`);
  } catch (e: any) {
    error.value = e?.detail?.detail ?? e?.message ?? "切换状态失败";
  }
}

function openCreateModal() {
  editingId.value = null;
  triggerDraft.value = {
    slug: "",
    name: "",
    category: "campaign",
    trigger_type: "manual",
    schedule_date: "",
    theme: "campaign_brand",
    emoji: "✨",
    badge_text: "专属彩蛋",
    send_window_start: "09:00",
    send_window_end: "21:00",
    priority: 60,
    enabled: true,
    allow_image: true,
    image_min_tier: "pro",
    llm_min_tier: "plus",
    avatar_blend_enabled: true,
    llm_prompt_hint: "",
    image_prompt_template: "",
    templates_json: JSON.stringify(
      [{ key: "v1", title: "专属问候", body: "{user_name}，为你准备了一份今日份小彩蛋！" }],
      null,
      2,
    ),
    date_overrides_json: "{}",
  };
  editModalOpen.value = true;
}

function openEditModal(tr: TriggerItem) {
  editingId.value = tr.id;
  triggerDraft.value = {
    slug: tr.slug,
    name: tr.name,
    category: tr.category,
    trigger_type: tr.trigger_type,
    schedule_date: tr.schedule_date || "",
    theme: tr.theme,
    emoji: tr.emoji,
    badge_text: tr.badge_text,
    send_window_start: tr.send_window_start,
    send_window_end: tr.send_window_end,
    priority: tr.priority,
    enabled: tr.enabled,
    allow_image: tr.allow_image,
    image_min_tier: tr.image_min_tier,
    llm_min_tier: tr.llm_min_tier,
    avatar_blend_enabled: tr.avatar_blend_enabled,
    llm_prompt_hint: tr.llm_prompt_hint,
    image_prompt_template: tr.image_prompt_template,
    templates_json: JSON.stringify(tr.templates || [], null, 2),
    date_overrides_json: JSON.stringify(tr.date_overrides || {}, null, 2),
  };
  editModalOpen.value = true;
}

async function saveTrigger() {
  savingTrigger.value = true;
  error.value = null;
  try {
    const templates = JSON.parse(triggerDraft.value.templates_json || "[]");
    const dateOverrides = JSON.parse(triggerDraft.value.date_overrides_json || "{}");
    const payload = {
      name: triggerDraft.value.name,
      category: triggerDraft.value.category,
      trigger_type: triggerDraft.value.trigger_type,
      schedule_date: triggerDraft.value.schedule_date || null,
      clear_schedule_date: !triggerDraft.value.schedule_date,
      theme: triggerDraft.value.theme,
      emoji: triggerDraft.value.emoji,
      badge_text: triggerDraft.value.badge_text,
      send_window_start: triggerDraft.value.send_window_start,
      send_window_end: triggerDraft.value.send_window_end,
      priority: Number(triggerDraft.value.priority || 50),
      enabled: triggerDraft.value.enabled,
      allow_image: triggerDraft.value.allow_image,
      image_min_tier: triggerDraft.value.image_min_tier,
      llm_min_tier: triggerDraft.value.llm_min_tier,
      avatar_blend_enabled: triggerDraft.value.avatar_blend_enabled,
      llm_prompt_hint: triggerDraft.value.llm_prompt_hint,
      image_prompt_template: triggerDraft.value.image_prompt_template,
      templates,
      date_overrides: dateOverrides,
    };
    if (editingId.value) {
      await api.patch(`/admin/proactive/triggers/${editingId.value}`, payload);
      flash("触发器已更新");
    } else {
      await api.post("/admin/proactive/triggers", {
        ...payload,
        slug: triggerDraft.value.slug || undefined,
      });
      flash("新活动已创建");
    }
    editModalOpen.value = false;
    await loadAll();
  } catch (e: any) {
    error.value = e?.detail?.detail ?? e?.message ?? "保存失败（请检查 JSON 格式）";
  } finally {
    savingTrigger.value = false;
  }
}

async function openPreviewModal(tr: TriggerItem) {
  previewTarget.value = tr;
  previewResult.value = null;
  variantStats.value = [];
  previewModalOpen.value = true;
  await Promise.all([runPreview(), loadVariants(tr.id)]);
}

async function loadVariants(triggerId: string) {
  try {
    variantStats.value = await api.get<VariantStat[]>(`/admin/proactive/triggers/${triggerId}/variants`);
  } catch {
    variantStats.value = [];
  }
}

async function runPreview() {
  if (!previewTarget.value) return;
  previewLoading.value = true;
  try {
    previewResult.value = await api.post(`/admin/proactive/triggers/${previewTarget.value.id}/preview`, {
      tier: previewTier.value,
      allow_llm: previewTier.value !== "free",
    });
  } catch (e: any) {
    error.value = e?.detail?.detail ?? e?.message ?? "预览失败";
  } finally {
    previewLoading.value = false;
  }
}

async function sendTestToSelf() {
  if (!previewTarget.value) return;
  previewSending.value = true;
  error.value = null;
  try {
    const res = await api.post<any>(`/admin/proactive/triggers/${previewTarget.value.id}/send-test`, {
      target_email: previewEmail.value.trim() || null,
      tier_override: previewTier.value,
      include_image: previewIncludeImage.value,
      allow_llm: previewTier.value !== "free",
    });
    if (res.sent) {
      const imgNote = res.image_file_id
        ? res.avatar_blended
          ? "（已生成头像融合贺卡）"
          : "（已生成节日配图）"
        : res.degraded_reason
          ? `（纯文案：${degradedReasonLabel(res.degraded_reason)}）`
          : "（纯文案）";
      flash(`测试彩蛋已送达主对话 ${imgNote}`);
      await loadAll();
    } else {
      error.value = `未发送：${res.reason || "未知原因"}`;
    }
  } catch (e: any) {
    error.value = e?.detail?.detail ?? e?.message ?? "试发失败";
  } finally {
    previewSending.value = false;
  }
}

async function dispatchManual(tr: TriggerItem) {
  try {
    const dry = await api.post<{ matched_count: number; period: string }>(
      `/admin/proactive/triggers/${tr.id}/dispatch-now`,
      { dry_run: true },
    );
    if (!window.confirm(`确认向约 ${dry.matched_count} 位符合条件的用户立即下发「${tr.name}」（周期 ${dry.period}）？`)) {
      return;
    }
    const res = await api.post<any>(`/admin/proactive/triggers/${tr.id}/dispatch-now`, {
      dry_run: false,
      period: dry.period,
    });
    flash(`群发完成：成功 ${res.sent_count}，跳过 ${res.skipped_count}，降级 ${res.degraded_count}`);
    await loadAll();
  } catch (e: any) {
    error.value = e?.detail?.detail ?? e?.message ?? "群发失败";
  }
}

async function overrideDate(row: CalendarRow) {
  const next = window.prompt(`覆写「${row.name}」${row.year} 年的发送日期（YYYY-MM-DD）：`, row.date);
  if (!next || next.trim() === row.date) return;
  const tr = triggers.value.find((t) => t.id === row.trigger_id);
  if (!tr) return;
  try {
    const overrides = { ...(tr.date_overrides || {}), [row.year]: next.trim() };
    await api.patch(`/admin/proactive/triggers/${tr.id}`, { date_overrides: overrides });
    flash(`已将「${row.name}」${row.year} 年日期覆写为 ${next.trim()}`);
    await loadAll();
  } catch (e: any) {
    error.value = e?.detail?.detail ?? e?.message ?? "覆写失败";
  }
}

onMounted(() => {
  void loadAll();
});
</script>

<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 class="text-[20px] font-semibold tracking-tight text-fg">主动消息与节日彩蛋</h1>
        <p class="mt-1 text-[13px] text-fg-muted">
          管理公/农历节日日历、头像融合生图预算熔断、Kill Switch、A/B 文案与发送漏斗看板。
        </p>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <BaseButton size="sm" variant="secondary" @click="openConfigModal">护栏与预算</BaseButton>
        <BaseButton size="sm" @click="openCreateModal">新建活动</BaseButton>
      </div>
    </div>

    <FormError v-if="error" :message="error" />
    <div v-if="toast" class="rounded-xl bg-success-weak px-4 py-2.5 text-[13px] text-success">
      {{ toast }}
    </div>

    <!-- Kill Switch & Monthly Budget Bar -->
    <div class="grid grid-cols-1 gap-3 lg:grid-cols-3">
      <div class="flex items-center justify-between gap-3 rounded-2xl border border-line bg-sidebar p-4">
        <div>
          <p class="text-[13px] font-semibold text-fg">全局总开关（Kill Switch）</p>
          <p class="mt-0.5 text-[12px] text-fg-faint">
            {{ config.enabled ? "正常运行中，按各触发器窗口投递" : "已紧急熔断，停止一切主动消息" }}
          </p>
        </div>
        <BaseButton
          size="sm"
          :variant="config.enabled ? 'danger' : 'primary'"
          @click="toggleKillSwitch('enabled')"
        >
          {{ config.enabled ? "紧急熔断" : "恢复发送" }}
        </BaseButton>
      </div>

      <div class="flex items-center justify-between gap-3 rounded-2xl border border-line bg-sidebar p-4">
        <div>
          <p class="text-[13px] font-semibold text-fg">主动生图开关</p>
          <p class="mt-0.5 text-[12px] text-fg-faint">
            {{ config.image_enabled ? "Pro 用户享头像融合贺卡" : "已暂停生图，自动降级纯文案" }}
          </p>
        </div>
        <BaseButton
          size="sm"
          :variant="config.image_enabled ? 'secondary' : 'primary'"
          @click="toggleKillSwitch('image_enabled')"
        >
          {{ config.image_enabled ? "暂停生图" : "开启生图" }}
        </BaseButton>
      </div>

      <div class="space-y-2 rounded-2xl border border-line bg-sidebar p-4">
        <div class="flex items-center justify-between text-[12px]">
          <span class="font-semibold text-fg">本月预算水位</span>
          <span class="tabular-nums text-fg-muted">
            ${{ monthlySpend.USD.toFixed(2) }} / ${{ config.monthly_global_budget_usd.toFixed(0) }}
            · ¥{{ monthlySpend.CNY.toFixed(2) }} / ¥{{ config.monthly_global_budget_cny.toFixed(0) }}
          </span>
        </div>
        <div class="h-1.5 overflow-hidden rounded-full bg-surface">
          <div class="h-full rounded-full bg-primary transition-all" :style="{ width: `${Math.max(usdPct, cnyPct)}%` }" />
        </div>
        <p class="text-[11px] text-fg-faint">
          单用户月上限：${{ config.monthly_user_budget_usd.toFixed(2) }} / ¥{{ config.monthly_user_budget_cny.toFixed(2) }}
          · 周上限 {{ config.default_weekly_limit }} 条
        </p>
      </div>
    </div>

    <!-- KPI Cards -->
    <div class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
      <div class="rounded-2xl border border-line bg-sidebar p-3.5">
        <p class="text-[11.5px] text-fg-faint">近 30 日发送</p>
        <p class="mt-1 text-[20px] font-semibold tabular-nums text-fg">{{ overview.sent }}</p>
      </div>
      <div class="rounded-2xl border border-line bg-sidebar p-3.5">
        <p class="text-[11.5px] text-fg-faint">打开率</p>
        <p class="mt-1 text-[20px] font-semibold tabular-nums text-fg">{{ formatPct(overview.open_rate_pct) }}</p>
      </div>
      <div class="rounded-2xl border border-line bg-sidebar p-3.5">
        <p class="text-[11.5px] text-fg-faint">回复率</p>
        <p class="mt-1 text-[20px] font-semibold tabular-nums text-fg">{{ formatPct(overview.reply_rate_pct) }}</p>
      </div>
      <div class="rounded-2xl border border-line bg-sidebar p-3.5">
        <p class="text-[11.5px] text-fg-faint">关闭率</p>
        <p class="mt-1 text-[20px] font-semibold tabular-nums text-fg">{{ formatPct(overview.opt_out_rate_pct) }}</p>
      </div>
      <div class="rounded-2xl border border-line bg-sidebar p-3.5">
        <p class="text-[11.5px] text-fg-faint">生图 / 头像融合</p>
        <p class="mt-1 text-[20px] font-semibold tabular-nums text-fg">
          {{ overview.images_generated }} / {{ overview.avatar_blended }}
        </p>
      </div>
      <div class="rounded-2xl border border-line bg-sidebar p-3.5">
        <p class="text-[11.5px] text-fg-faint">降级次数</p>
        <p class="mt-1 text-[20px] font-semibold tabular-nums text-fg">{{ overview.degraded_count }}</p>
      </div>
    </div>

    <!-- Tabs -->
    <div class="flex gap-1 border-b border-line">
      <button
        v-for="tab in [
          { key: 'triggers', label: '触发器与活动' },
          { key: 'calendar', label: '未来 90 天日历（农历核对）' },
          { key: 'events', label: `投递明细（${eventsTotal}）` },
        ]"
        :key="tab.key"
        type="button"
        class="-mb-px border-b-2 px-3 py-2 text-[13px] font-medium transition-colors"
        :class="
          activeTab === tab.key
            ? 'border-fg text-fg'
            : 'border-transparent text-fg-muted hover:text-fg'
        "
        @click="activeTab = tab.key as any"
      >
        {{ tab.label }}
      </button>
    </div>

    <div v-if="loading" class="py-12 text-center text-[13px] text-fg-muted">加载中…</div>

    <!-- Tab: Triggers -->
    <div v-else-if="activeTab === 'triggers'" class="overflow-x-auto rounded-2xl border border-line bg-sidebar">
      <table class="w-full min-w-[820px] text-left text-[13px]">
        <thead class="border-b border-line text-[11.5px] text-fg-faint">
          <tr>
            <th class="px-4 py-2.5 font-medium">触发器</th>
            <th class="px-3 py-2.5 font-medium">类型</th>
            <th class="px-3 py-2.5 font-medium">发送窗口</th>
            <th class="px-3 py-2.5 font-medium">生图策略</th>
            <th class="px-3 py-2.5 font-medium">发送/打开/回复/关闭</th>
            <th class="px-3 py-2.5 font-medium">状态</th>
            <th class="px-4 py-2.5 text-right font-medium">操作</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-line">
          <tr v-for="tr in triggers" :key="tr.id" class="hover:bg-hover/40">
            <td class="px-4 py-3">
              <div class="flex items-center gap-2">
                <span class="text-[16px]">{{ tr.emoji }}</span>
                <div>
                  <p class="font-medium text-fg">{{ tr.name }}</p>
                  <p class="font-mono text-[11px] text-fg-faint">
                    {{ tr.slug }} · P{{ tr.priority }}
                  </p>
                </div>
              </div>
            </td>
            <td class="px-3 py-3">
              <BaseBadge tone="gray">{{ CATEGORY_LABELS[tr.category] ?? tr.category }}</BaseBadge>
              <span class="ml-1 text-[11.5px] text-fg-faint">
                {{ TRIGGER_TYPE_LABELS[tr.trigger_type] ?? tr.trigger_type }}
              </span>
            </td>
            <td class="px-3 py-3 font-mono text-[12px] text-fg-muted">
              {{ tr.send_window_start }}–{{ tr.send_window_end }}
            </td>
            <td class="px-3 py-3 text-[12px]">
              <template v-if="tr.allow_image">
                <BaseBadge tone="brand">{{ tr.image_min_tier.toUpperCase() }}+</BaseBadge>
                <span v-if="tr.avatar_blend_enabled" class="ml-1 text-[11px] text-fg-muted">头像融合</span>
              </template>
              <span v-else class="text-fg-faint">仅文案</span>
            </td>
            <td class="px-3 py-3 text-[12px] tabular-nums text-fg-muted">
              {{ tr.stats.sent }} · {{ formatPct(tr.stats.open_rate_pct) }} ·
              {{ formatPct(tr.stats.reply_rate_pct) }} · {{ formatPct(tr.stats.opt_out_rate_pct) }}
            </td>
            <td class="px-3 py-3">
              <button type="button" @click="toggleTriggerEnabled(tr)">
                <BaseBadge :tone="tr.enabled ? 'green' : 'gray'">
                  {{ tr.enabled ? "启用" : "停用" }}
                </BaseBadge>
              </button>
            </td>
            <td class="px-4 py-3 text-right">
              <div class="inline-flex items-center gap-1.5">
                <BaseButton size="sm" variant="secondary" @click="openPreviewModal(tr)">预览/试发</BaseButton>
                <BaseButton size="sm" variant="ghost" @click="openEditModal(tr)">编辑</BaseButton>
                <BaseButton
                  v-if="tr.trigger_type === 'manual'"
                  size="sm"
                  variant="secondary"
                  @click="dispatchManual(tr)"
                >
                  群发
                </BaseButton>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Tab: Calendar Preview -->
    <div v-else-if="activeTab === 'calendar'" class="overflow-x-auto rounded-2xl border border-line bg-sidebar">
      <table class="w-full min-w-[680px] text-left text-[13px]">
        <thead class="border-b border-line text-[11.5px] text-fg-faint">
          <tr>
            <th class="px-4 py-2.5 font-medium">公历日期</th>
            <th class="px-3 py-2.5 font-medium">农历</th>
            <th class="px-3 py-2.5 font-medium">触发器</th>
            <th class="px-3 py-2.5 font-medium">窗口</th>
            <th class="px-3 py-2.5 font-medium">核对状态</th>
            <th class="px-4 py-2.5 text-right font-medium">人工覆写</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-line">
          <tr v-for="row in calendarRows" :key="`${row.date}-${row.trigger_id}`">
            <td class="px-4 py-2.5 font-mono text-fg">{{ row.date }}</td>
            <td class="px-3 py-2.5 text-fg-muted">{{ row.lunar_label }}</td>
            <td class="px-3 py-2.5">
              <span>{{ row.emoji }} {{ row.name }}</span>
              <BaseBadge v-if="!row.enabled" class="ml-1.5" tone="gray">停用</BaseBadge>
            </td>
            <td class="px-3 py-2.5 font-mono text-[12px] text-fg-muted">{{ row.send_window }}</td>
            <td class="px-3 py-2.5">
              <BaseBadge :tone="row.overridden ? 'amber' : 'green'">
                {{ row.overridden ? "已人工覆写" : "自动换算" }}
              </BaseBadge>
            </td>
            <td class="px-4 py-2.5 text-right">
              <BaseButton
                v-if="row.trigger_type === 'solar' || row.trigger_type === 'lunar'"
                size="sm"
                variant="ghost"
                @click="overrideDate(row)"
              >
                修改日期
              </BaseButton>
            </td>
          </tr>
          <tr v-if="!calendarRows.length">
            <td colspan="6" class="px-4 py-10 text-center text-fg-faint">未来 90 天暂无排期触发器</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Tab: Events -->
    <div v-else class="space-y-3">
      <label class="inline-flex cursor-pointer items-center gap-2 text-[13px] text-fg-muted">
        <input v-model="degradedOnly" type="checkbox" class="h-4 w-4" @change="loadEvents" />
        <span>仅看发生降级的记录</span>
      </label>
      <div class="overflow-x-auto rounded-2xl border border-line bg-sidebar">
        <table class="w-full min-w-[780px] text-left text-[12.5px]">
          <thead class="border-b border-line text-[11.5px] text-fg-faint">
            <tr>
              <th class="px-4 py-2.5 font-medium">用户</th>
              <th class="px-3 py-2.5 font-medium">内容摘要</th>
              <th class="px-3 py-2.5 font-medium">档位/变体</th>
              <th class="px-3 py-2.5 font-medium">生图/降级</th>
              <th class="px-3 py-2.5 font-medium">漏斗</th>
              <th class="px-4 py-2.5 text-right font-medium">成本</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-line">
            <tr v-for="ev in events" :key="ev.id">
              <td class="px-4 py-2.5">
                <p class="font-medium text-fg">{{ ev.user_display_name || "—" }}</p>
                <p class="text-[11px] text-fg-faint">{{ ev.user_email }}</p>
              </td>
              <td class="max-w-[280px] truncate px-3 py-2.5 text-fg-muted" :title="ev.summary">
                {{ ev.summary }}
              </td>
              <td class="px-3 py-2.5">
                <BaseBadge tone="gray">{{ (ev.tier || "free").toUpperCase() }}</BaseBadge>
                <span v-if="ev.variant_key" class="ml-1 font-mono text-[11px] text-fg-faint">{{ ev.variant_key }}</span>
              </td>
              <td class="px-3 py-2.5">
                <BaseBadge v-if="ev.avatar_blended" tone="brand">头像融合</BaseBadge>
                <BaseBadge v-else-if="ev.image_file_id" tone="green">节日配图</BaseBadge>
                <BaseBadge v-if="ev.degraded_reason" class="ml-1" tone="amber">
                  {{ degradedReasonLabel(ev.degraded_reason) }}
                </BaseBadge>
              </td>
              <td class="px-3 py-2.5 text-fg-muted">
                <span :class="ev.opened_at ? 'text-success' : 'text-fg-faint'">打开</span> /
                <span :class="ev.replied_at ? 'text-success' : 'text-fg-faint'">回复</span> /
                <span :class="ev.opted_out_at ? 'text-danger' : 'text-fg-faint'">关闭</span>
              </td>
              <td class="px-4 py-2.5 text-right font-mono tabular-nums text-fg-muted">
                {{ ev.cost_amount > 0 ? `${ev.cost_currency === 'CNY' ? '¥' : '$'}${ev.cost_amount.toFixed(3)}` : "0" }}
              </td>
            </tr>
            <tr v-if="!events.length">
              <td colspan="6" class="px-4 py-10 text-center text-fg-faint">暂无投递记录</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Modal: Global Config -->
    <BaseModal :open="configModalOpen" title="全局护栏与预算上限" @close="configModalOpen = false">
      <div class="space-y-3 text-[13px]">
        <div class="grid grid-cols-2 gap-3">
          <label class="block">
            <span class="text-fg-muted">全局月预算 (USD)</span>
            <input v-model.number="configDraft.monthly_global_budget_usd" type="number" step="0.5" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg" />
          </label>
          <label class="block">
            <span class="text-fg-muted">全局月预算 (CNY)</span>
            <input v-model.number="configDraft.monthly_global_budget_cny" type="number" step="1" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg" />
          </label>
          <label class="block">
            <span class="text-fg-muted">单用户月预算 (USD)</span>
            <input v-model.number="configDraft.monthly_user_budget_usd" type="number" step="0.1" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg" />
          </label>
          <label class="block">
            <span class="text-fg-muted">单用户月预算 (CNY)</span>
            <input v-model.number="configDraft.monthly_user_budget_cny" type="number" step="0.5" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg" />
          </label>
          <label class="block">
            <span class="text-fg-muted">每周祝福上限</span>
            <input v-model.number="configDraft.default_weekly_limit" type="number" min="0" max="14" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg" />
          </label>
          <label class="block">
            <span class="text-fg-muted">单轮最大生图并发</span>
            <input v-model.number="configDraft.max_images_per_tick" type="number" min="1" max="8" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg" />
          </label>
        </div>
        <label class="block">
          <span class="text-fg-muted">主动生图指定模型（留空自动优选支持 edits 的默认模型）</span>
          <select v-model="configDraft.image_model_id" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg">
            <option :value="null">自动选择（优先支持头像融合 edits）</option>
            <option v-for="m in imageModels" :key="m.id" :value="m.id">
              {{ m.display_name }} ({{ m.supports_edits ? "支持融合" : "仅文生图" }} · {{ m.currency }} {{ m.price_per_image }})
            </option>
          </select>
        </label>
        <div class="flex justify-end gap-2 pt-2">
          <BaseButton variant="secondary" @click="configModalOpen = false">取消</BaseButton>
          <BaseButton :loading="savingConfig" @click="saveConfig">保存配置</BaseButton>
        </div>
      </div>
    </BaseModal>

    <!-- Modal: Create / Edit Trigger -->
    <BaseModal :open="editModalOpen" :title="editingId ? '编辑触发器' : '新建活动'" width="680px" @close="editModalOpen = false">
      <div class="space-y-3 text-[13px]">
        <div class="grid grid-cols-2 gap-3">
          <label class="block">
            <span class="text-fg-muted">名称</span>
            <input v-model="triggerDraft.name" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg" />
          </label>
          <label class="block">
            <span class="text-fg-muted">标识 Slug</span>
            <input v-model="triggerDraft.slug" :disabled="!!editingId" placeholder="留空自动生成" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 font-mono text-fg disabled:opacity-60" />
          </label>
          <label class="block">
            <span class="text-fg-muted">分类</span>
            <select v-model="triggerDraft.category" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg">
              <option value="festival">节日祝福</option>
              <option value="milestone">个人纪念</option>
              <option value="reactivation">唤回</option>
              <option value="campaign">手动活动</option>
            </select>
          </label>
          <label class="block">
            <span class="text-fg-muted">主题色</span>
            <select v-model="triggerDraft.theme" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg">
              <option value="spring_red">新春红金</option>
              <option value="lantern_gold">元宵暖金</option>
              <option value="mid_autumn_amber">中秋琥珀</option>
              <option value="christmas_eve_pine">冬青星蓝</option>
              <option value="birthday_rose">生日玫瑰</option>
              <option value="anniversary_violet">周年紫晶</option>
              <option value="new_year_champagne">元旦香槟</option>
              <option value="campaign_brand">品牌微光</option>
            </select>
          </label>
          <label class="block">
            <span class="text-fg-muted">Emoji / 徽章文案</span>
            <div class="mt-1 flex gap-2">
              <input v-model="triggerDraft.emoji" class="w-16 rounded-lg border border-line bg-canvas px-2 py-2 text-center text-fg" />
              <input v-model="triggerDraft.badge_text" class="flex-1 rounded-lg border border-line bg-canvas px-3 py-2 text-fg" />
            </div>
          </label>
          <label class="block">
            <span class="text-fg-muted">优先级（越大越优先）</span>
            <input v-model.number="triggerDraft.priority" type="number" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg" />
          </label>
          <label class="block">
            <span class="text-fg-muted">发送窗口开始</span>
            <input v-model="triggerDraft.send_window_start" type="time" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg" />
          </label>
          <label class="block">
            <span class="text-fg-muted">发送窗口结束</span>
            <input v-model="triggerDraft.send_window_end" type="time" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg" />
          </label>
          <label class="block">
            <span class="text-fg-muted">最低生图会员档位</span>
            <select v-model="triggerDraft.image_min_tier" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg">
              <option value="pro">仅 Pro</option>
              <option value="plus">Plus 及以上</option>
              <option value="free">全部等级</option>
            </select>
          </label>
          <label class="block">
            <span class="text-fg-muted">定时日期（仅 manual 活动）</span>
            <input v-model="triggerDraft.schedule_date" type="date" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg" />
          </label>
        </div>

        <div class="flex flex-wrap gap-4">
          <label class="inline-flex items-center gap-2">
            <input v-model="triggerDraft.allow_image" type="checkbox" />
            <span>允许生成配图</span>
          </label>
          <label class="inline-flex items-center gap-2">
            <input v-model="triggerDraft.avatar_blend_enabled" type="checkbox" />
            <span>融合用户头像生成</span>
          </label>
          <label class="inline-flex items-center gap-2">
            <input v-model="triggerDraft.enabled" type="checkbox" />
            <span>启用</span>
          </label>
        </div>

        <label class="block">
          <span class="text-fg-muted">生图提示词模板（英文效果更佳，避免生成文字）</span>
          <textarea v-model="triggerDraft.image_prompt_template" rows="2" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg" />
        </label>
        <label class="block">
          <span class="text-fg-muted">LLM 个性化改写指引</span>
          <textarea v-model="triggerDraft.llm_prompt_hint" rows="2" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 text-fg" />
        </label>
        <label class="block">
          <span class="text-fg-muted">文案变体 JSON（A/B 测试变体）</span>
          <textarea v-model="triggerDraft.templates_json" rows="4" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 font-mono text-[12px] text-fg" />
        </label>
        <label class="block">
          <span class="text-fg-muted">年份日期覆写 JSON（例如 {"2027":"2027-02-05"}）</span>
          <textarea v-model="triggerDraft.date_overrides_json" rows="2" class="mt-1 w-full rounded-lg border border-line bg-canvas px-3 py-2 font-mono text-[12px] text-fg" />
        </label>

        <div class="flex justify-end gap-2 pt-2">
          <BaseButton variant="secondary" @click="editModalOpen = false">取消</BaseButton>
          <BaseButton :loading="savingTrigger" @click="saveTrigger">保存</BaseButton>
        </div>
      </div>
    </BaseModal>

    <!-- Modal: Preview, Send Test & A/B Variants -->
    <BaseModal
      :open="previewModalOpen"
      :title="previewTarget ? `${previewTarget.emoji} ${previewTarget.name} · 预览与测试` : '预览'"
      width="640px"
      @close="previewModalOpen = false"
    >
      <div class="space-y-4 text-[13px]">
        <div class="flex flex-wrap items-center gap-2">
          <select v-model="previewTier" class="rounded-lg border border-line bg-canvas px-3 py-1.5 text-fg" @change="runPreview">
            <option value="free">Free（模板）</option>
            <option value="plus">Plus（LLM 改写）</option>
            <option value="pro">Pro（LLM + 头像融合生图）</option>
          </select>
          <label class="inline-flex items-center gap-1.5 text-fg-muted">
            <input v-model="previewIncludeImage" type="checkbox" />
            <span>试发含图</span>
          </label>
          <input
            v-model="previewEmail"
            placeholder="指定测试邮箱（留空发给自己）"
            class="min-w-[180px] flex-1 rounded-lg border border-line bg-canvas px-3 py-1.5 text-fg"
          />
          <BaseButton size="sm" variant="secondary" :loading="previewLoading" @click="runPreview">重新预览</BaseButton>
          <BaseButton size="sm" :loading="previewSending" @click="sendTestToSelf">立即试发</BaseButton>
        </div>

        <div v-if="previewResult" class="space-y-2 rounded-2xl border border-line bg-canvas p-4">
          <div class="flex items-center gap-2">
            <BaseBadge tone="brand">{{ previewResult.emoji }} {{ previewResult.badge_text }}</BaseBadge>
            <BaseBadge tone="gray">变体 {{ previewResult.variant_key }}</BaseBadge>
            <BaseBadge v-if="previewResult.used_llm" tone="green">LLM 个性化</BaseBadge>
            <BaseBadge v-if="previewResult.will_generate_image" tone="amber">
              {{ previewResult.avatar_blend_enabled ? "将融合头像生图" : "将生成配图" }}
            </BaseBadge>
          </div>
          <p class="text-[15px] font-semibold text-fg">{{ previewResult.title }}</p>
          <p class="leading-relaxed text-fg-muted">{{ previewResult.body }}</p>
          <p v-if="previewResult.will_generate_image" class="rounded-lg bg-surface p-2 font-mono text-[11px] text-fg-faint">
            Prompt: {{ previewResult.image_prompt }}
          </p>
        </div>

        <div v-if="variantStats.length" class="space-y-2">
          <p class="text-[12px] font-semibold text-fg-muted">A/B 文案变体表现</p>
          <div class="space-y-1.5">
            <div
              v-for="v in variantStats"
              :key="v.variant_key"
              class="flex items-center justify-between gap-3 rounded-xl border border-line bg-sidebar px-3 py-2 text-[12px]"
            >
              <div class="min-w-0 flex-1">
                <span class="font-mono font-medium text-fg">{{ v.variant_key }}</span>
                <span class="ml-2 truncate text-fg-muted">{{ v.title || v.body.slice(0, 28) }}</span>
              </div>
              <span class="shrink-0 tabular-nums text-fg-muted">
                发 {{ v.sent }} · 开 {{ formatPct(v.open_rate_pct) }} · 回 {{ formatPct(v.reply_rate_pct) }} · 关 {{ formatPct(v.opt_out_rate_pct) }}
              </span>
            </div>
          </div>
        </div>
      </div>
    </BaseModal>
  </div>
</template>
