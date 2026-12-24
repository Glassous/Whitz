<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { defaults, chartPoints, keyFor, type Selection, type UiCard } from "../../lib/interactive";

const props = defineProps<{ item: UiCard; draftKey: string; busy: boolean }>();
const emit = defineEmits<{ act: [item: UiCard, values: Selection] }>();
const labels: Record<string, string> = {
  queued: "已排队", starting: "准备执行", streaming: "正在处理", waiting: "等待答复",
  completed: "已完成", failed: "执行失败", blocked: "模型或额度不可用", cancelled: "已停止", sent: "已提交",
};
const values = ref<Selection>(defaults(props.item.card.blocks));
const issue = ref("");
const submitted = computed(() => props.item.submission);
const fmt = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
watch(submitted, s => {
  try {
    const raw = localStorage.getItem(props.draftKey);
    if (s) localStorage.removeItem(props.draftKey);
    else if (raw) values.value = { ...values.value, ...JSON.parse(raw) };
  } catch { issue.value = "当前设备无法读取草稿"; }
  if (s) values.value = { ...s.values };
}, { immediate: true });
watch(values, v => {
  if (!submitted.value) {
    try { localStorage.setItem(props.draftKey, JSON.stringify(v)); }
    catch { issue.value = "草稿仅在此页面保留"; }
  }
}, { deep: true });
const rows = computed(() => props.item.card.blocks.map((b, i) => ({
  b, k: keyFor(b, i), points: b.type === "chart" ? chartPoints(b, values.value) : [],
})));
function toggle(k: string, x: string) {
  const list = values.value[k] as string[];
  values.value[k] = list.includes(x) ? list.filter(v => v !== x) : [...list, x];
  for (const row of rows.value) {
    if (row.b.type === "chart" && row.b.filter === k && !row.points.some(p => p.index === values.value[row.k])) {
      values.value[row.k] = row.points[0].index;
    }
  }
}
</script>

<template>
  <section class="ui-card my-4 rounded-2xl border border-line bg-surface p-4 text-sm text-fg" :aria-label="item.card.title">
    <h3 class="mb-4 font-semibold text-base">{{ item.card.title }}</h3>
    <fieldset :disabled="!!submitted || busy" class="grid min-w-0 gap-4">
      <div v-for="({ b, k, points }, i) in rows" :key="i" class="min-w-0">
        <label v-if="b.type === 'range'" class="block">
          <span class="flex items-center justify-between gap-2">{{ b.label }} <b>{{ values[k] }}</b></span>
          <input class="mt-2 w-full accent-accent" type="range" :min="b.min" :max="b.max" v-model.number="values[k]" />
        </label>
        <label v-else-if="b.type === 'text'" class="block">{{ b.label }}
          <textarea v-model="values[k]" maxlength="2000" rows="3" class="mt-2 block w-full resize-y rounded-xl border border-line bg-canvas p-3" />
        </label>
        <div v-else-if="b.type === 'metric'" class="flex flex-wrap items-baseline justify-between gap-1">
          <span class="text-fg-muted">{{ b.label }}</span>
          <strong class="text-xl tabular-nums">{{ fmt.format(b.base + b.rate * Number(values[b.from])) }} {{ b.unit }}</strong>
        </div>
        <div v-else-if="b.type === 'chart'">
          <div class="flex flex-wrap justify-between gap-2"><span>{{ b.label }}</span>
            <b>{{ b.labels[Number(values[k])] }} · {{ fmt.format(points.find(p => p.index === values[k])?.v ?? 0) }}</b></div>
          <svg class="my-2 block w-full text-accent" viewBox="0 0 360 116" role="img" :aria-label="b.label">
            <path :d="'M0 ' + points[0].zero + 'H360'" stroke="currentColor" opacity=".2" />
            <polyline v-if="b.style === 'line'" :points="points.map(p => p.x + ',' + p.y).join(' ')" fill="none" stroke="currentColor" stroke-width="2" />
            <g v-for="(p, j) in points" :key="j" fill="currentColor" :opacity="values[k] === p.index ? 1 : .46">
              <circle v-if="b.style === 'line'" :cx="p.x" :cy="p.y" :r="values[k] === p.index ? 5 : 3" />
              <rect v-else :x="p.x - 120/points.length" :y="Math.min(p.y, p.zero)" :width="240/points.length" :height="Math.max(1, Math.abs(p.zero-p.y))" rx="2" />
              <rect :x="j*360/points.length" y="0" :width="360/points.length" height="116" fill="transparent"
                @click="!submitted && !busy && (values[k] = p.index)" />
            </g>
          </svg>
          <div class="mb-3 flex gap-1 text-center text-xs text-fg-muted" aria-hidden="true">
            <span v-for="(p, j) in points" :key="p.index" class="min-w-0 flex-1 truncate">
              {{ points.length <= 6 || j === 0 || j === points.length - 1 ? b.labels[p.index] : '' }}
            </span>
          </div>
          <select v-model.number="values[k]" :aria-label="b.label" class="w-full rounded-lg border border-line bg-canvas p-2">
            <option v-for="p in points" :key="p.index" :value="p.index">{{ b.labels[p.index] }} · {{ fmt.format(p.v) }}</option>
          </select>
        </div>
        <div v-else-if="b.type === 'diff'">
          <div class="mb-2">{{ b.label }}</div>
          <div class="grid gap-2 sm:grid-cols-2">
            <button v-for="side in (['before','after'] as const)" :key="side" type="button" class="choice text-left"
              :aria-pressed="values[k] === side" @click="values[k] = side">
              <b>{{ side === 'before' ? '原文' : '修改版' }}</b><br />{{ b[side] }}
            </button>
          </div>
        </div>
        <div v-else>
          <div class="mb-2">{{ b.label }}</div>
          <div class="flex flex-wrap gap-2">
            <button v-for="(opt, j) in b.options" :key="j" class="choice" type="button"
              :aria-pressed="b.type === 'multi' ? (values[k] as string[]).includes(opt) : values[k] === opt"
              @click="b.type === 'multi' ? toggle(k, opt) : values[k] = opt">
              {{ b.type === 'steps' ? (j+1) + '. ' : '' }}{{ opt }}
            </button>
          </div>
          <template v-for="(d, j) in b.details" :key="j">
            <p v-if="b.type === 'multi' ? (values[k] as string[]).includes(b.options[j]) : values[k] === b.options[j]"
               class="mt-2 whitespace-pre-wrap text-fg-muted">{{ d }}</p>
          </template>
        </div>
      </div>
    </fieldset>
    <div class="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
      <span class="text-xs text-fg-muted" aria-live="polite">{{ submitted ? labels[submitted.status] : issue || '提交前仅保存在本机' }}</span>
      <button v-if="!submitted || submitted.status === 'queued'" type="button" :disabled="busy"
        class="rounded-full bg-accent px-4 py-2 font-medium text-canvas disabled:opacity-50"
        @click="emit('act', item, values)">{{ submitted ? '取消排队' : item.card.action + ' →' }}</button>
    </div>
  </section>
</template>

<style scoped>
.ui-card { overflow-wrap: anywhere; }
.choice { background: var(--canvas); padding: .5rem .8rem; border: 1px solid var(--line); border-radius: .8rem; white-space: pre-wrap; }
.choice[aria-pressed=true] { border-color: var(--accent); box-shadow: inset 0 0 0 1px var(--accent); }
.choice[aria-pressed=true]::before { content: "✓ "; }
</style>
