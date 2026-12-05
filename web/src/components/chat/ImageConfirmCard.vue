<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { PendingControl } from "../../types";
import BaseButton from "../ui/BaseButton.vue";
import AppIcon from "../ui/AppIcon.vue";

const props = defineProps<{
  control: PendingControl;
  submitting?: boolean;
}>();

const emit = defineEmits<{
  submit: [answer: string];
}>();

const detail = computed(() => props.control.detail ?? {});
const supportedRatios = computed<string[]>(() => {
  const raw = detail.value.supported_ratios;
  return Array.isArray(raw) && raw.length ? raw.map(String) : ["1:1", "3:4", "4:3", "9:16", "16:9"];
});

const promptText = ref(String(detail.value.prompt ?? ""));
const selectedRatio = ref(String(detail.value.aspect_ratio ?? "1:1"));
const showReviseInput = ref(false);
const reviseFeedback = ref("");
const activeAction = ref<"confirm" | "revise" | "cancel" | null>(null);

watch(
  () => props.control.request_id,
  () => {
    promptText.value = String(detail.value.prompt ?? "");
    selectedRatio.value = String(detail.value.aspect_ratio ?? "1:1");
    showReviseInput.value = false;
    reviseFeedback.value = "";
    activeAction.value = null;
  },
);

watch(
  () => props.submitting,
  (busy) => {
    if (!busy) activeAction.value = null;
  },
);

const isEditMode = computed(() => detail.value.mode === "edit" && !!detail.value.source_filename);
const modelName = computed(() => String(detail.value.model_name || "默认生图模型"));
const creditsCost = computed(() => {
  const c = Number(detail.value.credits_per_image);
  return Number.isFinite(c) ? c : 5;
});

function submitConfirm() {
  if (!promptText.value.trim() || props.submitting) return;
  activeAction.value = "confirm";
  emit(
    "submit",
    JSON.stringify({
      action: "confirm",
      prompt: promptText.value.trim(),
      aspect_ratio: selectedRatio.value,
    }),
  );
}

function submitRevise() {
  if (props.submitting) return;
  if (!showReviseInput.value) {
    showReviseInput.value = true;
    return;
  }
  activeAction.value = "revise";
  emit(
    "submit",
    JSON.stringify({
      action: "revise",
      prompt: promptText.value.trim(),
      aspect_ratio: selectedRatio.value,
      feedback: reviseFeedback.value.trim() || "请帮我优化提示词和比例",
    }),
  );
}

function submitCancel() {
  if (props.submitting) return;
  activeAction.value = "cancel";
  emit("submit", JSON.stringify({ action: "cancel" }));
}
</script>

<template>
  <div class="animate-rise rounded-2xl border border-line bg-surface p-4 shadow-sm">
    <div class="flex gap-3">
      <div class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-accent-weak text-accent">
        <AppIcon name="sparkles" class="h-4 w-4" :stroke-width="1.95" />
      </div>
      <div class="min-w-0 flex-1">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <p class="text-sm font-semibold text-fg">
            {{ isEditMode ? "确认修改图片" : "确认生成图片" }}
          </p>
          <span class="rounded-full bg-canvas px-2.5 py-0.5 text-[11px] font-medium text-fg-muted">
            {{ modelName }} · {{ creditsCost }} 积分/次
          </span>
        </div>

        <p v-if="isEditMode" class="mt-1 text-[12px] text-fg-muted">
          将基于工作区图片 <span class="font-medium text-fg">{{ detail.source_filename }}</span> 进行修改
        </p>

        <div class="mt-3">
          <label class="mb-1 block text-[12px] font-medium text-fg-muted">提示词（可直接编辑）</label>
          <textarea
            v-model="promptText"
            rows="3"
            class="focus-ring w-full resize-y rounded-xl border border-line bg-canvas px-3 py-2 text-[13px] leading-relaxed text-fg"
            placeholder="描述你想生成或修改的画面…"
            :disabled="!!submitting"
          />
        </div>

        <div class="mt-2.5">
          <span class="mb-1.5 block text-[12px] font-medium text-fg-muted">画幅比例</span>
          <div class="flex flex-wrap gap-1.5">
            <button
              v-for="r in supportedRatios"
              :key="r"
              type="button"
              class="rounded-lg border px-2.5 py-1 text-[12px] font-medium transition"
              :class="
                selectedRatio === r
                  ? 'border-accent bg-accent-weak text-accent'
                  : 'border-line bg-canvas text-fg-muted hover:border-line-strong hover:text-fg'
              "
              :disabled="!!submitting"
              @click="selectedRatio = r"
            >
              {{ r }}
            </button>
          </div>
        </div>

        <div v-if="showReviseInput" class="mt-3">
          <input
            v-model="reviseFeedback"
            type="text"
            class="focus-ring h-9 w-full rounded-xl border border-line bg-canvas px-3 text-[13px] text-fg"
            placeholder="告诉 AI 怎么调整（例如：更写实一点、改成 16:9 电影感）"
            :disabled="!!submitting"
            @keydown.enter.prevent="submitRevise"
          />
        </div>

        <div class="mt-3.5 flex flex-wrap items-center gap-2">
          <BaseButton
            size="sm"
            :loading="submitting && activeAction === 'confirm'"
            :disabled="!!submitting || !promptText.trim()"
            @click="submitConfirm"
          >
            {{ submitting && activeAction === "confirm" ? "提交中…" : "确认生成" }}
          </BaseButton>
          <BaseButton
            size="sm"
            variant="secondary"
            :loading="submitting && activeAction === 'revise'"
            :disabled="!!submitting"
            @click="submitRevise"
          >
            {{ showReviseInput ? "发送给 AI 调整" : "让 AI 调整" }}
          </BaseButton>
          <BaseButton
            size="sm"
            variant="secondary"
            :loading="submitting && activeAction === 'cancel'"
            :disabled="!!submitting"
            @click="submitCancel"
          >
            取消
          </BaseButton>
        </div>
      </div>
    </div>
  </div>
</template>
