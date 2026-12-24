"""Versioned, inert message components. Clients receive only validated descriptions."""
import hashlib
import json
import re
import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

INSTRUCTIONS = """当筛选数据、比较方案、收集任务参数、分步讲解或修改文稿适合直接操作时，在最终回复的 Markdown 段落之间插入 whitz-ui 围栏代码块。先给出可独立阅读的简短结论。普通问答不用。不要用它代替当前任务的澄清、权限审批或收集密码。每条最多 4 个，示例：
```whitz-ui
{"v":1,"id":"budget","title":"团队月费","blocks":[{"type":"range","key":"n","label":"人数","min":1,"max":30,"value":5},{"type":"metric","label":"A 月费","from":"n","rate":30,"unit":"元"},{"type":"metric","label":"B 月费","from":"n","rate":20,"base":100,"unit":"元"},{"type":"select","key":"plan","label":"方案","options":["A","B"]}],"action":"生成年度预算"}
```
只用 JSON。id 和每个输入 key 用唯一英文字母开头的短标识。最多 16 个 blocks，每个要有 label。可组合：
range 整数滑块，select 单选、multi 多选、steps 分步图解用 options 字符串数组，可带同长度 details 逐项说明，text 文本框可带 initial 原文（适合局部编辑）。以上需 key。
metric 根据前面的 range 计算 base + rate × 数值，base 默认0。chart 的 style 为 bar 或 line，labels 为横轴字符串数组，values 为对应数字数组，可选 from 引用前面的 range 做倍数模拟。需要筛选时，chart 的 filter 引用前面一个 multi 的 key，其 options 与 labels 完全一致，未选时显示全部。
diff 带 before、after 两段文字对比版本。图表可点选数据点。action 为提交给助手继续处理的简短动作名。各控件仅供预览，提交后才会发起新一轮。不要编造真实数据，不生成脚本。"""

FENCE = re.compile(r"^```whitz-ui[ \t]*\r?\n(.*?)^```[ \t]*\r?$", re.M | re.S)
Key = Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_]{0,31}$")]
Label = Annotated[str, Field(min_length=1, max_length=100)]
Number = Annotated[float, Field(allow_inf_nan=False, ge=-1e9, le=1e9)]
Text = Annotated[str, Field(max_length=2000)]


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    label: Label


class Input(Item):
    key: Key


class Slider(Input):
    type: Literal["range"]
    min: int = Field(ge=-100000, le=100000)
    max: int = Field(ge=-100000, le=100000)
    value: int


class Choice(Input):
    type: Literal["select", "multi", "steps"]
    options: list[Label] = Field(min_length=1, max_length=24)
    details: list[Text] | None = None


class Editor(Input):
    type: Literal["text"]
    initial: Text = ""


class Metric(Item):
    type: Literal["metric"]
    source: Key = Field(alias="from")
    rate: Number
    base: Number = 0
    unit: str = Field(default="", max_length=12)


class Chart(Item):
    type: Literal["chart"]
    style: Literal["bar", "line"] = "bar"
    labels: list[Label] = Field(min_length=1, max_length=48)
    values: list[Number] = Field(min_length=1, max_length=48)
    source: Key | None = Field(default=None, alias="from")
    filter: Key | None = None


class Diff(Item):
    type: Literal["diff"]
    before: Text
    after: Text


Block = Annotated[Slider | Choice | Editor | Metric | Chart | Diff, Field(discriminator="type")]


class Card(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    v: Literal[1]
    id: Key
    title: Label
    blocks: list[Block] = Field(min_length=1, max_length=16)
    action: Label

    @model_validator(mode="after")
    def check_bindings(self):
        keys, ranges, filters = set(), set(), {}
        for b in self.blocks:
            if isinstance(b, Input):
                if b.key in keys or b.key in ("constructor", "prototype", "toString", "valueOf"):
                    raise ValueError("invalid key")
                keys.add(b.key)
            if isinstance(b, Slider):
                if not b.min <= b.value <= b.max or b.min == b.max:
                    raise ValueError("invalid range")
                ranges.add(b.key)
            if isinstance(b, Choice) and (
                len(set(b.options)) != len(b.options) or
                (b.details is not None and len(b.details) != len(b.options))
            ):
                raise ValueError("invalid choices")
            if isinstance(b, (Chart, Metric)) and b.source and b.source not in ranges:
                raise ValueError("unknown slider")
            if isinstance(b, Choice) and b.type == "multi":
                filters[b.key] = b.options
            if isinstance(b, Chart) and b.filter and filters.get(b.filter) != b.labels:
                raise ValueError("unknown chart filter")
            if isinstance(b, Chart) and len(b.values) != len(b.labels):
                raise ValueError("chart length")
        return self

    @property
    def revision(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()[:20]


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: uuid.UUID
    revision: str = Field(pattern="^[0-9a-f]{20}$")
    values: dict = Field(max_length=16)


def cards(content: str):
    seen = set()
    for index, match in enumerate(FENCE.finditer(content)):
        if index >= 4:
            break
        try:
            if len(match[1]) > 16000:
                continue
            card = Card.model_validate_json(match[1])
            if card.id not in seen and "\\u0000" not in card.model_dump_json():
                seen.add(card.id)
                yield index, card
        except (ValidationError, ValueError):
            continue


def summary(content: str) -> str:
    placeholder = "（交互内容仅在原对话中可用）"
    # A stopped response can end halfway through its final card.
    return re.sub(r"(?ms)^```whitz-ui[ \t]*(?:\r?\n.*|\Z)", placeholder, FENCE.sub(placeholder, content))


def render_request(card: Card, values: dict) -> str:
    """Use only server-owned labels, data and operations. Never evaluate expressions."""
    missing = ValueError("请检查选项、数值及文本长度")
    fields = {}
    expected = set()
    for i, block in enumerate(card.blocks):
        key = block.key if isinstance(block, Input) else f"#{i}"
        value = values.get(key)
        if isinstance(block, Metric):
            number = f"{block.base + block.rate * values[block.source]:.4f}".rstrip("0").rstrip(".")
            value = number + block.unit
        else:
            expected.add(key)
            if isinstance(block, Slider):
                if type(value) is not int or not block.min <= value <= block.max:
                    raise missing
            elif isinstance(block, Editor):
                if not isinstance(value, str) or len(value) > 2000:
                    raise missing
            elif isinstance(block, Choice):
                picks = value if block.type == "multi" else [value]
                if (not isinstance(picks, list) or len(picks) > len(block.options)
                        or any(x not in block.options for x in picks) or len(set(picks)) != len(picks)):
                    raise missing
                if block.details:
                    value = [(x, block.details[block.options.index(x)]) for x in picks]
            elif isinstance(block, Chart):
                picks = values.get(block.filter) or block.labels
                if type(value) is not int or not 0 <= value < len(block.labels) or block.labels[value] not in picks:
                    raise missing
                factor = values[block.source] if block.source else 1
                value = {"选中": [block.labels[value], block.values[value] * factor],
                         "可见数据": [[k, n * factor] for k, n in zip(block.labels, block.values) if k in picks]}
            elif isinstance(block, Diff):
                if value not in ("before", "after"):
                    raise missing
                value = ["原文" if value == "before" else "修改版", getattr(block, value)]
        fields[f"{i+1}. {block.label}"] = value
    if expected != set(values):
        raise missing
    result = f"《{card.title}》{card.action}\n" + json.dumps(fields, ensure_ascii=False, indent=2)
    if len(result) > 12000 or "\\u0000" in result or "\x00" in result:
        raise ValueError("内容过长或包含无效字符")
    return result
