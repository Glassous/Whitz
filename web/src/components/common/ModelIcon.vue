<script lang="ts">
const rawModules = import.meta.glob("../../../../shared/model-icons/*.svg", {
  query: "?raw",
  import: "default",
  eager: true,
}) as Record<string, string>;

function normalizeSvg(raw: string): string {
  return raw
    .replace(/\s(width|height)=["'][^"']*["']/gi, "")
    .replace(/<svg\b/i, '<svg class="h-full w-full block"');
}

export const MODEL_ICON_MAP: Record<string, string> = Object.fromEntries(
  Object.entries(rawModules).map(([path, raw]) => {
    const file = path.split("/").pop() ?? "";
    const key = file.replace(/\.svg$/i, "").toLowerCase();
    return [key, normalizeSvg(raw)];
  }),
);
</script>

<script setup lang="ts">
import { computed } from "vue";

const props = withDefaults(
  defineProps<{
    name?: string | null;
    fallbackText?: string;
    sizeClass?: string;
  }>(),
  {
    name: "",
    fallbackText: "",
    sizeClass: "h-4 w-4",
  },
);

const svgHtml = computed(() => {
  const key = (props.name || "").trim().toLowerCase();
  return key ? MODEL_ICON_MAP[key] ?? "" : "";
});

const initial = computed(() => {
  const txt = (props.fallbackText || "").trim();
  return txt ? txt.slice(0, 1).toUpperCase() : "M";
});
</script>

<template>
  <span
    v-if="svgHtml"
    :class="['inline-flex shrink-0 items-center justify-center overflow-hidden', sizeClass]"
    aria-hidden="true"
    v-html="svgHtml"
  />
  <span
    v-else
    :class="[
      'inline-flex shrink-0 items-center justify-center rounded-md bg-surface text-[10px] font-semibold text-fg-muted border border-line',
      sizeClass,
    ]"
    aria-hidden="true"
  >
    {{ initial }}
  </span>
</template>
