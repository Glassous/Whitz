<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref } from "vue";
import { useModelsStore } from "../../stores/models";
import type { PublicModelItem } from "../../types";
import AppIcon from "../ui/AppIcon.vue";
import ModelIcon from "../common/ModelIcon.vue";

const FLIP_DURATION_MS = 260;
const FLIP_EASING = "cubic-bezier(0.22, 1, 0.36, 1)";

const models = useModelsStore();
const popoverRef = ref<HTMLElement | null>(null);
const listRef = ref<HTMLElement | null>(null);
const upgradePrompt = ref<string | null>(null);
const expanded = ref(false);
let activeAnimations: Animation[] = [];

const tierLabelMap: Record<string, string> = {
  free: "Free",
  plus: "Plus",
  pro: "Pro",
};

const hasModels = computed(() => models.items.length > 0);

function cancelActiveAnimations() {
  for (const anim of activeAnimations) {
    anim.cancel();
  }
  activeAnimations = [];
}

function trackAnimation(anim: Animation) {
  activeAnimations.push(anim);
  const cleanup = () => {
    const idx = activeAnimations.indexOf(anim);
    if (idx !== -1) activeAnimations.splice(idx, 1);
  };
  anim.addEventListener("finish", cleanup, { once: true });
  anim.addEventListener("cancel", cleanup, { once: true });
}

function collectFlipRects(container: HTMLElement): Map<string, DOMRect> {
  const rects = new Map<string, DOMRect>();
  const nodes = container.querySelectorAll<HTMLElement>("[data-flip-id]");
  for (const node of nodes) {
    const id = node.dataset.flipId;
    if (id) rects.set(id, node.getBoundingClientRect());
  }
  return rects;
}

function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}

function onTogglePopover(e: Event) {
  const state = (e as ToggleEvent).newState;
  if (state === "open") {
    upgradePrompt.value = null;
    void models.fetch(true);
  } else if (state === "closed") {
    cancelActiveAnimations();
  }
}

function closePopover() {
  const el = popoverRef.value as (HTMLElement & { hidePopover?: () => void }) | null;
  el?.hidePopover?.();
}

async function toggleExpanded() {
  const popoverEl = popoverRef.value;
  const listEl = listRef.value;
  if (!popoverEl || !listEl || prefersReducedMotion() || typeof popoverEl.animate !== "function") {
    expanded.value = !expanded.value;
    return;
  }

  // Measure current visual positions before cancelling in-flight animations so rapid toggles reverse smoothly.
  const firstPopoverRect = popoverEl.getBoundingClientRect();
  const firstItemRects = collectFlipRects(listEl);
  cancelActiveAnimations();

  expanded.value = !expanded.value;
  await nextTick();

  const lastPopoverRect = popoverEl.getBoundingClientRect();
  const timing: KeyframeAnimationOptions = {
    duration: FLIP_DURATION_MS,
    easing: FLIP_EASING,
  };

  if (
    Math.abs(firstPopoverRect.width - lastPopoverRect.width) > 0.5 ||
    Math.abs(firstPopoverRect.height - lastPopoverRect.height) > 0.5
  ) {
    trackAnimation(
      popoverEl.animate(
        [
          { width: `${firstPopoverRect.width}px`, height: `${firstPopoverRect.height}px` },
          { width: `${lastPopoverRect.width}px`, height: `${lastPopoverRect.height}px` },
        ],
        timing,
      ),
    );
  }

  const itemNodes = listEl.querySelectorAll<HTMLElement>("[data-flip-id]");
  for (const node of itemNodes) {
    const id = node.dataset.flipId;
    if (!id) continue;
    const firstRect = firstItemRects.get(id);
    if (!firstRect) continue;
    const lastRect = node.getBoundingClientRect();
    const dx = firstRect.left - lastRect.left;
    const dy = firstRect.top - lastRect.top;
    if (Math.abs(dx) > 0.5 || Math.abs(dy) > 0.5) {
      trackAnimation(
        node.animate(
          [
            { transform: `translate3d(${dx}px, ${dy}px, 0)` },
            { transform: "translate3d(0, 0, 0)" },
          ],
          timing,
        ),
      );
    }
  }
}

onBeforeUnmount(() => {
  cancelActiveAnimations();
});

