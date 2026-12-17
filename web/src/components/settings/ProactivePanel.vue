<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "../../api/client";
import BaseBadge from "../ui/BaseBadge.vue";
import BaseButton from "../ui/BaseButton.vue";
import FormError from "../ui/FormError.vue";
import Spinner from "../ui/Spinner.vue";

interface ProactiveSettings {
  enabled: boolean;
  frequency: "off" | "low" | "medium" | "high";
  quiet_hours_start: string;
  quiet_hours_end: string;
  timezone: string;
  daily_limit: number;
  min_interval_hours: number;
  topics: string[];
  push_channel_ids: string[];
  last_proactive_at: string | null;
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
  quiet_hours_start: "23:00",
  quiet_hours_end: "08:00",
  timezone: "Asia/Shanghai",
  daily_limit: 2,
  min_interval_hours: 4,
  topics: ["checkin", "todo_reminder", "feed_digest", "care_followup"],
  push_channel_ids: [],
  last_proactive_at: null,
});

const channels = ref<NotifyChannel[]>([]);
const chName = ref("");
const chType = ref<NotifyChannel["channel_type"]>("bark");
const chUrl = ref("");
const chEmail = ref("");
const addingChannel = ref(false);

async function loadAll() {
  loading.value = true;
  error.value = null;
  try {
    const [s, chs] = await Promise.all([
      api.get<ProactiveSettings>("/proactive/settings"),
      api.get<NotifyChannel[]>("/proactive/channels"),
    ]);
    settings.value = s;
    channels.value = chs;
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

async function saveSettings() {
  saving.value = true;
  error.value = null;
  feedback.value = null;
  try {
    settings.value = await api.patch<ProactiveSettings>("/proactive/settings", settings.value);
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

      <!-- Proactive Messaging Settings -->
      <div class="space-y-4 rounded-[24px] bg-sidebar p-5 dark:bg-surface">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p class="text-[14.5px] font-semibold text-fg">助理主动消息（Proactivity）</p>
            <p class="mt-0.5 text-[12.5px] text-fg-muted">
              允许助理在合适的时机主动向你的主对话发送问候、待办提醒或跟进建议，并支持同步推送到外部免 OAuth 渠道。
            </p>
          </div>
          <label class="inline-flex cursor-pointer items-center gap-2 text-[13px] text-fg">
            <input v-model="settings.enabled" type="checkbox" class="h-4 w-4 accent-brand" />
            <span>启用主动消息</span>
          </label>
        </div>

        <div class="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <label class="block text-[12.5px]">
            <span class="text-fg-muted">主动频率</span>
            <select
              v-model="settings.frequency"
              class="mt-1 w-full rounded-xl bg-canvas px-3 py-2 text-[13px] text-fg outline-none ring-1 ring-border"
            >
              <option value="off">关闭</option>
              <option value="low">低（每日最多 1 条）</option>
              <option value="medium">适中（每日最多 2 条）</option>
              <option value="high">活跃（每日最多 4 条）</option>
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

        <div>
          <p class="mb-2 text-[12.5px] text-fg-muted">允许的主动话题</p>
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
            立即试发一条主动问候
          </BaseButton>
        </div>
      </div>

      <!-- Zero-OAuth External Push Channels -->
      <div class="space-y-4 rounded-[24px] bg-sidebar p-5 dark:bg-surface">
        <div>
          <p class="text-[14.5px] font-semibold text-fg">外部通知渠道（免 OAuth）</p>
          <p class="mt-0.5 text-[12.5px] text-fg-muted">
            配置 Bark、飞书/钉钉/企业微信机器人 Webhook 或邮件后，主动消息与 Agent `send_notification` 工具可直接触达你的手机或工作群。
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
