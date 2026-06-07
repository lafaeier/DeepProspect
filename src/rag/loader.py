"""文档加载与切分：PDF → 文本块。"""
from pathlib import Path
from pypdf import PdfReader

CHUNK_SIZE = 500
CHUNK_OVERLAP = 50

# ---- 文本切分器：优先 langchain_text_splitters，次选 langchain，兜底纯 Python ----
_splitter = None

def _get_splitter():
    """懒加载切分器，兼容不同版本的 langchain 安装。"""
    global _splitter
    if _splitter is not None:
        return _splitter

    # 方式1：langchain_text_splitters 独立包（0.2+ 推荐）
    try:
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        _splitter = RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP,
            separators=["\n\n", "\n", "。", ".", " ", ""],
        )
        return _splitter
    except ImportError:
        pass

    # 方式2：langchain 旧版内置
    try:
        from langchain.text_splitter import RecursiveCharacterTextSplitter
        _splitter = RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP,
            separators=["\n\n", "\n", "。", ".", " ", ""],
        )
        return _splitter
    except ImportError:
        pass

    # 方式3：纯 Python 降级实现
    _splitter = _SimpleTextSplitter(CHUNK_SIZE, CHUNK_OVERLAP)
    return _splitter


class _SimpleTextSplitter:
    """纯 Python 文本切分器，无外部依赖。"""

    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 50):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def split_text(self, text: str) -> list[str]:
        chunks = []
        start = 0
        while start < len(text):
            end = start + self.chunk_size
            # 尽量在段落边界断开
            if end < len(text):
                for sep in ["\n\n", "\n", "。", ".", " "]:
                    pos = text.rfind(sep, start, end)
                    if pos > start + self.chunk_size // 2:
                        end = pos + len(sep)
                        break
            chunks.append(text[start:end].strip())
            start = end - self.chunk_overlap
            if start >= len(text):
                break
        return [c for c in chunks if c]


def load_pdf(file_path: str | Path) -> str:
    """读取 PDF 文件，提取全部文本。"""
    reader = PdfReader(str(file_path))
    pages: list[str] = []
    for page in reader.pages:
        text = page.extract_text()
        if text:
            pages.append(text)
    return "\n\n".join(pages)


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE,
               chunk_overlap: int = CHUNK_OVERLAP) -> list[str]:
    """将长文本切分为重叠块。"""
    splitter = _get_splitter()
    return splitter.split_text(text)


def load_and_chunk(file_path: str | Path) -> list[str]:
    """加载 PDF 并切分为文本块。"""
    text = load_pdf(file_path)
    return chunk_text(text) if text.strip() else []


def load_all_pdfs(directory: str | Path) -> dict[str, list[str]]:
    """
    加载目录下所有 PDF，返回 {文件名: [文本块列表]}。
    用于初始化 RAG 知识库。
    """
    result: dict[str, list[str]] = {}
    for pdf_path in Path(directory).glob("*.pdf"):
        chunks = load_and_chunk(pdf_path)
        if chunks:
            result[pdf_path.name] = chunks
    return result
