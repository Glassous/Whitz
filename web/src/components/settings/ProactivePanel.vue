<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "../../api/client";
import { PROACTIVE_CATEGORY_OPTIONS, categoryLabel, proactiveSettingsPatch, type ProactiveSettings } from "../../lib/proactive";
import BaseBadge from "../ui/BaseBadge.vue";
import BaseButton from "../ui/BaseButton.vue";
import FormError from "../ui/FormError.vue";
import Spinner from "../ui/Spinner.vue";

interface ProactiveEventRow {
  id: string;
  topic: string;
  summary: string;
  avatar_blended: boolean;
  image_file_id: string | null;
  opened_at: string | null;
  replied_at: string | null;
  created_at: string | null;
}

interface NotifyChannel {
  id: string;
  name: string;
  channel_type: "webhook" | "bark" | "feishu" | "dingtalk" | "wecom" | "email";
  config_hint: string | null;
  enabled: boolean;
}

const ALL_TOPICS = [
  { key: "checkin", label: "日常问候与关怀" },
  { key: "todo_reminder", label: "待办到期提醒" },
  { key: "feed_digest", label: "订阅资讯精选" },
  { key: "care_followup", label: "未完话题跟进" },
];

const loading = ref(true);
const saving = ref(false);
const testing = ref(false);
const error = ref<string | null>(null);
const feedback = ref<string | null>(null);

const settings = ref<ProactiveSettings>({
  enabled: true,
  frequency: "medium",
  quiet_hours_start: "22:30",
  quiet_hours_end: "08:00",
  timezone: "Asia/Shanghai",
  daily_limit: 2,
  min_interval_hours: 4,
  weekly_campaign_limit: 2,
  avatar_blend_consent: true,
  categories: {
    festival: true,
    milestone: true,
    reactivation: false,
    campaign: true,
    checkin: true,
  },
  topics: ["checkin", "todo_reminder", "feed_digest", "care_followup"],
  push_channel_ids: [],
  last_proactive_at: null,
});

const saved = ref<ProactiveSettings>();
const preferenceChosen = ref(false);
const preferenceHints = {
  off: "暂停日常联系。生日和纪念日可在下方单独设置。",
  low: "只有明确值得跟进的事情才会联系你。",
  medium: "跟随你们的聊天节奏，选择合适的时机。",
  high: "更愿意分享和跟进，你忙时也会减少联系。",
};
const channels = ref<NotifyChannel[]>([]);
const recentEvents = ref<ProactiveEventRow[]>([]);
const chName = ref("");
const chType = ref<NotifyChannel["channel_type"]>("bark");
const chUrl = ref("");
const chEmail = ref("");
const addingChannel = ref(false);

async function loadAll() {
  loading.value = true;
  error.value = null;
  try {
    const [s, chs, evs] = await Promise.all([
      api.get<ProactiveSettings>("/proactive/settings"),
      api.get<NotifyChannel[]>("/proactive/channels"),
      api.get<ProactiveEventRow[]>("/proactive/events?limit=5"),
    ]);
    settings.value = {
      ...settings.value,
      ...s,
      categories: { ...settings.value.categories, ...(s.categories ?? {}) },
    };
    saved.value = { ...settings.value };
    channels.value = chs;
    recentEvents.value = evs;
  } catch (e: any) {
    error.value = e?.detail?.detail ?? e?.message ?? "加载主动触达设置失败";
  } finally {
    loading.value = false;
  }
}

function toggleTopic(key: string) {
  const set = new Set(settings.value.topics);
  if (set.has(key)) set.delete(key);
  else set.add(key);
  settings.value.topics = Array.from(set);
}

function toggleCategory(key: string) {
  settings.value.categories = {
    ...settings.value.categories,
    [key]: !settings.value.categories[key],
  };
}

async function saveSettings() {
  saving.value = true;
  error.value = null;
  feedback.value = null;
  try {
    const patch = proactiveSettingsPatch(settings.value, saved.value, preferenceChosen.value);
    const updated = await api.patch<ProactiveSettings>("/proactive/settings", patch);
    settings.value = {
      ...settings.value,
      ...updated,
      categories: { ...settings.value.categories, ...(updated.categories ?? {}) },
    };
    saved.value = { ...settings.value };
    preferenceChosen.value = false;
    feedback.value = "主动触达设置已保存";
  } catch (e: any) {
    error.value = e?.detail?.detail ?? e?.message ?? "保存失败";
  } finally {
    saving.value = false;
  }
}

