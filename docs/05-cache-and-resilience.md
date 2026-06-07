# 05 — 缓存策略与错误处理

---

## 1. 缓存层级

| 层级 | 存储位置 | 内容 | 生命周期 |
|------|---------|------|---------|
| L1 | 内存 (`dict`) | 单次会话中的 LLM 响应 | 会话周期 |
| L2 | 本地文件 (`data/static/`) | 预置数据集、国家映射表 | 手动更新 |
| L3 | ChromaDB | 嵌入式白皮书/研究报告向量 | 持续累积 |
| L4 | Session Cache (`data/cache/`) | API 响应缓存（相同查询去重） | 24小时 |

---

## 2. 离线数据集

| 文件 | 来源 | 用途 |
|------|------|------|
| `macro_trends_cache.csv` | 预运行 pytrends 全量采集 | 流A 降级数据 |
| `kaggle_amazon_dataset.csv` | Kaggle 下载 | 流B 降级数据 |
| `country_codes.json` | 手动维护 | 区域→国家映射 |
| `documents/*.pdf` | 手动收集行业报告 | RAG 知识库 |

### macro_trends_cache.csv 格式

```csv
country_code,keyword,date,interest_value
US,kids toys,2024-01-01,78
DE,spielzeug,2024-01-01,65
JP,おもちゃ,2024-01-01,82
```

### kaggle_amazon_dataset.csv 格式

```csv
asin,title,price,review_count,rating,seller_id,category_path,country_code
B01N10345,Example Toy,19.99,234,4.5,SellerX,Toys/Games,US
```

---

## 3. 用户上传 CSV

UI 中 st.file_uploader 接受 CSV。标准列名（不区分大小写）：

```
ASIN | Title | Price | Reviews | Rating | Category | Seller | Country
```

上传后 `pandas` 读入并映射为 `list[MicroCompetitionRecord]`，替换或补充流B离线数据。

---

## 4. 错误分类与处理

| 类别 | 触发条件 | 处理策略 | 用户提示 |
|------|---------|---------|---------|
| **API限流 (429)** | pytrends/Reddit 请求过频 | 重试3次 → 切换备选 → 离线数据 | "数据源繁忙，已切换至备选源/历史数据" |
| **API超时** | 30s 未响应 | 直接切换备选 | "XX数据源响应超时，已切换备选源" |
| **API无Key (401)** | 环境变量未配置 | 跳过该级，直接降级 | "未检测到XX API Key，将使用离线数据" |
| **LLM调用失败** | 网络问题/配额耗尽 | 阶段一→规则匹配，阶段四→模板填充 | "AI服务暂不可用，已切换至离线分析模式" |
| **数据不足** | 某国家数据量为0 | 标记 `data_quality='estimated'`，中性打分 | "该区域数据覆盖不足，分析结果仅供参考" |
| **文件写入失败** | 磁盘满/权限问题 | 重试1次 + 提示 | "报告生成失败，请检查磁盘空间" |

---

## 5. 全局异常守卫

```python
# app.py 顶层
try:
    asyncio.run(run_pipeline(user_input))
except Exception as e:
    st.error(f"流水线执行异常: {str(e)}")
    # 确保不崩溃，展示已完成阶段的部分结果
    if st.session_state.metrics:
        st.warning("指标计算已完成，可查看部分结果")
```

**核心原则**：任何单个模块崩溃不影响已完成的阶段结果。用户始终能看到部分产出。

---

## 6. 重试配置 (`src/utils/retry.py`)

```python
from tenacity import retry, stop_after_attempt, wait_exponential
import config

@retry(
    stop=stop_after_attempt(config.MAX_RETRIES),    # 默认3次
    wait=wait_exponential(multiplier=1, min=2, max=10),
    reraise=True
)
async def api_call_with_retry(coro_func, *args, **kwargs):
    """对异步 API 调用的指数退避重试。"""
    return await coro_func(*args, **kwargs)
```

### 各 API 超时设置

```python
TIMEOUTS = {
    "pytrends": 30,
    "serper": 15,
    "aliexpress": 20,
    "reddit": 20,
    "newsapi": 15,
    "deepseek": 60,
}
```

---

## 7. 降级路径汇总

```
流A: pytrends ──(失败)──> Serper ──(失败)──> local CSV
流B: 速卖通 ──(失败)──> Serper购物 ──(失败)──> Kaggle CSV / 用户上传
流C: Reddit+RAG ──(失败)──> NewsAPI+RAG ──(失败)──> 纯RAG
LLM: DeepSeek ──(失败)──> 模板/规则引擎
```

降级全程不中断流水线，继续执行后续阶段。
