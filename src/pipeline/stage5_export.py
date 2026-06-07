"""阶段五：渲染与导出 — 图表生成 + Word文档 + PDF转换。"""
import logging
from pathlib import Path
import config
from src.models.report import Report
from src.models.metrics import MetricsResult

logger = logging.getLogger(__name__)

CHARTS_DIR = config.OUTPUT_DIR / "charts"


def export_report(report: Report, metrics: MetricsResult) -> dict[str, str]:
    """
    阶段五主函数：生成图表和文档，返回文件路径字典。

    返回: {"docx": "path/to/report.docx", "pdf": "path/to/report.pdf"}
    """
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. 生成图表 PNG
    radar_paths = _generate_radar_charts(report)
    ranking_path = _generate_ranking_chart(metrics)

    # 将图表路径回填到 Report 中
    for i, analysis in enumerate(report.country_analyses):
        cc = analysis.country_code
        if cc in radar_paths:
            analysis.radar_chart_path = radar_paths[cc]
    report.ranking_chart_path = ranking_path

    # 2. 构建 Word 文档
    docx_path = _build_docx(report, metrics, radar_paths, ranking_path)

    # 3. 转换 PDF
    pdf_path = _convert_to_pdf(docx_path)

    return {
        "docx": docx_path,
        "pdf": pdf_path if pdf_path else "",
    }


# ==================== 图表生成 ====================

def _generate_radar_charts(report: Report) -> dict[str, str]:
    """为每个国家生成三维雷达图 PNG。"""
    paths: dict[str, str] = {}
    for analysis in report.country_analyses:
        m = analysis.metrics
        try:
            path = str(CHARTS_DIR / f"{analysis.country_code}_radar.png")
            _render_radar_pyecharts(
                path=path,
                country_name=analysis.country_name,
                saturation=m.saturation_score,
                competition=m.competition_score,
                ltv=m.ltv_score,
            )
            paths[analysis.country_code] = path
        except Exception as e:
            logger.warning("Radar chart failed for %s (pyecharts): %s", analysis.country_code, e)
            try:
                path = str(CHARTS_DIR / f"{analysis.country_code}_radar.png")
                _render_radar_matplotlib(
                    path=path,
                    country_name=analysis.country_name,
                    saturation=m.saturation_score,
                    competition=m.competition_score,
                    ltv=m.ltv_score,
                )
                paths[analysis.country_code] = path
            except Exception as e2:
                logger.warning("Radar chart failed for %s (matplotlib): %s", analysis.country_code, e2)
    return paths


def _generate_ranking_chart(metrics: MetricsResult) -> str:
    """生成全球潜力排名条形图。"""
    path = str(CHARTS_DIR / "ranking.png")
    try:
        _render_ranking_pyecharts(path, metrics)
    except Exception as e:
        logger.warning("Ranking chart failed (pyecharts): %s", e)
        try:
            _render_ranking_matplotlib(path, metrics)
        except Exception as e2:
            logger.warning("Ranking chart failed (matplotlib): %s", e2)
            return ""
    return path


def _render_radar_pyecharts(path: str, country_name: str,
                            saturation: float, competition: float, ltv: float):
    """Pyecharts 版雷达图，通过 snapshot_selenium 渲染为 PNG。"""
    from pyecharts.charts import Radar
    from pyecharts import options as opts
    from pyecharts.render import make_snapshot
    from snapshot_selenium import snapshot

    # 竞争友好度 = 100 - 竞争度
    friendliness = 100 - competition

    schema = [
        opts.RadarIndicatorItem(name="需求饱和度", max_=100),
        opts.RadarIndicatorItem(name="竞争友好度", max_=100),
        opts.RadarIndicatorItem(name="客户LTV", max_=100),
    ]

    chart = (
        Radar(init_opts=opts.InitOpts(width="600px", height="400px"))
        .add_schema(schema=schema, shape="polygon")
        .add(
            series_name=country_name,
            data=[[saturation, friendliness, ltv]],
            color="#5470C6",
            areastyle_opts=opts.AreaStyleOpts(opacity=0.3),
            linestyle_opts=opts.LineStyleOpts(width=2),
        )
        .set_series_opts(label_opts=opts.LabelOpts(is_show=False))
        .set_global_opts(
            title_opts=opts.TitleOpts(title=f"{country_name} 三维雷达图"),
            legend_opts=opts.LegendOpts(is_show=False),
        )
    )
    make_snapshot(snapshot, chart.render(), path)


