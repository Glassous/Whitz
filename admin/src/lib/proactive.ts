/**
 * Pure formatting helpers for the Admin proactive moments dashboard.
 * Kept zero-dependency for Node 24 native `node --test` execution.
 */

export const CATEGORY_LABELS: Record<string, string> = {
  festival: "节日祝福",
  milestone: "个人纪念",
  reactivation: "唤回",
  campaign: "手动活动",
  checkin: "日常问候",
};

export const TRIGGER_TYPE_LABELS: Record<string, string> = {
  solar: "公历",
  lunar: "农历",
  birthday: "生日",
  anniversary: "周年",
  reactivation: "未活跃",
  manual: "活动",
};

export const DEGRADED_REASON_LABELS: Record<string, string> = {
  kill_switch_global: "全局总开关关闭",
  kill_switch_image: "生图熔断关闭",
  trigger_image_disabled: "活动未开启生图",
  no_cos: "COS 未配置",
  no_image_model: "无可用生图模型",
  global_budget_exceeded: "全局月预算已耗尽",
  user_budget_exceeded: "单用户月预算已达上限",
  no_avatar: "用户无头像（已回退纯生图）",
  avatar_invalid: "头像损坏（已回退纯生图）",
  model_no_edits_fallback: "模型不支持edits（已回退纯生图）",
  avatar_edit_failed_fallback: "头像融合失败（已回退纯生图）",
  upstream_image_error: "上游生图失败（降级纯文案）",
};

export function formatPct(val: number | null | undefined): string {
  const n = Number(val ?? 0);
  if (!Number.isFinite(n)) return "0.0%";
  return `${n.toFixed(1)}%`;
}

export function budgetRatioPct(spent: number, cap: number): number {
  if (!Number.isFinite(cap) || cap <= 0) return 0;
  const pct = (Math.max(0, Number(spent || 0)) / cap) * 100;
  return Math.min(100, Math.round(pct * 10) / 10);
}

export function degradedReasonLabel(reason: string | null | undefined): string {
  if (!reason) return "";
  return DEGRADED_REASON_LABELS[reason] ?? reason;
}
