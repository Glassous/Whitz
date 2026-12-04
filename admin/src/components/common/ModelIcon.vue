<script lang="ts">
const rawModules = import.meta.glob("../../../../shared/model-icons/*.svg", {
  query: "?raw",
  import: "default",
  eager: true,
}) as Record<string, string>;

const ICON_LABELS: Record<string, string> = {
  chinatelecom: "中国电信",
  claude: "Claude",
  deepseek: "DeepSeek",
  doubao: "豆包",
  gemini: "Gemini",
  grok: "Grok",
  huawei: "华为",
  hunyuan: "混元",
  kimi: "Kimi",
  ling: "Ling 蚂蚁百灵",
  longcat: "LongCat",
  meta: "Meta",
  minimax: "MiniMax",
  mistral: "Mistral",
  openai: "OpenAI",
  qwen: "Qwen",
  stepfun: "阶跃星辰",
  upstage: "Upstage",
  wenxin: "文心一言",
  xiaohongshu: "小红书",
  xiaomi: "小米",
  zai: "智谱 Z.ai",
};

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

export const MODEL_ICON_OPTIONS: Array<{ key: string; label: string }> = Object.keys(MODEL_ICON_MAP)
  .sort()
  .map((key) => ({
    key,
    label: ICON_LABELS[key] ?? key,
  }));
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