def _render_radar_matplotlib(path: str, country_name: str,
                             saturation: float, competition: float, ltv: float):
    """Matplotlib 版雷达图（Pyecharts 渲染失败时回退）。"""
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    friendliness = 100 - competition
    categories = ["需求饱和度", "竞争友好度", "客户LTV"]
    values = [saturation, friendliness, ltv]

    angles = np.linspace(0, 2 * np.pi, len(categories), endpoint=False).tolist()
    values += values[:1]
    angles += angles[:1]

    fig, ax = plt.subplots(figsize=(6, 4), subplot_kw=dict(polar=True))
    ax.fill(angles, values, color="#5470C6", alpha=0.3)
    ax.plot(angles, values, color="#5470C6", linewidth=2)
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(categories, fontsize=10)
    ax.set_ylim(0, 100)
    ax.set_yticks([20, 40, 60, 80, 100])
    ax.set_yticklabels(["20", "40", "60", "80", "100"], fontsize=8)
    ax.set_title(f"{country_name} 三维雷达图", pad=20, fontsize=13)

    plt.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def _render_ranking_pyecharts(path: str, metrics: MetricsResult):
    """Pyecharts 版排名条形图。"""
    from pyecharts.charts import Bar
    from pyecharts import options as opts
    from pyecharts.render import make_snapshot
    from snapshot_selenium import snapshot

    countries = metrics.countries[:15]
    names = [c.country_name for c in countries][::-1]  # 逆序使顶部为第一
    scores = [c.composite_score for c in countries][::-1]

    chart = (
        Bar(init_opts=opts.InitOpts(width="800px", height="500px"))
        .add_xaxis(names)
        .add_yaxis(
            "综合潜力得分",
            scores,
            itemstyle_opts=opts.ItemStyleOpts(color="#5470C6"),
            label_opts=opts.LabelOpts(position="right", formatter="{c:.0f}"),
        )
        .reversal_axis()
        .set_global_opts(
            title_opts=opts.TitleOpts(title="全球市场潜力综合排名"),
            xaxis_opts=opts.AxisOpts(min_=0, max_=100),
            yaxis_opts=opts.AxisOpts(
                axislabel_opts=opts.LabelOpts(font_size=11),
            ),
        )
    )
    make_snapshot(snapshot, chart.render(), path)


