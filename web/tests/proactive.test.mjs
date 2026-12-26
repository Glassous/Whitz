import test from "node:test";
import assert from "node:assert/strict";
import {
  PROACTIVE_CATEGORY_OPTIONS,
  categoryLabel,
  proactiveSettingsPatch,
  formatUnreadBadge,
  resolveProactiveTheme,
} from "../src/lib/proactive.ts";

test("resolveProactiveTheme returns specific style and safe fallback", () => {
  const spring = resolveProactiveTheme("spring_red");
  assert.equal(spring.key, "spring_red");
  assert.match(spring.cardClass, /rose/);

  const fallback = resolveProactiveTheme("unknown_theme");
  assert.equal(fallback.key, "campaign_brand");
  assert.equal(resolveProactiveTheme(null).key, "campaign_brand");
});

test("formatUnreadBadge clamps and formats cleanly", () => {
  assert.equal(formatUnreadBadge(0), "");
  assert.equal(formatUnreadBadge(-3), "");
  assert.equal(formatUnreadBadge(5), "5");
  assert.equal(formatUnreadBadge(120), "99+");
});

test("category options and labels cover all built-in categories", () => {
  const keys = PROACTIVE_CATEGORY_OPTIONS.map((x) => x.key);
  for (const k of ["festival", "milestone", "campaign", "reactivation", "checkin"]) {
    assert.ok(keys.includes(k));
  }
  assert.equal(categoryLabel("festival"), "节日祝福");
  assert.equal(categoryLabel("mystery"), "专属彩蛋");
});

test("preference changes never echo legacy caps or silently enable daily messages", () => {
  const saved = { frequency: "medium", legacy_limits: true, daily_limit: 0, min_interval_hours: 8,
    categories: { checkin: false, festival: true }, topics: ["care_followup"] };
  assert.deepEqual(proactiveSettingsPatch({ ...saved, quiet_hours_end: "09:00" }, saved),
    { policy_version: 2, quiet_hours_end: "09:00" });
  assert.deepEqual(proactiveSettingsPatch({ ...saved, categories: { checkin: false, festival: false }, topics: [] }, saved),
    { policy_version: 2, categories: { festival: false }, topics: [] });
  for (const frequency of ["off", "low", "medium", "high"]) {
    assert.deepEqual(proactiveSettingsPatch({ ...saved, frequency }, saved, true),
      { policy_version: 2, frequency });
  }
});
