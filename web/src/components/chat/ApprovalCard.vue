<script setup lang="ts">
import { computed } from "vue";
import type { PendingControl } from "../../types";
import BaseButton from "../ui/BaseButton.vue";
import AppIcon from "../ui/AppIcon.vue";

const props = defineProps<{
  control: PendingControl;
  submittingChoice?: "once" | "session" | "deny" | "local_applied" | "local_failed" | null;
}>();
const emit = defineEmits<{ decide: ["once" | "session" | "deny"] }>();
const localSetting = computed(() => props.control.tool === "apply_chat_setting");
const settingApproval = computed(() => props.control.tool === "change_settings");

const riskReason = computed(() => {
  const detail = props.control.detail;
  return typeof detail?.risk_reason === "string" ? detail.risk_reason : "";
});
const riskLevel = computed(() => {
  const detail = props.control.detail;
  return typeof detail?.risk_level === "string" ? detail.risk_level : "";
});
</script>

<template>
  <div class="animate-rise rounded-2xl bg-surface p-4">
    <div class="flex gap-3">
      <div class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-warning-weak text-warning">
        <AppIcon name="alert-triangle" class="h-4 w-4" :stroke-width="1.95" />
      </div>
      <div class="min-w-0 flex-1">
        <div class="flex flex-wrap items-center gap-2">
          <p class="text-sm font-semibold text-fg">{{ localSetting ? "正在等待本机设置结果" : settingApproval ? "确认修改设置" : "需要你的批准" }}</p>
          <span
            v-if="riskLevel"
            class="rounded-full bg-warning-weak px-2 py-0.5 text-[11px] font-medium text-warning"
          >
            风险：{{ riskLevel }}
          </span>
        </div>
        <p v-if="!localSetting && !settingApproval" class="mt-1 text-[13px] leading-relaxed text-fg-muted">
          助理请求执行操作<span v-if="control.tool" class="font-medium text-fg">「{{ control.tool }}」</span>，是否允许？
        </p>
        <p
          v-if="riskReason"
          class="mt-1.5 rounded-lg bg-surface-muted px-2.5 py-1.5 text-[12px] leading-relaxed text-fg-muted"
        >
          风控说明：{{ riskReason }}
        </p>
        <pre
          v-if="control.preview"
          class="mt-3 max-h-40 overflow-auto rounded-lg bg-surface p-2.5 font-mono text-[12px] leading-relaxed text-fg-muted"
        >{{ control.preview }}</pre>
        <div class="mt-3 flex flex-wrap gap-2">
          <BaseButton
            v-if="!localSetting"
            size="sm"
            :loading="submittingChoice === 'once'"
            :disabled="!!submittingChoice"
            @click="emit('decide', 'once')"
          >
            {{ submittingChoice === "once" ? "批准中…" : settingApproval ? "确认修改" : "允许一次" }}
          </BaseButton>
          <BaseButton
            v-if="!localSetting && !settingApproval"
            size="sm"
            variant="secondary"
            :loading="submittingChoice === 'session'"
            :disabled="!!submittingChoice"
            @click="emit('decide', 'session')"
          >
            {{ submittingChoice === "session" ? "授权中…" : "本会话同类放行" }}
          </BaseButton>
          <BaseButton
            size="sm"
            variant="secondary"
            :loading="submittingChoice === 'deny'"
            :disabled="!!submittingChoice"
            @click="emit('decide', 'deny')"
          >
            {{ submittingChoice === "deny" ? "拒绝中…" : "拒绝" }}
          </BaseButton>
        </div>
      </div>
    </div>
  </div>
</template>
