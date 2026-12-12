"""Public symbol extraction and base-vs-head diff (Python exact via ast, JS/TS best effort)."""

from __future__ import annotations

import ast
import re

from app.schemas.repo import ChangedSymbol, SymbolChange, SymbolKind

# name -> (kind, signature text)
SymbolTable = dict[str, tuple[SymbolKind, str]]

_JS_EXPORT_RE = re.compile(
    r"^[ \t]*export\s+(default\s+)?(?:declare\s+)?"
    r"(?:(async\s+)?(function)\*?|(class|abstract\s+class)"
    r"|(const|let|var)|(interface|type|enum))\s*(\w+)?([^\n]*)",
    re.MULTILINE,
)
_JS_EXPORT_LIST_RE = re.compile(r"\bexport\s*(?:type\s*)?\{([^}]*)\}", re.DOTALL)


def _is_private(name: str) -> bool:
    return name.startswith("_")


def _args_text(args: ast.arguments) -> str:
    return ast.unparse(args)


def _func_sig(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    ret = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    return f"{prefix} {node.name}({_args_text(node.args)}){ret}"


def extract_python_symbols(text: str) -> SymbolTable | None:
    """Public top-level symbols. Returns None when the source does not parse."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    table: SymbolTable = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            if not _is_private(node.name):
                table[node.name] = ("function", _func_sig(node))
        elif isinstance(node, ast.ClassDef):
            if not _is_private(node.name):
                _class_symbols(node, table)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if not _is_private(node.target.id):
                table[node.target.id] = ("variable", ast.unparse(node.annotation))
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and not _is_private(target.id):
                    table[target.id] = ("variable", target.id)
    return table


def _class_symbols(node: ast.ClassDef, table: SymbolTable) -> None:
    bases = ", ".join(ast.unparse(b) for b in node.bases)
    sig = f"class {node.name}({bases})"
    members: SymbolTable = {}
    for item in node.body:
        if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
            if item.name == "__init__":
                sig += f" __init__({_args_text(item.args)})"
            elif not _is_private(item.name):
                members[f"{node.name}.{item.name}"] = ("method", _func_sig(item))
        elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            if not _is_private(item.target.id):
                members[f"{node.name}.{item.target.id}"] = ("field", ast.unparse(item.annotation))
        elif isinstance(item, ast.Assign):
            for target in item.targets:
                if isinstance(target, ast.Name) and not _is_private(target.id):
                    members[f"{node.name}.{target.id}"] = ("field", target.id)
    table[node.name] = ("class", sig)
    table.update(members)


def extract_js_symbols(text: str) -> SymbolTable:
    """Exported names only (best effort, regex based)."""
    table: SymbolTable = {}
    for m in _JS_EXPORT_RE.finditer(text):
        is_default, _async, func, klass, var, other, name, rest = m.groups()
        kind: SymbolKind = "export"
        if func:
            kind = "function"
        elif klass:
            kind = "class"
        elif var:
            kind = "variable"
        symbol = name or ("default" if is_default else "")
        if not symbol:
            continue
        sig_tail = re.split(r"\{|=>|(?<![=!<>])=(?!=)", rest, maxsplit=1)[0].strip()
        keyword = func or klass or var or other or ""
        table[symbol] = (kind, f"{keyword} {symbol}{sig_tail}".strip())
    for m in _JS_EXPORT_LIST_RE.finditer(text):
        for part in m.group(1).split(","):
            names = [t for t in re.split(r"\s+as\s+", part.strip()) if t]
            if names:
                exported = names[-1]
                table.setdefault(exported, ("export", f"export {exported}"))
    return table


def extract_symbols(path: str, text: str) -> SymbolTable | None:
    if path.endswith(".py"):
        return extract_python_symbols(text)
    return extract_js_symbols(text)


def diff_symbols(
    file_path: str, base_text: str | None, head_text: str | None
) -> list[ChangedSymbol]:
    """Compare public symbols at base and head. A missing side counts as no symbols."""
    base = extract_symbols(file_path, base_text) if base_text is not None else {}
    head = extract_symbols(file_path, head_text) if head_text is not None else {}
    if base is None or head is None:
        return []
    changes: list[ChangedSymbol] = []
    for name in sorted(set(base) | set(head)):
        before = base.get(name)
        after = head.get(name)
        change: SymbolChange
        if before and not after:
            change = "removed"
        elif after and not before:
            change = "added"
        elif before and after and before[1] != after[1]:
            change = "signature_changed"
        else:
            continue
        entry = before or after
        if entry is None:
            continue
        changes.append(
            ChangedSymbol(
                file_path=file_path,
                name=name,
                kind=entry[0],
                change=change,
                before=before[1] if before else None,
                after=after[1] if after else None,
            )
        )
    return changes
