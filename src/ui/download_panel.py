"""下载面板：Word / PDF 报告导出。"""
import streamlit as st
from pathlib import Path


def render_download_panel():
    """渲染报告下载按钮。"""
    paths = st.session_state.get("download_paths", {})
    if not paths:
        return

    st.markdown("---")
    st.markdown("### 下载报告")

    col1, col2 = st.columns(2)

    with col1:
        docx_path = paths.get("docx", "")
        if docx_path and Path(docx_path).exists():
            with open(docx_path, "rb") as f:
                st.download_button(
                    label="下载 Word 报告 (.docx)",
                    data=f,
                    file_name=Path(docx_path).name,
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    type="primary",
                    use_container_width=True,
                )
            st.caption(f"文件大小：{Path(docx_path).stat().st_size / 1024:.1f} KB")
        else:
            st.button("Word 报告", disabled=True, use_container_width=True,
                      help="报告尚未生成或生成失败")

    with col2:
        pdf_path = paths.get("pdf", "")
        if pdf_path and Path(pdf_path).exists():
            with open(pdf_path, "rb") as f:
                st.download_button(
                    label="下载 PDF 报告 (.pdf)",
                    data=f,
                    file_name=Path(pdf_path).name,
                    mime="application/pdf",
                    use_container_width=True,
                )
            st.caption(f"文件大小：{Path(pdf_path).stat().st_size / 1024:.1f} KB")
        else:
            st.button("PDF 报告", disabled=True, use_container_width=True,
                      help="PDF 生成依赖 LibreOffice，若未安装则仅支持 Word")
