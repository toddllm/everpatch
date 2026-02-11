from __future__ import annotations


def line_start_idx(text: str, idx: int) -> int:
    start = text.rfind("\n", 0, idx)
    return 0 if start < 0 else start + 1


def line_end_idx(text: str, idx: int) -> int:
    end = text.find("\n", idx)
    return len(text) if end < 0 else end + 1


def find_matching_brace(text: str, open_idx: int) -> int:
    depth = 1
    i = open_idx + 1
    in_line_comment = False
    in_block_comment = False
    in_string = False
    in_char = False
    raw_end: str | None = None

    while i < len(text):
        if in_line_comment:
            if text[i] == "\n":
                in_line_comment = False
            i += 1
            continue

        if in_block_comment:
            if text[i : i + 2] == "*/":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue

        if raw_end is not None:
            end_idx = text.find(raw_end, i)
            if end_idx < 0:
                raise RuntimeError("Unterminated raw string while scanning braces")
            i = end_idx + len(raw_end)
            raw_end = None
            continue

        if in_string:
            if text[i] == "\\":
                i += 2
                continue
            if text[i] == '"':
                in_string = False
            i += 1
            continue

        if in_char:
            if text[i] == "\\":
                i += 2
                continue
            if text[i] == "'":
                in_char = False
            i += 1
            continue

        two = text[i : i + 2]
        if two == "//":
            in_line_comment = True
            i += 2
            continue
        if two == "/*":
            in_block_comment = True
            i += 2
            continue

        if text[i] == "R" and i + 1 < len(text) and text[i + 1] == '"':
            delim_start = i + 2
            paren_idx = text.find("(", delim_start)
            if paren_idx > -1:
                delim = text[delim_start:paren_idx]
                raw_end = ")" + delim + '"'
                i = paren_idx + 1
                continue

        if text[i] == '"':
            in_string = True
            i += 1
            continue
        if text[i] == "'":
            in_char = True
            i += 1
            continue

        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1

    raise RuntimeError("No matching closing brace found")
