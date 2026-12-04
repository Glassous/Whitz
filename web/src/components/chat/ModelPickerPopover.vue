<script setup lang="ts">
import { computed, ref } from "vue";
import { useModelsStore } from "../../stores/models";
import type { PublicModelItem } from "../../types";
import AppIcon from "../ui/AppIcon.vue";
import ModelIcon from "../common/ModelIcon.vue";

const models = useModelsStore();
const popoverRef = ref<HTMLElement | null>(null);
const upgradePrompt = ref<string | null>(null);
const expanded = ref(false);

const tierLabelMap: Record<string, string> = {
  free: "Free",
  plus: "Plus",
  pro: "Pro",
};

const hasModels = computed(() => models.items.length > 0);
const modelCount = computed(() => models.items.length);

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

function toggleExpanded() {
  expanded.value = !expanded.value;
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

function tierLabel(tier: string): string {
  return tierLabelMap[tier] ?? tier.toUpperCase();
}
</script>

<template>
  <div
    id="chat-model-picker"
    ref="popoverRef"
    popover="auto"
    class="model-picker-popover"
    :class="expanded ? 'w-[min(44rem,calc(100dvw-2rem))]' : 'w-[min(23rem,calc(100dvw-2rem))]'"
    @toggle="onTogglePopover"
  >
    <div class="flex shrink-0 items-center justify-between gap-2 border-b border-line px-3 py-1.5">
      <div class="flex min-w-0 items-center gap-1.5">
        <span class="text-[12px] font-semibold text-fg">对话模型</span>
        <span
          v-if="modelCount > 0"
          class="rounded bg-surface px-1.5 py-0.5 text-[10.5px] font-medium tabular-nums text-fg-faint"
        >
          {{ modelCount }}
        </span>
      </div>
      <button
        type="button"
        class="focus-ring flex h-7 shrink-0 items-center gap-1 rounded-lg px-1.5 text-[11px] font-medium text-fg-muted transition-colors hover:bg-hover hover:text-fg"
        :aria-pressed="expanded"
        :aria-label="expanded ? '收起模型列表' : '展开模型列表为三列网格'"
        :title="expanded ? '收起为单列列表' : '展开为 3 列网格'"
        @click="toggleExpanded"
      >
        <AppIcon
          :name="expanded ? 'collapse-diagonal' : 'expand-diagonal'"
          class="h-3.5 w-3.5"
          :stroke-width="2"
        />
        <span class="hidden sm:inline">{{ expanded ? "收起" : "展开" }}</span>
      </button>
    </div>

    <div
      v-if="upgradePrompt"
      role="status"
      aria-live="polite"
      class="mx-1.5 mt-1.5 flex items-center justify-between gap-2 rounded-xl bg-accent-weak/80 px-2.5 py-1.5 text-[12px] text-fg"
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

    <!-- Collapsed: single-column list -->
    <div v-if="!expanded" class="no-scrollbar min-h-0 flex-1 space-y-0.5 overflow-y-auto overscroll-contain p-1.5">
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
            {{ tierLabel(item.min_tier) }}
          </span>
        </span>

        <span class="shrink-0 rounded bg-surface px-1.5 py-0.5 text-[11px] font-medium tabular-nums text-fg-muted">
          {{ formatMultiplier(item.credit_multiplier) }}
        </span>
      </button>
    </div>

    <!-- Expanded: 3-column grid -->
    <div
      v-else
      class="no-scrollbar grid min-h-0 flex-1 grid-cols-2 gap-1.5 overflow-y-auto overscroll-contain p-1.5 min-[480px]:grid-cols-3"
    >
      <button
        type="button"
        :aria-pressed="models.selectedModelId === null"
        class="focus-ring flex min-w-0 items-center gap-2 rounded-xl border px-2 py-1.5 text-left transition-colors"
        :class="
          models.selectedModelId === null
            ? 'border-accent bg-accent-weak/60 text-fg'
            : 'border-line text-fg hover:bg-hover/70'
        "
        @click="chooseAuto"
      >
        <span class="flex h-4 w-4 shrink-0 items-center justify-center rounded-md bg-surface text-accent">
          <AppIcon name="sparkles" class="h-3 w-3" :stroke-width="2" />
        </span>
        <span class="min-w-0 flex-1">
          <span class="block truncate text-[12.5px] font-medium">Auto</span>
          <span class="mt-0.5 block truncate text-[10.5px] text-fg-faint">自动路由</span>
        </span>
      </button>

      <div v-if="models.loading && !hasModels" class="col-span-full grid grid-cols-3 gap-1.5">
        <div v-for="i in 6" :key="i" class="h-10 animate-pulse rounded-xl bg-surface" />
      </div>

      <p
        v-else-if="models.error && !hasModels"
        class="col-span-full px-2.5 py-3 text-center text-[12px] text-danger"
      >
        {{ models.error }}
      </p>

      <button
        v-for="item in models.items"
        :key="`grid-${item.id}`"
        type="button"
        :aria-pressed="models.selectedModelId === item.id"
        class="focus-ring flex min-w-0 items-center gap-2 rounded-xl border px-2 py-1.5 text-left transition-colors"
        :class="[
          models.selectedModelId === item.id
            ? 'border-accent bg-accent-weak/60 text-fg'
            : 'border-line text-fg hover:bg-hover/70',
          !item.accessible ? 'opacity-60' : '',
        ]"
        :title="`${item.display_name}${item.provider_name ? ` · ${item.provider_name}` : ''}`"
        @click="chooseModel(item)"
      >
        <ModelIcon
          :name="item.icon"
          :fallback-text="item.provider_name || item.display_name"
          size-class="h-4 w-4"
        />
        <span class="min-w-0 flex-1">
          <span class="block truncate text-[12.5px] font-medium">{{ item.display_name }}</span>
          <span class="mt-0.5 flex items-center gap-1">
            <span class="rounded bg-surface px-1 py-0.5 text-[10px] font-medium tabular-nums text-fg-muted">
              {{ formatMultiplier(item.credit_multiplier) }}
            </span>
            <span
              v-if="!item.accessible"
              class="rounded-full bg-danger-weak px-1.5 py-0.5 text-[9.5px] font-semibold leading-none text-danger"
            >
              {{ tierLabel(item.min_tier) }}
            </span>
          </span>
        </span>
      </button>
    </div>
  </div>
</template>