async function chooseAuto() {
  upgradePrompt.value = null;
  const ok = await models.selectModel(null);
  if (!ok && models.error) {
    upgradePrompt.value = models.error;
    return;
  }
  closePopover();
}

async function chooseModel(item: PublicModelItem) {
  if (!item.accessible) {
    upgradePrompt.value =
      item.locked_reason || `需要 ${tierLabelMap[item.min_tier] ?? item.min_tier.toUpperCase()} 会员`;
    return;
  }
  upgradePrompt.value = null;
  const ok = await models.selectModel(item.id);
  if (!ok) {
    upgradePrompt.value = models.error || "保存模型选择失败";
    return;
  }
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
    :class="[
      expanded ? 'is-expanded w-[min(44rem,calc(100dvw-2rem))]' : 'w-[min(23rem,calc(100dvw-2rem))]',
    ]"
    @toggle="onTogglePopover"
  >
    <div class="flex shrink-0 items-center justify-between gap-2 px-3 py-1.5">
      <span class="min-w-0 truncate text-[12px] font-semibold text-fg">对话模型</span>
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

    <!-- Unified list / 3-column grid so DOM nodes persist for FLIP transitions -->
    <div
      ref="listRef"
      class="no-scrollbar grid min-h-0 flex-1 overflow-y-auto overscroll-contain p-1.5"
      :class="expanded ? 'grid-cols-2 gap-1.5 min-[480px]:grid-cols-3' : 'grid-cols-1 gap-0.5'"
    >
      <button
        type="button"
        data-flip-id="auto"
        :aria-pressed="models.selectedModelId === null"
        class="focus-ring flex min-w-0 items-center gap-2 rounded-xl text-left transition-colors"
        :class="[
          expanded ? 'px-2 py-1.5' : 'w-full justify-between px-2.5 py-2',
          models.selectedModelId === null
            ? expanded
              ? 'bg-accent-weak/60 text-fg'
              : 'bg-accent-weak/80 text-fg'
            : expanded
              ? 'text-fg hover:bg-hover/70'
              : 'text-fg hover:bg-hover/80',
        ]"
        @click="chooseAuto"
      >
        <AppIcon
          v-if="!expanded"
          name="check"
          class="h-3.5 w-3.5 shrink-0 transition-opacity"
          :class="models.selectedModelId === null ? 'opacity-100 text-accent' : 'opacity-0'"
          :stroke-width="2.4"
        />
        <span class="min-w-0 flex-1">
          <span class="block truncate font-medium" :class="expanded ? 'text-[12.5px]' : 'text-[13px]'">
            Auto 自动
          </span>
          <span v-if="expanded" class="mt-0.5 block truncate text-[10.5px] text-fg-faint">自动路由</span>
        </span>
      </button>

      <div
        v-if="models.loading && !hasModels"
        :class="expanded ? 'col-span-full grid grid-cols-3 gap-1.5' : 'space-y-1 py-0.5'"
      >
        <div
          v-for="i in expanded ? 6 : 2"
          :key="i"
          class="animate-pulse rounded-xl bg-surface"
          :class="expanded ? 'h-10' : 'h-8'"
        />
      </div>

      <p
        v-else-if="models.error && !hasModels"
        class="px-2.5 py-3 text-center text-[12px] text-danger"
        :class="expanded ? 'col-span-full' : ''"
      >
        {{ models.error }}
      </p>

      <button
        v-for="item in models.items"
        :key="item.id"
        type="button"
        :data-flip-id="item.id"
        :aria-pressed="models.selectedModelId === item.id"
        class="focus-ring flex min-w-0 items-center gap-2 rounded-xl text-left transition-colors"
        :class="[
          expanded ? 'px-2 py-1.5' : 'w-full justify-between px-2.5 py-2',
          models.selectedModelId === item.id
            ? expanded
              ? 'bg-accent-weak/60 text-fg'
              : 'bg-accent-weak/80 text-fg'
            : expanded
              ? 'text-fg hover:bg-hover/70'
              : 'text-fg hover:bg-hover/80',
          !item.accessible ? 'opacity-60' : '',
        ]"
        :title="expanded ? `${item.display_name}${item.provider_name ? ` · ${item.provider_name}` : ''}` : undefined"
        @click="chooseModel(item)"
      >
        <template v-if="!expanded">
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
        </template>

        <template v-else>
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
        </template>
      </button>
    </div>
  </div>
</template>
