# 07 — 测试策略

---

## 1. 测试金字塔

```
        ┌──────┐
        │ E2E  │  1-2个：完整流水线（离线数据模式）
        ├──────┤
        │ 集成  │  3-4个：LLM集成 | API集成 | 文档导出集成 | RAG检索集成
        ├──────┤
        │ 单元  │  15+个：指标函数 | 归一化 | 数据清洗 | 映射表 | 降级逻辑
        └──────┘
```

---

## 2. 关键测试用例

### 阶段一

| 测试点 | 输入 | 期望输出 | 方法 |
|--------|------|---------|------|
| 完整语义解析 | "分析儿童玩具在全球的市场" | category="儿童玩具", regions=["全球"], country_codes含US/DE/JP | Mock LLM |
| 区域映射 | regions=["东南亚"] | country_codes=["ID","TH","VN","PH","MY","SG"] | 查表断言 |
| LLM降级 | LLM 抛异常 | 回退到规则匹配，至少提取到品类 | Mock LLM 异常 |

### 阶段二

| 测试点 | 输入 | 期望输出 | 方法 |
|--------|------|---------|------|
| 流A降级链 | pytrends 抛429 | 自动切换到 Serper | Mock pytrends |
| 流B降级链 | 速卖通超时 | 自动切换到 Serper 购物 → 离线 CSV | Mock aiohttp |
| 流C降级链 | Reddit 抛异常 | 切换到 NewsAPI → 纯 RAG | Mock praw |
| 三流并行 | 流A失败 | 流B、流C不受影响，返回部分数据 | Mock 流A |
| 全降级 | 所有API不可用 | 全部通过离线数据返回，不崩溃 | Mock 所有API |

### 阶段三

| 测试点 | 输入 | 期望输出 | 方法 |
|--------|------|---------|------|
| 指标范围 | fixture 数据 | 所有得分在 [0,100] | 纯函数断言 |
| 空数据 | 空 market_data | 不崩溃，返回默认值50 | 边界测试 |
| 单国家 | 仅 US 有数据 | 仅返回 US，得分正确 | 纯函数断言 |
| 归一化 | [10,20,30,40,50] | [0,25,50,75,100] | 精确断言 |
| 归一化（全同值） | [30,30,30] | [50,50,50] | 精确断言 |
| 异常值过滤 | fixture 含极端价格 | 前后5%被移除 | 检查输出行数 |

### 阶段四

| 测试点 | 输入 | 期望输出 | 方法 |
|--------|------|---------|------|
| 正常分析 | metric fixture | Report 含所有国家分析 | Mock LLM 返回固定 JSON |
| LLM 返回非JSON | LLM 返回纯文本 | 自动重试 + Fallback 模板 | Mock LLM |
| 数据缺失标记 | 某国 data_quality="estimated" | LLM 分析中明确提及数据不足 | 检查 Prompt 是否含标记 |

### 阶段五

| 测试点 | 输入 | 期望输出 | 方法 |
|--------|------|---------|------|
| Docx 生成 | Report fixture | 文件存在，字节数 > 0 | 文件存在断言 |
| 图表生成 | Metrics fixture | 雷达图 PNG 文件存在 | 文件存在断言 |
| PDF 导出 | Docx 文件 | PDF 文件生成 | 文件存在断言 |

---

## 3. 固定数据 (Fixtures)

`tests/fixtures/` 目录：

```
fixtures/
├── sample_query.json           # StructuredQuery: "儿童玩具"在"全球"
├── sample_market_data.json     # MarketDataBundle: 模拟三流聚合数据（5个国家）
├── sample_metrics.json         # MetricsResult: 预期指标结果
├── sample_llm_response.json    # 模拟 LLM 分析输出
└── sample_report.json          # 完整 Report 对象
```

### sample_query.json

```json
{
  "category": "儿童玩具",
  "category_en": "kids toys",
  "regions": ["全球"],
  "country_codes": ["US", "DE", "JP", "ID", "BR"],
  "search_terms": [
    {"language": "en", "term": "kids toys", "country_code": "US"},
    {"language": "de", "term": "spielzeug", "country_code": "DE"},
    {"language": "ja", "term": "おもちゃ", "country_code": "JP"},
    {"language": "id", "term": "mainan anak", "country_code": "ID"},
    {"language": "pt", "term": "brinquedos infantis", "country_code": "BR"}
  ],
  "category_type": "general",
  "raw_input": "分析儿童玩具在全球的市场"
}
```

---

## 4. 运行测试

```bash
# 全部测试
pytest tests/ -v

# 单文件
pytest tests/test_stage3_metrics.py -v

# 带覆盖率
pytest tests/ --cov=src --cov-report=html

# 跳过需要 API Key 的集成测试
pytest tests/ -v -m "not integration"

# 只跑离线数据 E2E
pytest tests/ -v -m e2e
```

### pytest 配置（pyproject.toml 或 setup.cfg）

```ini
[tool.pytest.ini_options]
asyncio_mode = "auto"
markers = [
    "integration: requires real API keys",
    "e2e: end-to-end pipeline test",
]
```

---

## 5. Mock 策略

- **LLM**：使用 `pytest-mock` 拦截 `LLMClient.chat_json`，返回固定 JSON
- **HTTP**：使用 `aioresponses` 或 `pytest-httpx` 拦截外部 API 调用
- **pytrends**：直接 mock `pytrends` 模块，注入假数据
- **praw**：mock `praw.Reddit` 构造函数
- **文件系统**：使用 `tmp_path` fixture（pytest 内置）

---

## 6. CI 检查清单

- [ ] `pytest tests/ -v -m "not integration"` 全部通过
- [ ] `ruff check src/` 无 lint 错误
- [ ] `mypy src/` 类型检查通过（若启用）
- [ ] `docker compose build` 构建成功
- [ ] `docker compose up -d && curl http://localhost:8501` 返回 200
