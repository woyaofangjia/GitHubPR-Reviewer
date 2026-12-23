"""上下文增强：把整文件原文裁剪为「改动函数 + 直接调用点」的函数级上下文。

纯本地、确定性、无网络；仅使用标准库 ast。逐文件异常隔离、永不向上抛错（降级），
确保不阻断 /api/reviews。依赖方向：core 可依赖 schemas/config。
"""
import ast
import logging

from app.config import settings
from app.schemas import (
    CallSite,
    ContextGranularity,
    DiffFile,
    FunctionContext,
    RelatedCodeContext,
    StructuredDiff,
)

logger = logging.getLogger(__name__)


def _changed_lines(diff_file: DiffFile) -> set[int]:
    """基线侧改动行号：删除文件取旧侧，其余取新侧；二进制返回空。"""
    if diff_file.is_binary:
        return set()
    use_old = diff_file.change_type.value == "deleted"
    lines: set[int] = set()
    for hunk in diff_file.hunks:
        for change in hunk.lines:
            line_no = change.old_line_no if use_old else change.new_line_no
            if line_no is not None:
                lines.add(line_no)
    return lines


def _function_boundaries(source: str) -> list[FunctionContext]:
    """用 ast 提取函数/方法边界（含类方法与嵌套函数）；解析失败返回空。"""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return []
    parents: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    source_lines = source.splitlines()
    functions: list[FunctionContext] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        names = [node.name]
        cursor = parents.get(node)
        while cursor is not None:
            if isinstance(
                cursor, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                names.append(cursor.name)
            cursor = parents.get(cursor)
        qualified = ".".join(reversed(names))
        start = min([node.lineno] + [d.lineno for d in node.decorator_list])
        end = getattr(node, "end_lineno", node.lineno)
        content = "\n".join(source_lines[start - 1 : end])
        functions.append(
            FunctionContext(
                name=node.name,
                qualified_name=qualified,
                start_line=start,
                end_line=end,
                content=content or node.name,
                is_changed=False,
            )
        )
    functions.sort(key=lambda f: f.start_line)
    return functions


def _changed_functions(
    functions: list[FunctionContext], changed_lines: set[int]
) -> list[FunctionContext]:
    """把改动行映射到所在函数，多重包含取最内层；返回 is_changed=True 的函数。"""
    chosen: dict[str, FunctionContext] = {}
    for line in sorted(changed_lines):
        candidates = [f for f in functions if f.start_line <= line <= f.end_line]
        if not candidates:
            continue
        innermost = min(candidates, key=lambda f: f.end_line - f.start_line)
        chosen[innermost.qualified_name or innermost.name] = innermost
    result = [f.model_copy(update={"is_changed": True}) for f in chosen.values()]
    result.sort(key=lambda f: f.start_line)
    return result


def _find_call_sites(
    source: str, functions: list[FunctionContext], file_path: str
) -> list[CallSite]:
    """在文件自身 AST 内查找对改动函数的直接调用（Name / Attribute）。"""
    names = {f.name for f in functions}
    if not names:
        return []
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return []
    source_lines = source.splitlines()
    sites: list[CallSite] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        callee = None
        if isinstance(func, ast.Name) and func.id in names:
            callee = func.id
        elif isinstance(func, ast.Attribute) and func.attr in names:
            callee = func.attr
        if callee is None:
            continue
        lineno = getattr(node, "lineno", None)
        if lineno is None:
            continue
        snippet = ""
        if 0 <= lineno - 1 < len(source_lines):
            snippet = source_lines[lineno - 1].strip()
        sites.append(
            CallSite(
                file_path=file_path,
                line=lineno,
                callee=callee,
                snippet=snippet or callee,
            )
        )
    sites.sort(key=lambda s: (s.line, s.callee))
    return sites


def _window(
    function: FunctionContext, changed_lines: set[int], budget: int
) -> str:
    """单函数体超预算时，保留改动行附近窗口。"""
    if budget <= 0:
        return "（上下文过大已裁剪）"
    lines = function.content.splitlines()
    anchor = 0
    for line_no in sorted(changed_lines):
        if function.start_line <= line_no <= function.end_line:
            anchor = line_no - function.start_line
            break
    order = sorted(range(len(lines)), key=lambda i: (abs(i - anchor), i))
    picked: list[int] = []
    used = 0
    for index in order:
        cost = len(lines[index]) + 1
        if used + cost > budget:
            break
        picked.append(index)
        used += cost
    picked.sort()
    return "\n".join(lines[i] for i in picked) or "（上下文过大已裁剪）"


def _render_function_block(function: FunctionContext) -> str:
    return (
        f"### 改动函数 {function.qualified_name} "
        f"({function.start_line}-{function.end_line})\n{function.content}"
    )


def _build_function_context(
    diff_file: DiffFile, source: str
) -> dict | None:
    """识别改动函数与调用点并组装函数级 content；无函数归属返回 None。"""
    changed_lines = _changed_lines(diff_file)
    functions = _function_boundaries(source)
    changed_funcs = _changed_functions(functions, changed_lines)
    if not changed_funcs:
        return None
    degraded = False
    if len(changed_funcs) > settings.context_max_functions:
        changed_funcs = changed_funcs[: settings.context_max_functions]
        degraded = True
    file_path = diff_file.new_path or diff_file.old_path or ""
    call_sites = _find_call_sites(source, changed_funcs, file_path)
    budget = settings.context_max_chars
    parts: list[str] = []
    used = 0
    for function in changed_funcs:
        block = _render_function_block(function)
        if used + len(block) > budget:
            window = _window(function, changed_lines, budget - used)
            block = f"### 改动函数 {function.qualified_name}（已裁剪）\n{window}"
            degraded = True
        parts.append(block)
        used += len(block) + 1
    if call_sites:
        parts.append("### 直接调用点")
        used += len("### 直接调用点") + 1
        for site in call_sites:
            text = f"[{site.file_path}:{site.line}] {site.snippet}"
            if used + len(text) > budget:
                degraded = True
                break
            parts.append(text)
            used += len(text) + 1
    return {
        "content": "\n".join(parts),
        "functions": changed_funcs,
        "call_sites": call_sites,
        "degraded": degraded,
    }


def _enrich_one(
    diff_file: DiffFile, item: RelatedCodeContext
) -> RelatedCodeContext:
    if not item.available or item.content is None:
        return item.model_copy(
            update={"granularity": ContextGranularity.file, "degraded": False}
        )
    if not item.file_path.endswith(".py"):
        return item.model_copy(
            update={"granularity": ContextGranularity.file, "degraded": True}
        )
    built = _build_function_context(diff_file, item.content)
    if built is None:
        return item.model_copy(
            update={"granularity": ContextGranularity.file, "degraded": True}
        )
    return RelatedCodeContext(
        file_path=item.file_path,
        content=built["content"],
        available=True,
        source_ref=item.source_ref,
        granularity=ContextGranularity.function,
        functions=built["functions"],
        call_sites=built["call_sites"],
        degraded=built["degraded"],
    )


def enrich_context(
    structured: StructuredDiff, context: list[RelatedCodeContext]
) -> list[RelatedCodeContext]:
    """整文件上下文 → 函数级上下文；逐文件降级、永不向上抛错。"""
    if not context:
        return context
    if not settings.context_enhance_enabled:
        return [
            item.model_copy(
                update={"granularity": ContextGranularity.file, "degraded": False}
            )
            for item in context
        ]
    file_map: dict[str, DiffFile] = {}
    for diff_file in structured.files:
        path = diff_file.new_path or diff_file.old_path
        if path:
            file_map[path] = diff_file
    result: list[RelatedCodeContext] = []
    for item in context:
        diff_file = file_map.get(item.file_path)
        try:
            if diff_file is None:
                result.append(
                    item.model_copy(
                        update={
                            "granularity": ContextGranularity.file,
                            "degraded": True,
                        }
                    )
                )
            else:
                result.append(_enrich_one(diff_file, item))
        except Exception:  # 逐文件隔离：任何异常都降级，不阻断
            logger.warning("上下文增强失败，降级处理：%s", item.file_path)
            result.append(
                item.model_copy(
                    update={
                        "granularity": ContextGranularity.file,
                        "degraded": item.available,
                    }
                )
            )
    return result