<script setup lang="ts">
import { computed, ref } from "vue";
import { useModelsStore } from "../../stores/models";
import type { PublicModelItem } from "../../types";
import AppIcon from "../ui/AppIcon.vue";
import ModelIcon from "../common/ModelIcon.vue";

const models = useModelsStore();
const popoverRef = ref<HTMLElement | null>(null);
const upgradePrompt = ref<string | null>(null);

const tierLabelMap: Record<string, string> = {
  free: "Free",
  plus: "Plus",
  pro: "Pro",
};

const hasModels = computed(() => models.items.length > 0);

function onTogglePopover(e: Event) {
  const state = (e as ToggleEvent).newState;
  if (state === "open") {
    upgradePrompt.value = null;
    void models.fetch(true);
  }
}

function closePopover() {
  const el = popoverRef.value as (HTMLElement & { hidePopover?: () => void }) | null;
  el?.hidePopover?.();
}

function chooseAuto() {
  upgradePrompt.value = null;
  models.selectModel(null);
  closePopover();
}

function chooseModel(item: PublicModelItem) {
  if (!item.accessible) {
    upgradePrompt.value =
      item.locked_reason || `需要 ${tierLabelMap[item.min_tier] ?? item.min_tier.toUpperCase()} 会员`;
    return;
  }
  upgradePrompt.value = null;
  models.selectModel(item.id);
  closePopover();
}

function formatMultiplier(m: number): string {
  const rounded = Math.round(m * 100) / 100;
  return `${rounded}x`;
}
</script>

<template>
  <div
    id="chat-model-picker"
    ref="popoverRef"
    popover="auto"
    class="model-picker-popover w-[min(17.5rem,calc(100dvw-2rem))]"
    @toggle="onTogglePopover"
  >
    <div class="no-scrollbar max-h-[min(36rem,calc(100dvh-10rem))] space-y-0.5 overflow-y-auto p-1.5">
      <div
        v-if="upgradePrompt"
        role="status"
        aria-live="polite"
        class="mb-1 flex items-center justify-between gap-2 rounded-xl bg-accent-weak/80 px-2.5 py-1.5 text-[12px] text-fg"
      >
        <span class="min-w-0 flex-1 truncate">{{ upgradePrompt }}</span>
        <router-link
          to="/settings?tab=membership"
          class="focus-ring shrink-0 rounded-lg bg-primary px-2 py-0.5 text-[11px] font-medium text-primary-fg"
          @click="closePopover"
        >
          升级
        </router-link>
      </div>

      <button
        type="button"
        :aria-pressed="models.selectedModelId === null"
        class="focus-ring flex w-full items-center justify-between gap-2 rounded-xl px-2.5 py-2 text-left transition-colors"
        :class="models.selectedModelId === null ? 'bg-accent-weak/80 text-fg' : 'text-fg hover:bg-hover/80'"
        @click="chooseAuto"
      >
        <span class="flex min-w-0 items-center gap-2">
          <AppIcon
            name="check"
            class="h-3.5 w-3.5 shrink-0 transition-opacity"
            :class="models.selectedModelId === null ? 'opacity-100 text-accent' : 'opacity-0'"
            :stroke-width="2.4"
          />
          <span class="truncate text-[13px] font-medium">Auto</span>
        </span>
      </button>

      <div v-if="models.loading && !hasModels" class="space-y-1 py-0.5">
        <div v-for="i in 2" :key="i" class="h-8 animate-pulse rounded-xl bg-surface" />
      </div>

      <p v-else-if="models.error && !hasModels" class="px-2.5 py-3 text-center text-[12px] text-danger">
        {{ models.error }}
      </p>

      <button
        v-for="item in models.items"
        :key="item.id"
        type="button"
        :aria-pressed="models.selectedModelId === item.id"
        class="focus-ring flex w-full items-center justify-between gap-2 rounded-xl px-2.5 py-2 text-left transition-colors"
        :class="[
          models.selectedModelId === item.id ? 'bg-accent-weak/80 text-fg' : 'text-fg hover:bg-hover/80',
          !item.accessible ? 'opacity-60' : '',
        ]"
        @click="chooseModel(item)"
      >
        <span class="flex min-w-0 flex-1 items-center gap-2">
          <AppIcon
            name="check"
            class="h-3.5 w-3.5 shrink-0 transition-opacity"
            :class="models.selectedModelId === item.id ? 'opacity-100 text-accent' : 'opacity-0'"
            :stroke-width="2.4"
          />
          <ModelIcon
            :name="item.icon"
            :fallback-text="item.provider_name || item.display_name"
            size-class="h-4 w-4"
          />
          <span class="truncate text-[13px] font-medium">{{ item.display_name }}</span>
          <span
            v-if="!item.accessible"
            class="shrink-0 rounded-full bg-danger-weak px-1.5 py-0.5 text-[10px] font-semibold leading-none text-danger"
          >
            {{ tierLabelMap[item.min_tier] ?? item.min_tier.toUpperCase() }}
          </span>
        </span>

        <span class="shrink-0 rounded bg-surface px-1.5 py-0.5 text-[11px] font-medium tabular-nums text-fg-muted">
          {{ formatMultiplier(item.credit_multiplier) }}
        </span>
      </button>
    </div>
  </div>
</template>
