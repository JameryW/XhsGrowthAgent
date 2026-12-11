# 第 21 期：选题 GEO 空白度打分（AI 搜索信源抢占）

## 背景

台账第 7 期的 **#37 GEO-CiteScore** 目前只有契约 `backend/services/visibility_contracts.py::geo_cite_score`
/ `rank_geo_keywords`，没有接进任何真实调用链：`topic_scorer` 打的是「热度 / 竞争度 / 收藏预测」，
没有任何一个数字回答「这个词在 AI 搜索里还有没有空白、值不值得抢」。

真实约束有三个，决定了本期的形状：

1. **不能新增抓取成本。** `topic_scorer` 已经拿了 50 条搜索结果和关键词热度，
   这些数据（帖子点赞分布、关键词均值）本身就足以算出空白度信号，再发一轮请求是浪费。
2. **必须确定性。** 这套打分会被写进 prompt 影响选题，不能有随机数、不能有额外 LLM 调用
   （LLM 自己评「这个词有没有被写烂」既贵又不可复核）。
3. **默认行为不能变。** 第 18–20 期的接线都是 opt-in：不要让没开开关的部署看到新的 prompt 文本。

## 目标

1. 新增 `backend/services/geo_signals.py`，把 `topic_scorer` 已经拿到的数据翻译成
   `geo_cite_score` 需要的四个信号，并给出候选词排名 + 一句确定性建议。
2. `backend/tools/analysis/topic_scorer.py` 在开关打开时，向返回值追加 `geo` 键；
   关闭时不追加任何键，既有键与值逐字节一致。
3. `backend/agents/content_strategist.py` 的 `_score_trend_topics` 在 `geo` 存在时：
   - 在注入 prompt 的行里追加 `，GEO空白 <score>（<best_keyword>）`；
   - 把 GEO 分作为「收藏预测、热度」之后的第三排序键（只在分数相同时起作用）。

开关：`XHS_GEO_SCORING`（`1/true/yes/on` 视为开启）。**默认关闭。**

## 信号定义（全部确定性，来自已有数据）

```
intent_specificity(text)   0..1   长尾/疑问/数字/限定词越多越具体
search_demand(post_count, average_likes)   帖子数 + 均值点赞/20
supply_density(likes)      0..1   点赞 ≥ max(50, 2×中位数) 的帖子占比（已被写透的强供给）
evidence_dispersion(likes) 0..1   1 − 前 3 高赞 / 全部点赞（现有笔记信息碎片化程度）

geo_cite_score = specificity × log1p(demand) / (1 + supply_density + dispersion)
```

- 供给密度越高 → 空白越少；证据越碎片化 → 越适合用列表/表格结构化内容抢 AI 搜索引用。
- 每个候选关键词单独算 `intent_specificity` 与 `search_demand`（有该词的 `avg_likes`
  就用它，否则用全局均值），`supply_density` / `evidence_dispersion` 共用同一批搜索结果。

## 模块 API

```python
GEO_SCORING_ENV = "XHS_GEO_SCORING"

def geo_scoring_enabled() -> bool: ...
def intent_specificity(text: str) -> float: ...
def supply_density(likes: Iterable[float]) -> float: ...
def evidence_dispersion(likes: Iterable[float]) -> float: ...
def search_demand(*, post_count: int, average_likes: float,
                  keyword_likes: float | None = None) -> float: ...
def build_geo_report(*, topic: str, keywords: Sequence[str] = (),
                     likes: Sequence[float] = (),
                     keyword_likes: Mapping[str, float] | None = None,
                     limit: int = 6) -> dict[str, Any]: ...
def maybe_geo_report(**kwargs: Any) -> dict[str, Any] | None: ...
```

`build_geo_report` 返回：

```python
{
  "enabled": True,
  "best_keyword": "...",
  "best_score": 0.0,          # 0..1 量级
  "signals": {"post_count", "average_likes", "supply_density", "evidence_dispersion"},
  "candidates": [GeoKeywordScore.as_dict(), ...],
  "recommendation": "空白明显：…" | "有空隙：…" | "竞争饱和：…" | "无候选关键词…",
}
```

## 验收标准

- `geo_signals.py` 只依赖 stdlib + `visibility_contracts`，无 LLM / 网络 / DB / 状态读写。
- 新增 `tests/unit/services/test_geo_signals.py` ≥ 10 个用例：开关、四类信号（含空输入、
  单样本、强供给、碎片化）、候选排名、去重与上限、确定性（两次调用相等）、
  三种建议分支、`keyword_likes` 覆盖、`maybe_geo_report` 开关。
- 新增 `tests/unit/tools/test_geo_scorer_wiring.py` ≥ 3 个用例：开关关闭时返回值无 `geo`
  键且既有键不变、开关打开时 `geo` 存在且排名可读、候选关键词进入 `best_keyword`。
- 新增 `tests/unit/agents/test_content_strategist_geo.py` ≥ 3 个用例：`geo` 进入 prompt
  行（含关键词）、同收藏/同热度时 GEO 分高者排前、无 `geo` 时 prompt 不出现 GEO 字样。
- 既有 `tests/unit/agents/test_content_strategist_topic_scorer.py`、
  `tests/unit/tools/test_topic_scorer_tool.py` 全绿（默认关闭即回归）。
- `ruff check .`、`ruff format --check backend tests`、`mypy --python-version 3.12 backend`
  全绿；全量 `pytest tests/unit` 绿。
- 文档：`README.zh-CN.md` 新增「第 21 期：选题 GEO 空白度打分」表；`.env.example` 与
  `scripts/deploy.sh` 增加 `XHS_GEO_SCORING`（保持 `test_deploy_env.py` 对齐）；
  `.trellis/spec/backend/directory-structure.md` services 树新增 `geo_signals.py`。

## 不在本期范围

- 不改 `heat_score` / `potential_score` / `collect_first` 的既有算法与取值。
- 不改模型路由、工作流拓扑、发布路径。
- 不做真正的 AI 搜索引擎查询（站外引用面审计仍属后续期）。
- 不新增依赖；不引入随机性；不做 LLM 判定。
