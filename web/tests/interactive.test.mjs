import assert from "node:assert/strict";
import test from "node:test";
import { splitReply, defaults, chartPoints } from "../src/lib/interactive.ts";

test("does not display partial definitions or move completed cards during streaming", () => {
  const text = "summary\n```whitz-ui\n{}\n";
  assert.deepEqual(splitReply(text), [{text:"summary\n"}, {pending:true}]);
  assert.deepEqual(splitReply(text + "```\nnext"), [{text:"summary\n"}, {index:0}, {text:"\nnext"}]);
  assert.equal(splitReply(text + "```\n" + text + "```").at(-1).index, 1);
  assert.deepEqual(splitReply("```ts\nlet i=1\n```"), [{text:"```ts\nlet i=1\n```"}]);
});

test("uses the same input keys as the server and rescales positive and negative points", () => {
  const chart = {type:"chart", from:"n", style:"bar", values:[-2, 3], labels:["A", "B"]};
  const values = defaults([{type:"range", key:"n", value:5}, chart, {type:"diff"}, {type:"multi", key:"p"}]);
  assert.deepEqual({...values}, {n:5, "#1":0, "#2":"after", p:[]});
  values.n = 12;
  const points = chartPoints(chart, values);
  assert.deepEqual(points.map(p => p.v), [-24, 36]);
  const filtered = chartPoints({...chart, filter:"p"}, {...values, p:["B"]});
  assert.deepEqual(filtered.map(p => [p.index, p.v]), [[1, 36]]);
  assert.ok(points[0].y > points[0].zero && points[1].y < points[1].zero);
});
