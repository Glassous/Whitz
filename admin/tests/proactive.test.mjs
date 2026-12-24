import test from "node:test";
import assert from "node:assert/strict";
import {
  budgetRatioPct,
  degradedReasonLabel,
  formatPct,
} from "../src/lib/proactive.ts";

test("formatPct handles numbers and edge values", () => {
  assert.equal(formatPct(25), "25.0%");
  assert.equal(formatPct(33.34), "33.3%");
  assert.equal(formatPct(null), "0.0%");
  assert.equal(formatPct(NaN), "0.0%");
});

test("budgetRatioPct clamps between 0 and 100", () => {
  assert.equal(budgetRatioPct(10, 20), 50);
  assert.equal(budgetRatioPct(25, 20), 100);
  assert.equal(budgetRatioPct(5, 0), 0);
  assert.equal(budgetRatioPct(-1, 20), 0);
});

test("degradedReasonLabel translates known reasons and echoes unknown", () => {
  assert.match(degradedReasonLabel("kill_switch_image"), /熔断/);
  assert.match(degradedReasonLabel("global_budget_exceeded"), /预算/);
  assert.equal(degradedReasonLabel("custom_code"), "custom_code");
  assert.equal(degradedReasonLabel(null), "");
});