def _render_ranking_matplotlib(path: str, metrics: MetricsResult):
    """Matplotlib 版排名条形图。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    countries = metrics.countries[:15][::-1]
    names = [c.country_name for c in countries]
    scores = [c.composite_score for c in countries]

    fig, ax = plt.subplots(figsize=(8, 5))
    colors = ["#91CC75" if s >= 60 else "#FAC858" if s >= 40 else "#EE6666" for s in scores]
    bars = ax.barh(names, scores, color=colors, edgecolor="white")
    for bar, score in zip(bars, scores):
        ax.text(bar.get_width() + 1, bar.get_y() + bar.get_height() / 2,
                f"{score:.0f}", va="center", fontsize=9)
    ax.set_xlim(0, 105)
    ax.set_xlabel("综合潜力得分")
    ax.set_title("全球市场潜力综合排名")
    plt.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


# ==================== Word 文档构建 ====================

def _build_docx(report: Report, metrics: MetricsResult,
                radar_paths: dict[str, str], ranking_path: str) -> str:
    """使用 python-docx 按模板构建完整报告。"""
    from docx import Document
    from docx.shared import Inches, Pt, Cm, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT

    doc = Document()

    # ---- 样式设置 ----
    style = doc.styles["Normal"]
    style.font.name = "Microsoft YaHei"
    style.font.size = Pt(11)
    style.paragraph_format.space_after = Pt(6)

    # ---- 1. 封面 ----
    for _ in range(4):
        doc.add_paragraph()
    title_para = doc.add_paragraph()
    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title_para.add_run(report.title)
    run.bold = True
    run.size = Pt(22)
    run.font.color.rgb = RGBColor(0x1A, 0x3C, 0x6E)

    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run(f"生成时间：{report.generated_at.strftime('%Y-%m-%d %H:%M')}")
    run.size = Pt(11)
    run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)

    doc.add_paragraph()
    category_para = doc.add_paragraph()
    category_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = category_para.add_run(f"分析品类：{metrics.query_category}")
    run.size = Pt(13)
    run.font.color.rgb = RGBColor(0x54, 0x70, 0xC6)
    doc.add_page_break()

    # ---- 2. 摘要 ----
    doc.add_heading("执行摘要", level=1)
    for p_text in report.summary.split("\n"):
        if p_text.strip():
            doc.add_paragraph(p_text.strip())
    doc.add_page_break()

    # ---- 3. 综合排名 ----
    doc.add_heading("综合排名", level=1)

    # 排名条形图
    if ranking_path and Path(ranking_path).exists():
        doc.add_picture(ranking_path, width=Inches(6.0))
        last_paragraph = doc.paragraphs[-1]
        last_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # 排名表格
    doc.add_paragraph()
    table = doc.add_table(rows=1, cols=6)
    table.style = "Light Grid Accent 1"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = table.rows[0].cells
    hdr[0].text = "排名"
    hdr[1].text = "国家/区域"
    hdr[2].text = "需求饱和度"
    hdr[3].text = "竞争程度"
    hdr[4].text = "客户LTV"
    hdr[5].text = "综合潜力"

    for rank, c in enumerate(metrics.countries, 1):
        row = table.add_row()
        cells = row.cells
        cells[0].text = str(rank)
        cells[1].text = c.country_name
        cells[2].text = f"{c.saturation_score:.1f}"
        cells[3].text = f"{c.competition_score:.1f}"
        cells[4].text = f"{c.ltv_score:.1f}"
        cells[5].text = f"{c.composite_score:.1f}"

    doc.add_page_break()

    # ---- 4. 各国详情 ----
    doc.add_heading("各国市场详细分析", level=1)

    for analysis in report.country_analyses:
        m = analysis.metrics
        doc.add_heading(f"{analysis.country_name} (综合潜力: {m.composite_score:.0f}/100)", level=2)

        # 雷达图
        chart_path = radar_paths.get(analysis.country_code, "")
        if chart_path and Path(chart_path).exists():
            doc.add_picture(chart_path, width=Inches(3.5))
            last_paragraph = doc.paragraphs[-1]
            last_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # LLM 分析文本
        if analysis.llm_analysis:
            doc.add_heading("市场分析", level=3)
            doc.add_paragraph(analysis.llm_analysis)

        # 建议
        if analysis.recommendations:
            doc.add_heading("行动建议", level=3)
            for rec in analysis.recommendations:
                p = doc.add_paragraph(style="List Bullet")
                p.text = rec

        # 数据质量
        quality_label = {
            "full": "完整数据", "partial": "部分数据（部分维度为估算值）",
            "estimated": "估算数据（数据覆盖不足，仅供参考）",
        }.get(m.data_quality, m.data_quality)
        doc.add_paragraph(f"数据质量：{quality_label}")

        doc.add_paragraph()  # 间距

    # ---- 5. 附录 ----
    doc.add_page_break()
    doc.add_heading("附录：数据来源与说明", level=1)
    doc.add_paragraph("本报告数据基于以下来源：")
    sources = [
        "宏观需求数据：Google Trends (pytrends) / Serper 搜索指数",
        "微观竞争数据：速卖通开放平台 / Serper 商品搜索 / 公开电商数据集",
        "定性洞察数据：Reddit 社区讨论 / NewsAPI 行业新闻 / 本地白皮书知识库 (RAG)",
        "综合分析：DeepSeek 大语言模型",
    ]
    for s in sources:
        p = doc.add_paragraph(style="List Bullet")
        p.text = s

    doc.add_paragraph()
    doc.add_paragraph(
        "注意事项：\n"
        "1. 各维度得分经 Min-Max 归一化至 0-100 区间，为相对排名而非绝对评分。\n"
        "2. 综合潜力得分 = 需求饱和度 × 0.45 + 竞争友好度 × 0.35 + 客户LTV × 0.20。\n"
        "3. 数据质量标记说明：full=三流数据覆盖充分；partial=部分维度为估算值；"
        "estimated=多数维度基于离线数据估算。\n"
        "4. 本报告仅供决策参考，不构成投资建议。"
    )

    # 保存
    docx_path = str(config.OUTPUT_DIR / f"report_{report.generated_at.strftime('%Y%m%d_%H%M%S')}.docx")
    doc.save(docx_path)
    logger.info("Docx saved: %s", docx_path)
    return docx_path


# ==================== PDF 转换 ====================

def _convert_to_pdf(docx_path: str) -> str | None:
    """使用 docx2pdf 将 Word 转为 PDF。"""
    if not docx_path:
        return None
    try:
        from docx2pdf import convert
        output_dir = str(Path(docx_path).parent)
        convert(docx_path, output_dir)
        pdf_path = docx_path.replace(".docx", ".pdf")
        if Path(pdf_path).exists():
            logger.info("PDF saved: %s", pdf_path)
            return pdf_path
    except Exception as e:
        logger.warning("PDF conversion failed: %s", e)
    return None
