/**
 * Pure theme metadata, category labels, and card parser for proactive Easter egg messages.
 * Zero runtime dependencies so Node 24 `node --test` can import directly.
 */

export interface ProactiveCardMeta {
  event_id?: string;
  trigger_id?: string;
  slug?: string;
  category?: string;
  theme?: string;
  emoji?: string;
  badge_text?: string;
  title?: string;
  period?: string;
  avatar_blended?: boolean;
  is_test?: boolean;
}

export interface ProactiveThemeStyle {
  key: string;
  cardClass: string;
  badgeClass: string;
  accentTextClass: string;
}

export const PROACTIVE_CATEGORY_OPTIONS: Array<{ key: string; label: string; desc: string }> = [
  { key: "festival", label: "节日祝福", desc: "除夕、春节、元宵、端午、七夕、中秋、元旦、平安夜等" },
  { key: "milestone", label: "生日与周年", desc: "你的生日彩蛋与注册相伴周年纪念" },
  { key: "campaign", label: "特别活动", desc: "不定期的惊喜彩蛋与重要通知" },
  { key: "reactivation", label: "久别问候", desc: "长时间未登录时轻声打个招呼（默认关闭）" },
  { key: "checkin", label: "日常问候", desc: "助理根据待办与近期状态发出的主动关怀" },
];

export const PROACTIVE_THEMES: Record<string, ProactiveThemeStyle> = {
  spring_red: {
    key: "spring_red",
    cardClass:
      "border-rose-300/65 bg-gradient-to-br from-rose-50/90 via-amber-50/55 to-orange-50/60 dark:border-rose-500/35 dark:from-rose-950/35 dark:via-amber-950/20 dark:to-surface",
    badgeClass: "bg-rose-500/12 text-rose-700 dark:bg-rose-400/20 dark:text-rose-200",
    accentTextClass: "text-rose-700 dark:text-rose-200",
  },
  lantern_gold: {
    key: "lantern_gold",
    cardClass:
      "border-amber-300/70 bg-gradient-to-br from-amber-50/95 via-orange-50/55 to-yellow-50/60 dark:border-amber-400/35 dark:from-amber-950/35 dark:via-orange-950/20 dark:to-surface",
    badgeClass: "bg-amber-500/15 text-amber-800 dark:bg-amber-400/20 dark:text-amber-200",
    accentTextClass: "text-amber-800 dark:text-amber-200",
  },
  mid_autumn_amber: {
    key: "mid_autumn_amber",
    cardClass:
      "border-amber-300/60 bg-gradient-to-br from-indigo-50/70 via-amber-50/55 to-yellow-50/55 dark:border-amber-400/30 dark:from-indigo-950/40 dark:via-amber-950/25 dark:to-surface",
    badgeClass: "bg-amber-500/15 text-amber-800 dark:bg-amber-400/20 dark:text-amber-200",
    accentTextClass: "text-amber-800 dark:text-amber-200",
  },
  christmas_eve_pine: {
    key: "christmas_eve_pine",
    cardClass:
      "border-emerald-300/65 bg-gradient-to-br from-emerald-50/85 via-sky-50/45 to-amber-50/45 dark:border-emerald-500/30 dark:from-emerald-950/35 dark:via-sky-950/25 dark:to-surface",
    badgeClass: "bg-emerald-600/12 text-emerald-800 dark:bg-emerald-400/20 dark:text-emerald-200",
    accentTextClass: "text-emerald-800 dark:text-emerald-200",
  },
  birthday_rose: {
    key: "birthday_rose",
    cardClass:
      "border-pink-300/65 bg-gradient-to-br from-pink-50/90 via-rose-50/55 to-amber-50/55 dark:border-pink-400/30 dark:from-pink-950/35 dark:via-rose-950/20 dark:to-surface",
    badgeClass: "bg-pink-500/12 text-pink-700 dark:bg-pink-400/20 dark:text-pink-200",
    accentTextClass: "text-pink-700 dark:text-pink-200",
  },
  anniversary_violet: {
    key: "anniversary_violet",
    cardClass:
      "border-violet-300/65 bg-gradient-to-br from-violet-50/90 via-indigo-50/55 to-fuchsia-50/45 dark:border-violet-400/30 dark:from-violet-950/35 dark:via-indigo-950/20 dark:to-surface",
    badgeClass: "bg-violet-500/12 text-violet-700 dark:bg-violet-400/20 dark:text-violet-200",
    accentTextClass: "text-violet-700 dark:text-violet-200",
  },
  new_year_champagne: {
    key: "new_year_champagne",
    cardClass:
      "border-yellow-300/70 bg-gradient-to-br from-yellow-50/90 via-amber-50/50 to-stone-50/70 dark:border-yellow-400/30 dark:from-yellow-950/25 dark:via-amber-950/20 dark:to-surface",
    badgeClass: "bg-yellow-600/12 text-yellow-800 dark:bg-yellow-400/20 dark:text-yellow-200",
    accentTextClass: "text-yellow-800 dark:text-yellow-200",
  },
  campaign_brand: {
    key: "campaign_brand",
    cardClass:
      "border-accent/35 bg-gradient-to-br from-accent-weak/75 via-surface to-canvas dark:border-accent/35 dark:from-accent-weak/30 dark:via-surface dark:to-surface",
    badgeClass: "bg-accent-weak text-accent",
    accentTextClass: "text-accent",
  },
};

export function resolveProactiveTheme(themeKey: string | null | undefined): ProactiveThemeStyle {
  if (!themeKey) return PROACTIVE_THEMES.campaign_brand;
  return PROACTIVE_THEMES[themeKey] ?? PROACTIVE_THEMES.campaign_brand;
}

export function formatUnreadBadge(count: number): string {
  const n = Math.max(0, Math.floor(Number(count) || 0));
  if (n <= 0) return "";
  return n > 99 ? "99+" : String(n);
}

export function categoryLabel(key: string | null | undefined): string {
  const found = PROACTIVE_CATEGORY_OPTIONS.find((x) => x.key === key);
  return found?.label ?? "专属彩蛋";
}

export interface ProactiveSettings {
  enabled: boolean;
  frequency: "off" | "low" | "medium" | "high";
  quiet_hours_start: string;
  quiet_hours_end: string;
  timezone: string;
  legacy_limits?: boolean;
  daily_limit: number;
  min_interval_hours: number;
  weekly_campaign_limit: number;
  avatar_blend_consent: boolean;
  categories: Record<string, boolean>;
  topics: string[];
  push_channel_ids: string[];
  last_proactive_at: string | null;
}

export function proactiveSettingsPatch(
  current: ProactiveSettings,
  previous: ProactiveSettings | undefined,
  preferenceChosen = false,
): Record<string, unknown> {
  const patch: Record<string, unknown> = { policy_version: 2 };
  for (const key of ["enabled", "quiet_hours_start", "quiet_hours_end", "timezone", "weekly_campaign_limit",
    "avatar_blend_consent", "topics", "push_channel_ids"] as const) {
    if (JSON.stringify(current[key]) !== JSON.stringify(previous?.[key])) patch[key] = current[key];
  }
  const changedCategories = Object.entries(current.categories)
    .filter(([key, value]) => value !== previous?.categories[key]);
  if (changedCategories.length) patch.categories = Object.fromEntries(changedCategories);
  if (preferenceChosen || current.frequency !== previous?.frequency) patch.frequency = current.frequency;
  return patch;
}