async function triggerTest() {
  testing.value = true;
  error.value = null;
  feedback.value = null;
  try {
    const res = await api.post<{ sent: boolean; message?: string }>("/proactive/trigger-test");
    feedback.value = res.sent
      ? `已向主对话发送主动消息：「${(res.message || "").slice(0, 60)}」`
      : "当前未触发发送";
    recentEvents.value = await api.get<ProactiveEventRow[]>("/proactive/events?limit=5");
  } catch (e: any) {
    error.value = e?.detail?.detail ?? e?.message ?? "试发失败";
  } finally {
    testing.value = false;
  }
}

async function addChannel() {
  if (!chName.value.trim()) return;
  addingChannel.value = true;
  error.value = null;
  feedback.value = null;
  try {
    const created = await api.post<NotifyChannel>("/proactive/channels", {
      name: chName.value.trim(),
      channel_type: chType.value,
      url: chType.value === "email" ? null : chUrl.value.trim(),
      email: chType.value === "email" ? chEmail.value.trim() : null,
      enabled: true,
    });
    channels.value.unshift(created);
    chName.value = "";
    chUrl.value = "";
    chEmail.value = "";
    feedback.value = `已添加通知渠道「${created.name}」`;
  } catch (e: any) {
    error.value = e?.detail?.detail ?? e?.message ?? "添加通知渠道失败";
  } finally {
    addingChannel.value = false;
  }
}

async function testChannel(ch: NotifyChannel) {
  feedback.value = null;
  error.value = null;
  try {
    const res = await api.post<{ ok: boolean; detail: string }>(`/proactive/channels/${ch.id}/test`);
    if (res.ok) feedback.value = `渠道「${ch.name}」测试推送成功`;
    else error.value = `渠道「${ch.name}」测试失败：${res.detail}`;
  } catch (e: any) {
    error.value = e?.detail?.detail ?? e?.message ?? "测试推送失败";
  }
}

async function deleteChannel(ch: NotifyChannel) {
  try {
    await api.delete(`/proactive/channels/${ch.id}`);
    channels.value = channels.value.filter((c) => c.id !== ch.id);
  } catch (e: any) {
    error.value = e?.detail?.detail ?? e?.message ?? "删除渠道失败";
  }
}

onMounted(() => {
  void loadAll();
});
</script>

