"""Conservative source declarations only. Never resolve variables, load modules or invoke CMake."""
import re
from typing import NamedTuple


class Declaration(NamedTuple):
    command: str
    line: int
    state: str


# Tokenize entire commands so examples inside arguments cannot become declarations.
# Bracket arguments and comments have matching, variable-length delimiters.
_TOKEN = re.compile(r'[ \t\r\n]+|#?\[(=*)\[|#[^\n]*|"(?:[^"\\]|\\.)*"|[()]|(?:[^ \t\r\n#"()\\]|\\.)+', re.S)
_LITERAL = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.:+/-]*")
_COMMANDS = ("find_package", "add_test", "enable_testing")


def _calls(text):
    pos, line, depth = 0, 1, 0
    name = None
    while pos < len(text):
        match = _TOKEN.match(text, pos)
        if not match:
            raise ValueError
        token = match[0]
        start = line
        end = match.end()
        if match[1] is not None:
            close = "]" + match[1] + "]"
            end = text.find(close, end)
            if end < 0:
                raise ValueError
            end += len(close)
        line += text.count("\n", pos, end)
        pos = end
        if token.startswith("#") or token.isspace():
            continue
        if name is None:
            if not re.fullmatch(r"[a-zA-Z_]\w*", token):
                raise ValueError
            name, number, args = token.lower(), start, []
        elif token == "(":
            depth += 1
            if depth > 1:
                args.append(token)
        elif not depth:
            raise ValueError
        elif token == ")":
            depth -= 1
            if depth:
                args.append(token)
            else:
                yield name, number, args
                name = None
        else:
            args.append(token[1:-1] if token.startswith('"') else token)
    if name is not None:
        raise ValueError


def _condition(args):
    """Return possible states of the then and remaining branches."""
    if len(args) == 1:
        value = args[0].upper()
        if value in ("0", "OFF", "FALSE", "NO", "N", "IGNORE", "NOTFOUND", "") or value.endswith("-NOTFOUND"):
            return "off", "direct"
        if value in ("1", "ON", "TRUE", "YES", "Y"):
            return "direct", "off"
        if re.fullmatch(r"[A-Za-z_]\w*", args[0]):
            return "conditional", "conditional"
    if len(args) == 2 and args[0] == "NOT":
        return _condition(args[1:])[::-1]
    return "unknown", "unknown"


def _combine(a, b):
    for state in ("off", "unknown", "conditional"):
        if state in (a, b):
            return state
    return "direct"


def _supported(name, args):
    if name == "enable_testing":
        return not args
    if name == "find_package":
        return bool(args and _LITERAL.fullmatch(args[0]))
    if args and args[0] == "NAME":
        return len(args) >= 4 and args[2] == "COMMAND" and all(_LITERAL.fullmatch(args[i]) for i in (1, 3))
    return len(args) >= 2 and all(_LITERAL.fullmatch(arg) for arg in args[:2])


def declarations(text):
    """Keep local branches distinct. Unknown control flow cannot establish presence or absence."""
    if text is None or "\ufffd" in text or "\0" in text:
        return [Declaration("unknown", 1, "unknown")]
    stack, found = [], []
    state = "direct"
    may_return = False
    try:
        for name, line, args in _calls(text.lstrip("\ufeff")):
            if name == "if":
                active, remaining = _condition(args)
                stack.append((name, state, remaining, may_return))
                may_return = False
                state = _combine(state, active)
            elif name in ("else", "elseif"):
                if not stack or stack[-1][0] != "if" or stack[-1][2] is None:
                    raise ValueError
                _, outer, available, outer_return = stack.pop()
                active, remaining = _condition(args) if name == "elseif" else ("direct", None)
                stack.append(("if", outer, _combine(available, remaining) if remaining else None, outer_return))
                state = _combine(outer, _combine(available, active))
            elif name in ("function", "macro", "foreach", "while"):
                stack.append((name, state, None, may_return))
                may_return = False
                state = _combine(state, "unknown")
            elif name in ("endif", "endfunction", "endmacro", "endforeach", "endwhile"):
                if not stack or stack[-1][0] != name[3:]:
                    raise ValueError
                block, state, _, outer_return = stack.pop()
                # A return can bypass the rest of the file, but not a sibling
                # branch. Defining a function or macro does not execute its body.
                if block in ("function", "macro"):
                    may_return = False
                if may_return:
                    state = _combine(state, "unknown")
                may_return = may_return or outer_return
            elif state != "off":
                if name in _COMMANDS:
                    found.append(Declaration(name, line, state if _supported(name, args) else "unknown"))
                elif name == "include" and args[:1] == ["CTest"]:
                    found.append(Declaration("enable_testing", line, _combine(state, "conditional")))
                elif name in ("cmake_language", "return"):
                    may_return = True
                    state = "unknown"
                    found.append(Declaration("unknown", line, "unknown"))
        if stack:
            raise ValueError
    except ValueError:
        return [Declaration("unknown", 1, "unknown")]
    return found