<template>
  <div class="space-y-4">
    <div v-if="loading" class="flex justify-center py-12"><Spinner /></div>
    <template v-else>
      <FormError v-if="error" :message="error" />
      <div v-if="feedback" class="rounded-2xl bg-success-weak px-4 py-2.5 text-[13px] text-success">
        {{ feedback }}
      </div>

      <!-- Proactive Messaging & Festival Egg Settings -->
      <div class="space-y-4 rounded-[24px] bg-sidebar p-5 dark:bg-surface">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p class="text-[14.5px] font-semibold text-fg">助理主动消息与节日彩蛋</p>
            <p class="mt-0.5 text-[12.5px] text-fg-muted">
              允许助理在节日、生日、周年或合适时机向主对话送出专属祝福彩蛋；Pro 会员可获得融合头像定制的贺卡配图（不消耗你的积分）。
            </p>
          </div>
          <label class="inline-flex cursor-pointer items-center gap-2 text-[13px] text-fg">
            <input v-model="settings.enabled" type="checkbox" class="h-4 w-4 accent-brand" />
            <span>启用主动消息</span>
          </label>
        </div>

        <div class="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <label class="block text-[12.5px]">
            <span class="text-fg-muted">日常主动程度</span>
            <select
              v-model="settings.frequency"
              @change="preferenceChosen = true"
              class="mt-1 w-full rounded-xl bg-canvas px-3 py-2 text-[13px] text-fg outline-none ring-1 ring-border"
            >
              <option value="off">关闭</option>
              <option value="low">克制</option>
              <option value="medium">自然</option>
              <option value="high">热情</option>
            </select>
          </label>
          <label class="block text-[12.5px]">
            <span class="text-fg-muted">每周彩蛋上限</span>
            <select
              v-model.number="settings.weekly_campaign_limit"
              class="mt-1 w-full rounded-xl bg-canvas px-3 py-2 text-[13px] text-fg outline-none ring-1 ring-border"
            >
              <option :value="0">0（关闭节日彩蛋）</option>
              <option :value="1">每周最多 1 条</option>
              <option :value="2">每周最多 2 条</option>
              <option :value="3">每周最多 3 条</option>
            </select>
          </label>
          <label class="block text-[12.5px]">
            <span class="text-fg-muted">免打扰开始</span>
            <input
              v-model="settings.quiet_hours_start"
              type="time"
              class="mt-1 w-full rounded-xl bg-canvas px-3 py-2 text-[13px] text-fg outline-none ring-1 ring-border"
            />
          </label>
          <label class="block text-[12.5px]">
            <span class="text-fg-muted">免打扰结束</span>
            <input
              v-model="settings.quiet_hours_end"
              type="time"
              class="mt-1 w-full rounded-xl bg-canvas px-3 py-2 text-[13px] text-fg outline-none ring-1 ring-border"
            />
          </label>
        </div>

        <div class="text-[12.5px] leading-relaxed text-fg-muted">
          <p>{{ preferenceHints[settings.frequency] }}</p>
          <p v-if="settings.frequency !== 'off'">长时间没有互动时，日常消息会逐渐减少直至暂停。重新聊天后会逐步恢复。</p>
          <p v-if="settings.legacy_limits && !preferenceChosen">
            保留了旧限制（每天最多 {{ settings.daily_limit }} 条，间隔 {{ settings.min_interval_hours }} 小时）。
            <button type="button" class="text-brand underline" @click="preferenceChosen = true">改用当前档位的自适应设置</button>
          </p>
        </div>

        <!-- Category Toggles -->
        <div>
          <p class="mb-2 text-[12.5px] text-fg-muted">消息分类开关</p>
          <div class="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <label
              v-for="cat in PROACTIVE_CATEGORY_OPTIONS"
              :key="cat.key"
              class="flex cursor-pointer items-start gap-2.5 rounded-2xl bg-canvas px-3.5 py-2.5 dark:bg-sidebar"
            >
              <input
                type="checkbox"
                class="mt-0.5 h-4 w-4 accent-brand"
                :checked="Boolean(settings.categories[cat.key])"
                @change="toggleCategory(cat.key)"
              />
              <span class="min-w-0">
                <span class="block text-[13px] font-medium text-fg">{{ cat.label }}</span>
                <span class="block text-[11.5px] text-fg-faint">{{ cat.desc }}</span>
              </span>
            </label>
          </div>
        </div>

        <!-- Avatar Blend Privacy Toggle -->
        <label class="flex cursor-pointer items-start gap-2.5 rounded-2xl bg-canvas px-3.5 py-3 dark:bg-sidebar">
          <input v-model="settings.avatar_blend_consent" type="checkbox" class="mt-0.5 h-4 w-4 accent-brand" />
          <span>
            <span class="block text-[13px] font-medium text-fg">允许节日彩蛋融合我的头像生成专属贺卡（Pro）</span>
            <span class="block text-[11.5px] text-fg-faint">
              关闭后仍可收到无头像融合的节日创意配图；生日彩蛋需在「个人资料」填写生日日期。
            </span>
          </span>
        </label>

        <div>
          <p class="mb-2 text-[12.5px] text-fg-muted">允许的日常关怀话题</p>
          <div class="flex flex-wrap gap-2">
            <button
              v-for="t in ALL_TOPICS"
              :key="t.key"
              type="button"
              class="rounded-full px-3 py-1 text-[12.5px] transition-colors"
              :class="settings.topics.includes(t.key) ? 'bg-brand-weak font-medium text-brand' : 'bg-canvas text-fg-muted hover:text-fg'"
              @click="toggleTopic(t.key)"
            >
              {{ t.label }}
            </button>
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-2 pt-1">
          <BaseButton size="sm" rounded="full" :loading="saving" @click="saveSettings">
            保存设置
          </BaseButton>
          <BaseButton size="sm" variant="soft" rounded="full" :loading="testing" @click="triggerTest">
            仅向主对话试发
          </BaseButton>
        </div>
      </div>

      <!-- Recent Proactive Moments -->
      <div v-if="recentEvents.length" class="space-y-2.5 rounded-[24px] bg-sidebar p-5 dark:bg-surface">
        <p class="text-[14px] font-semibold text-fg">最近收到的彩蛋与问候</p>
        <div
          v-for="ev in recentEvents"
          :key="ev.id"
          class="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-canvas px-3.5 py-2.5 text-[12.5px] dark:bg-sidebar"
        >
          <p class="min-w-0 flex-1 truncate text-fg">{{ ev.summary }}</p>
          <div class="flex shrink-0 items-center gap-1.5">
            <BaseBadge tone="gray">{{ categoryLabel(ev.topic) }}</BaseBadge>
            <BaseBadge v-if="ev.avatar_blended" tone="brand">头像融合</BaseBadge>
            <BaseBadge v-else-if="ev.image_file_id" tone="green">附图</BaseBadge>
          </div>
        </div>
      </div>

      <!-- Zero-OAuth External Push Channels -->
      <div class="space-y-4 rounded-[24px] bg-sidebar p-5 dark:bg-surface">
        <div>
          <p class="text-[14.5px] font-semibold text-fg">外部通知渠道（免 OAuth）</p>
          <p class="mt-0.5 text-[12.5px] text-fg-muted">
            配置 Bark、飞书/钉钉/企业微信机器人 Webhook 或邮件后，主动消息与节日彩蛋可直接同步触达你的手机或工作群。
          </p>
        </div>

        <div class="grid grid-cols-1 gap-2.5 sm:grid-cols-4">
          <input
            v-model="chName"
            placeholder="渠道名称（如：我的 iPhone Bark）"
            class="rounded-xl bg-canvas px-3 py-2 text-[13px] text-fg outline-none ring-1 ring-border"
          />
          <select
            v-model="chType"
            class="rounded-xl bg-canvas px-3 py-2 text-[13px] text-fg outline-none ring-1 ring-border"
          >
            <option value="bark">Bark（iOS 推送）</option>
            <option value="feishu">飞书机器人 Webhook</option>
            <option value="dingtalk">钉钉机器人 Webhook</option>
            <option value="wecom">企业微信 Webhook</option>
            <option value="webhook">通用 Webhook</option>
            <option value="email">邮件（SMTP）</option>
          </select>
          <input
            v-if="chType === 'email'"
            v-model="chEmail"
            placeholder="收件邮箱地址"
            class="rounded-xl bg-canvas px-3 py-2 text-[13px] text-fg outline-none ring-1 ring-border"
          />
          <input
            v-else
            v-model="chUrl"
            placeholder="https://api.day.app/你的Key 或 Webhook URL"
            class="rounded-xl bg-canvas px-3 py-2 text-[13px] text-fg outline-none ring-1 ring-border"
          />
          <BaseButton size="sm" rounded="full" :loading="addingChannel" :disabled="!chName.trim()" @click="addChannel">
            添加渠道
          </BaseButton>
        </div>

        <div v-if="channels.length" class="space-y-2">
          <div
            v-for="ch in channels"
            :key="ch.id"
            class="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-canvas px-4 py-3 dark:bg-sidebar"
          >
            <div class="min-w-0">
              <div class="flex items-center gap-2">
                <span class="text-[13.5px] font-medium text-fg">{{ ch.name }}</span>
                <BaseBadge tone="gray">{{ ch.channel_type }}</BaseBadge>
              </div>
              <p class="mt-0.5 truncate font-mono text-[11.5px] text-fg-faint">{{ ch.config_hint }}</p>
            </div>
            <div class="flex items-center gap-1.5">
              <BaseButton size="sm" variant="soft" rounded="full" @click="testChannel(ch)">测试推送</BaseButton>
              <BaseButton size="sm" variant="ghost" rounded="full" @click="deleteChannel(ch)">删除</BaseButton>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
