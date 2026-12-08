
import os
import re
import csv
import json
import argparse
import time
from pathlib import Path

from tree_sitter import Language, Parser
import tree_sitter_c


# ============================================================
# 1. Logging method grouping
# ============================================================

EXACT_LOG_METHODS = {
    "printk", "_printk", "vprintk", "vprintk_emit",
    "printk_deferred", "printk_ratelimited",
    "printk_once", "printk_deferred_once",

    "print_hex_dump", "print_hex_dump_bytes",
    "print_hex_dump_debug",

    "trace_printk", "trace_vprintk",
    "bpf_printk", "bpf_trace_printk",
    "bpf_trace_vprintk",

    "dump_stack", "show_stack",
    "warn_slowpath_fmt", "__warn", "__warn_printk",

    "warn_on", "warn_on_once",
    "warn_on_ratelimit", "warn_taint",
    "warn_taint_once",

    "bug", "bug_on", "panic",

    "pr_cont", "pr_cont_once",

    "ext4_msg", "jbd2_msg",
}

EXTRA_METHODS = {
    # Add custom / new logging methods here.
    # "my_custom_log",
    # "custom_debug_print",
}

NON_LOGGING_METHODS = {
    "snprintf", "scnprintf", "sprintf",
    "vsnprintf", "vscnprintf", "vsprintf",
    "seq_printf", "seq_vprintf",
    "trace_seq_printf", "drm_printf",
    "hex_dump_to_buffer",

    "printk_index_wrap",
    "__printk_index_emit",
    "printk_get_level",
    "printk_parse_prefix",
}

PRINT_RE = re.compile(
    r"(?:^|_)(?:print|printk|vprintk|hex_dump)(?:_|$)",
    re.IGNORECASE
)

LOG_RE = re.compile(
    r"(?:^|_)(?:log|logging)(?:_|$)",
    re.IGNORECASE
)

SEVERITY_METHOD_RE = re.compile(
    r"(?:^|_)"
    r"(?:emerg|alert|crit|critical|err|error|warn|warning|"
    r"notice|info|debug|dbg|vdbg|devel|fatal|panic|bug)"
    r"(?:_|$)",
    re.IGNORECASE
)

NON_LOGGING_PREFIXES = (
    "get_", "set_", "find_", "lookup_",
    "query_", "read_", "write_", "parse_",
    "fill_", "copy_", "update_", "load_",
    "save_", "fetch_", "check_", "calc_",
)


def classify_logging_method(method):

    name = method.lower()

    if name in NON_LOGGING_METHODS:
        return None

    if name in {m.lower() for m in EXTRA_METHODS}:
        return "custom"

    if name in EXACT_LOG_METHODS:
        return "exact"

    if PRINT_RE.search(name):
        return "print_family"

    if LOG_RE.search(name):
        return "log_family"

    if (
        SEVERITY_METHOD_RE.search(name)
        and not name.startswith(NON_LOGGING_PREFIXES)
    ):
        return "severity_suffix"

    return None


# ============================================================
# 2. Severity classification
# ============================================================

SEVERITY_METHOD_RULES = [
    ("EMERG", r"(?:^|_)(?:emerg|panic|fatal)(?:_|$)"),
    ("ALERT", r"(?:^|_)(?:alert)(?:_|$)"),
    ("CRIT", r"(?:^|_)(?:crit|critical|bug)(?:_|$)"),
    ("ERROR", r"(?:^|_)(?:err|error)(?:_|$)"),
    ("WARNING", r"(?:^|_)(?:warn|warning)(?:_|$)"),
    ("NOTICE", r"(?:^|_)(?:notice)(?:_|$)"),
    ("INFO", r"(?:^|_)(?:info)(?:_|$)"),
    ("DEBUG", r"(?:^|_)(?:debug|dbg|vdbg|devel)(?:_|$)"),
]

KERN_SEVERITY = [
    ("KERN_EMERG", "EMERG"),
    ("KERN_ALERT", "ALERT"),
    ("KERN_CRIT", "CRIT"),
    ("KERN_ERR", "ERROR"),
    ("KERN_ERROR", "ERROR"),
    ("KERN_WARNING", "WARNING"),
    ("KERN_WARN", "WARNING"),
    ("KERN_NOTICE", "NOTICE"),
    ("KERN_INFO", "INFO"),
    ("KERN_DEBUG", "DEBUG"),
]


def remove_c_strings_and_comments(code):

    code = re.sub(
        r'(?:u8|u|U|L)?"(?:\\.|[^"\\])*"',
        " ",
        code,
        flags=re.DOTALL
    )

    code = re.sub(
        r"/\*.*?\*/|//[^\r\n]*",
        " ",
        code,
        flags=re.DOTALL
    )

    return code


def classify_severity(method, arguments_code=""):

    name = method.lower()

    # Method-name-based classification.
    for level, pattern in SEVERITY_METHOD_RULES:

        if re.search(pattern, name, re.IGNORECASE):
            return level

    # printk(KERN_XXX) classification.
    arguments_code = remove_c_strings_and_comments(
        arguments_code
    )

    for kern_name, level in KERN_SEVERITY:

        if re.search(
            r"\b" + re.escape(kern_name) + r"\b",
            arguments_code
        ):
            return level

    return "UNKNOWN"


# ============================================================
# 3. Tree-sitter utilities
# ============================================================

def walk(node):

    stack = [node]

    while stack:

        current = stack.pop()

        yield current

        stack.extend(reversed(current.named_children))


def node_text(node, source):

    return source[
        node.start_byte:node.end_byte
    ].decode("utf-8", errors="replace")


def find_ancestor(node, target_types):

    current = node

    while current is not None:

        if current.type in target_types:
            return current

        current = current.parent

    return None


def get_callee_name(call_node, source):

    func_node = call_node.child_by_field_name("function")

    if func_node is None:
        return ""

    if func_node.type == "identifier":
        return node_text(func_node, source)

    identifiers = [
        n for n in walk(func_node)
        if n.type in ("identifier", "field_identifier")
    ]

    if identifiers:
        return node_text(identifiers[-1], source)

    return ""


# ============================================================
# 4. Extract enclosing function
# ============================================================

def get_function_name(function_node, source):

    if function_node is None:
        return "<global>"

    declarator = function_node.child_by_field_name("declarator")

    if declarator is None:
        return "<unknown>"

    function_declarators = [
        n for n in walk(declarator)
        if n.type == "function_declarator"
    ]

    if function_declarators:

        name_declarator = (
            function_declarators[0].child_by_field_name(
                "declarator"
            )
        )

        if name_declarator is not None:

            identifiers = [
                n for n in walk(name_declarator)
                if n.type == "identifier"
            ]

            if identifiers:
                return node_text(identifiers[0], source)

    identifiers = [
        n for n in walk(declarator)
        if n.type == "identifier"
    ]

    if identifiers:
        return node_text(identifiers[0], source)

    return "<unknown>"


def get_enclosing_function(call_node, source):

    function_node = find_ancestor(
        call_node,
        {"function_definition"}
    )

    return get_function_name(function_node, source)


# ============================================================
# 5. Extract complete logging statement
# ============================================================

STATEMENT_TYPES = {
    "expression_statement",
    "return_statement",
    "declaration",
    "if_statement",
    "switch_statement",
    "while_statement",
    "do_statement",
    "for_statement",
    "goto_statement",
    "break_statement",
    "continue_statement",
}


def get_complete_statement(call_node, source):

    statement_node = find_ancestor(
        call_node,
        STATEMENT_TYPES
    )

    if statement_node is None:
        statement_node = call_node

    statement = node_text(
        statement_node, source
    ).strip()

    start_line = statement_node.start_point.row + 1
    end_line = statement_node.end_point.row + 1

    return statement, start_line, end_line


# ============================================================
# 6. Extract C string literals
# ============================================================

def decode_c_string_literal(raw):

    raw = raw.strip()

    raw = re.sub(
        r"^(?:u8|u|U|L)(?=\")",
        "",
        raw
    )

    if raw.startswith('"') and raw.endswith('"'):
        return raw[1:-1]

    return raw


def is_trivia_between_literals(gap):

    gap = re.sub(
        r"/\*.*?\*/",
        "",
        gap,
        flags=re.DOTALL
    )

    gap = re.sub(r"//[^\r\n]*", "", gap)

    return not gap.strip()


def extract_string_groups(arg_node, source):

    literal_nodes = [
        n for n in walk(arg_node)
        if n.type in (
            "string_literal",
            "system_lib_string"
        )
    ]

    groups = []
    previous_node = None

    for literal_node in literal_nodes:

        raw = node_text(literal_node, source)

        value = decode_c_string_literal(raw)

        if previous_node is not None:

            gap = source[
                previous_node.end_byte:literal_node.start_byte
            ].decode("utf-8", errors="replace")

            if is_trivia_between_literals(gap):
                groups[-1] += value
            else:
                groups.append(value)

        else:
            groups.append(value)

        previous_node = literal_node

    return groups


def get_call_argument_nodes(call_node):

    arguments = call_node.child_by_field_name("arguments")

    if arguments is None:
        return []

    return [
        n for n in arguments.named_children
        if n.type != "comment"
    ]


def extract_call_strings(call_node, source):

    args = get_call_argument_nodes(call_node)

    all_strings = []

    template = ""
    format_arg_index = None

    for arg_index, arg in enumerate(args):

        groups = extract_string_groups(arg, source)

        if not groups:
            continue

        all_strings.extend(groups)

        # The first argument containing string literals
        # is treated as the format argument.
        if format_arg_index is None:

            format_arg_index = arg_index

            template = groups[0]

    return template, all_strings, format_arg_index


def get_arguments_code(call_node, source):

    arguments = call_node.child_by_field_name("arguments")

    if arguments is None:
        return ""

    return node_text(arguments, source)


# ============================================================
# 7. Parse printf format specifiers
# ============================================================

# Supports:
# %s, %d, %u, %x, %08x, %llu, %.*s,
# %*.*s, %2$08x, %2$*3$.*4$s, %p, %pI4, %pM, etc.


PRINTF_SPEC_RE = re.compile(
    r"%(?:(?P<position>\d+\$)?"
    r"(?P<flags>[-+#0 'I]*)"
    r"(?P<width>(?:\*(?:\d+\$)?|\d+))?"
    r"(?P<precision>\.(?:\*(?:\d+\$)?|\d+))?"
    r"(?P<length>hh|h|ll|l|z|t|j|L)?"
    r"(?P<conversion>[diuoxXfFeEgGaAcspn]))"
)


def get_printf_string_argument_mapping(
    template,
    format_arg_index
):
    """
    Map each %s placeholder to its corresponding
    C function argument.

    Returns:
        [
            (placeholder_index, argument_index),
            ...
        ]

    Example:

        netdev_info(
            dev,
            "%s %d",
            condition ? "entered" : "left",
            value
        )

        Returns:
            [(0, 2)]
    """

    if format_arg_index is None:
        return []

    mapping = []

    next_arg_index = format_arg_index + 1

    placeholder_index = 0

    for match in PRINTF_SPEC_RE.finditer(template):

        width = match.group("width") or ""

        precision = match.group("precision") or ""

        # Dynamic width consumes an argument.
        if (
            width.startswith("*")
            and not re.fullmatch(r"\*\d+\$", width)
        ):
            next_arg_index += 1

        # Dynamic precision consumes an argument.
        if (
            precision.startswith(".*")
            and not re.fullmatch(r"\.\*\d+\$", precision)
        ):
            next_arg_index += 1

        # Positional argument, e.g. %2$s.
        position = match.group("position")

        if position:

            argument_index = (
                format_arg_index
                + int(position[:-1])
            )

        else:

            argument_index = next_arg_index

            next_arg_index += 1

        if match.group("conversion") == "s":

            mapping.append((
                placeholder_index,
                argument_index
            ))

        # Every conversion corresponds to one normalized
        # placeholder, including %d, %p, etc.
        placeholder_index += 1

    return mapping

def extract_static_string_values(expr_node, source):
    """
    Extract statically known string values.

    Supports:
        "foo"
        ("foo")
        condition ? "foo" : "bar"
        condition ? "foo" : (cond2 ? "bar" : "baz")

    Returns None if the expression cannot be
    safely evaluated as static string alternatives.
    """

    node_type = expr_node.type

    # 1. Direct string literal.
    if node_type in (
        "string_literal",
        "system_lib_string"
    ):
        return [
            decode_c_string_literal(
                node_text(expr_node, source)
            )
        ]

    # 2. Parenthesized expression.
    if node_type == "parenthesized_expression":

        children = [
            n for n in expr_node.named_children
            if n.type != "comment"
        ]

        if len(children) == 1:
            return extract_static_string_values(
                children[0], source
            )

        return None

    # 3. Conditional expression.
    if node_type == "conditional_expression":

        consequence = expr_node.child_by_field_name(
            "consequence"
        )

        alternative = expr_node.child_by_field_name(
            "alternative"
        )

        # Fallback for grammars without field names.
        if consequence is None or alternative is None:

            children = [
                n for n in expr_node.named_children
                if n.type != "comment"
            ]

            if len(children) < 3:
                return None

            consequence = children[1]
            alternative = children[2]

        true_values = extract_static_string_values(
            consequence, source
        )

        false_values = extract_static_string_values(
            alternative, source
        )

        # Both branches must be statically resolvable.
        if true_values is None or false_values is None:
            return None

        return list(dict.fromkeys(
            true_values + false_values
        ))

    # 4. Adjacent concatenated string literals.
    if node_type in (
        "concatenated_string",
        "concatenated_string_literal"
    ):

        children = [
            n for n in expr_node.named_children
            if n.type != "comment"
        ]

        if not children or not all(
            n.type in (
                "string_literal",
                "system_lib_string"
            )
            for n in children
        ):
            return None

        return extract_string_groups(
            expr_node, source
        )

    # 5. Unknown expression.
    return None

def extract_string_placeholder_values(
    call_node,
    source,
    template,
    format_arg_index
):

    args = get_call_argument_nodes(call_node)

    mapping = get_printf_string_argument_mapping(
        template,
        format_arg_index
    )

    results = []

    for placeholder_index, argument_index in mapping:

        if argument_index >= len(args):
            continue

        arg_node = args[argument_index]

        values = extract_static_string_values(
            arg_node,
            source
        )

        if values is None:
            continue

        is_conditional = any(
            n.type == "conditional_expression"
            for n in walk(arg_node)
        )

        # Decode C escape sequences.
        # Preserve leading/trailing spaces and empty strings.
        values = [
            decode_c_escapes_for_regex(v)
            for v in values
        ]

        values = list(dict.fromkeys(values))

        results.append({

            "placeholder_index": placeholder_index,

            "argument_index": argument_index,

            "expression": node_text(
                arg_node,
                source
            ),

            "values": values,

            "kind": (
                "conditional"
                if is_conditional
                else "constant"
            )
        })

    return results


# Kernel-specific %p extensions.
# Keys are sorted by length during parsing, so longer
# extensions such as ISpc are matched before IS.

KERNEL_POINTER_FORMATS = {

    # Network addresses.
    "ISpc": "<SOCKADDR>",
    "ISpx": "<SOCKADDR>",
    "ISp": "<SOCKADDR>",
    "IS": "<SOCKADDR>",

    "I6c": "<IPV6>",
    "I6": "<IPV6>",
    "i6c": "<IPV6>",
    "i6": "<IPV6>",

    "I4": "<IPV4>",
    "i4": "<IPV4>",

    "MR": "<MAC>",
    "mR": "<MAC>",

    "M": "<MAC>",
    "m": "<MAC>",

    # UUID.
    "Ub": "<UUID>",
    "Ul": "<UUID>",
    "U": "<UUID>",

    # Device tree.
    "OFn": "<DT_NODE>",
    "OFf": "<DT_NODE>",
    "OF": "<DT_NODE>",

    # Flags.
    "Gp": "<FLAGS>",
    "Gg": "<FLAGS>",
    "Gv": "<FLAGS>",

    # Strings.
    "ks": "<STR>",
    "us": "<STR>",
    "V": "<STR>",

    # Hexadecimal buffers.
    "hC": "<HEX_BYTES>",
    "hD": "<HEX_BYTES>",
    "hN": "<HEX_BYTES>",
    "h": "<HEX_BYTES>",

    # Bitmaps.
    "bl": "<BITMAP>",
    "b": "<BITMAP>",

    # Other kernel formats.
    "4cc": "<FOURCC>",
    "ad": "<DMA_ADDR>",
    "S": "<SYMBOL>",
    "s": "<SYMBOL>",
    "B": "<SYMBOL>",
    "F": "<SYMBOL>",
    "f": "<SYMBOL>",
    "K": "<PTR>",
    "x": "<PTR>",
    "E": "<ESCAPED>",
    "D": "<DENTRY>",
    "d": "<DENTRY>",
    "R": "<RESOURCE>",
    "C": "<CLOCK>",
    "A": "<ADDRESS>",
    "a": "<ADDRESS>",
}


def parse_kernel_pointer_extension(template, end):

    suffixes = sorted(
        KERNEL_POINTER_FORMATS.keys(),
        key=len,
        reverse=True
    )

    for suffix in suffixes:

        if template.startswith(suffix, end):

            placeholder = KERNEL_POINTER_FORMATS[suffix]

            return placeholder, end + len(suffix)

    return "<PTR>", end


# ============================================================
# 8. Convert printf formats into typed placeholders
# ============================================================

PRINTF_PLACEHOLDERS = {

    "d": "<INT>",
    "i": "<INT>",

    "u": "<UINT>",

    "o": "<OCT>",

    "x": "<HEX>",
    "X": "<HEX>",

    "f": "<FLOAT>",
    "F": "<FLOAT>",
    "e": "<FLOAT>",
    "E": "<FLOAT>",
    "g": "<FLOAT>",
    "G": "<FLOAT>",
    "a": "<FLOAT>",
    "A": "<FLOAT>",

    "c": "<CHAR>",

    "s": "<STR>",

    "p": "<PTR>",

    # %n is not normally used by kernel printk.
    "n": "<VAR>",
}


def normalize_printf_format(template):

    result = []
    i = 0

    while i < len(template):

        # %% means a literal percent sign.
        if template.startswith("%%", i):

            result.append("%")
            i += 2
            continue

        if template[i] == "%":

            match = PRINTF_SPEC_RE.match(template, i)

            if match:

                conversion = match.group("conversion")

                placeholder = PRINTF_PLACEHOLDERS.get(
                    conversion,
                    "<VAR>"
                )

                end = match.end()

                # Special handling for Linux Kernel %p formats.
                if conversion == "p":

                    placeholder, end = (
                        parse_kernel_pointer_extension(
                            template, end
                        )
                    )

                result.append(placeholder)

                i = end
                continue

        # Ordinary literal character.
        result.append(template[i])
        i += 1

    return "".join(result)


# ============================================================
# 9. Normalize log templates
# ============================================================

def has_unescaped_c_escape_suffix(s, char):

    if not s.endswith(char):
        return False

    i = len(s) - 2
    backslash_count = 0

    while i >= 0 and s[i] == "\\":
        backslash_count += 1
        i -= 1

    return backslash_count % 2 == 1


def strip_trailing_c_newline(s):

    while has_unescaped_c_escape_suffix(s, "n"):

        s = s[:-2]

        if has_unescaped_c_escape_suffix(s, "r"):
            s = s[:-2]

    return s


def normalize_log_template(template, is_format=True):

    if not template:
        return ""

    result = template.strip()

    # Do NOT remove leading "%s: ".
    # It is part of the original format string.

    result = strip_trailing_c_newline(result)

    if is_format:
        result = normalize_printf_format(result)

    result = re.sub(r"\s+", " ", result).strip()

    return result


# ============================================================
# 10. C escape sequence decoding
# ============================================================

def decode_c_escapes_for_regex(text):

    result = []
    i = 0

    escape_map = {
        "n": "\n",
        "r": "\r",
        "t": "\t",
        "a": "\a",
        "b": "\b",
        "f": "\f",
        "v": "\v",
        "\\": "\\",
        '"': '"',
        "'": "'",
        "?": "?",
    }

    while i < len(text):

        if text[i] != "\\" or i + 1 >= len(text):

            result.append(text[i])
            i += 1
            continue

        nxt = text[i + 1]

        if nxt in escape_map:

            result.append(escape_map[nxt])
            i += 2

        elif nxt == "x":

            j = i + 2

            while (
                j < len(text)
                and text[j] in "0123456789abcdefABCDEF"
            ):
                j += 1

            if j > i + 2:

                result.append(
                    chr(int(text[i + 2:j], 16))
                )

                i = j

            else:

                result.append("x")
                i += 2

        elif nxt in "01234567":

            j = i + 1

            while (
                j < len(text)
                and j < i + 4
                and text[j] in "01234567"
            ):
                j += 1

            result.append(
                chr(int(text[i + 1:j], 8))
            )

            i = j

        else:

            result.append(nxt)
            i += 2

    return "".join(result)


# ============================================================
# 11. Typed placeholder -> regex
# ============================================================

PLACEHOLDER_REGEX = {

    # Integer.
    "<INT>":
        r"[-+]?\d+",

    "<UINT>":
        r"\d+",

    "<OCT>":
        r"0?[0-7]+",

    "<HEX>":
        r"(?:0[xX])?[0-9a-fA-F]+",

    # Floating point.
    "<FLOAT>":
        r"[-+]?(?:(?:\d+(?:\.\d*)?|\.\d+)"
        r"(?:[eE][-+]?\d+)?|inf|nan)",

    # Character and string.
    "<CHAR>":
        r".",

    "<STR>":
        r".*?",

    # Pointers.
    "<PTR>":
        r"(?:0[xX])?[0-9a-fA-F]+"
        r"|\(null\)|\(____ptrval____\)",

    # IP addresses.
    "<IPV4>":
        r"(?:\d{1,3}\.){3}\d{1,3}",

    "<IPV6>":
        r"[0-9a-fA-F:.]+(?:%[\w.-]+)?",

    # MAC addresses.
    "<MAC>":
        r"(?:[0-9a-fA-F]{2}(?::|-)){5}"
        r"[0-9a-fA-F]{2}|[0-9a-fA-F]{12}",

    # UUID.
    "<UUID>":
        r"[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?"
        r"[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?"
        r"[0-9a-fA-F]{12}",

    # Hexadecimal byte sequences.
    "<HEX_BYTES>":
        r"(?:[0-9a-fA-F]{2}(?:[ :]+)?)+?",

    # Four-character code.
    "<FOURCC>":
        r".{4}",

    # DMA address.
    "<DMA_ADDR>":
        r"(?:0[xX])?[0-9a-fA-F]+",

    # Other kernel-specific values.
    "<SYMBOL>":
        r".+?",

    "<SOCKADDR>":
        r".+?",

    "<DT_NODE>":
        r".+?",

    "<FLAGS>":
        r".+?",

    "<BITMAP>":
        r".+?",

    "<ESCAPED>":
        r".+?",

    "<DENTRY>":
        r".+?",

    "<RESOURCE>":
        r".+?",

    "<CLOCK>":
        r".+?",

    "<ADDRESS>":
        r".+?",

    # Fallback.
    "<VAR>":
        r".*?",
}


PLACEHOLDER_RE = re.compile(
    r"<[A-Z0-9_]+>"
)


def regex_escape_literal(text):

    result = []

    for char in text:

        if char == "\n":
            result.append(r"\n")

        elif char == "\r":
            result.append(r"\r")

        elif char == "\t":
            result.append(r"\t")

        elif ord(char) < 32 or ord(char) == 127:
            result.append(
                r"\x{:02x}".format(ord(char))
            )

        else:
            result.append(re.escape(char))

    return "".join(result)


def build_log_regex(
    normalized_template,
    string_placeholder_values=None
):
    """
    Generate a typed regex with static string constraints.

    Example:

        Template:
            <STR> promiscuous mode

        Dynamic values:
            ["entered", "left"]

        Generated regex:
            (?<!\w)(?P<v0>(?:entered|left))
            \ promiscuous\ mode(?!\w)
    """

    if not normalized_template:
        return ""

    string_placeholder_values = (
        string_placeholder_values or []
    )

    # Map placeholder index to allowed string values.
    dynamic_values = {}

    for item in string_placeholder_values:

        index = int(item["placeholder_index"])

        values = item.get("values", [])

        if values:
            dynamic_values[index] = values

    result = []

    position = 0

    placeholder_index = 0

    for match in PLACEHOLDER_RE.finditer(
        normalized_template
    ):

        literal = normalized_template[
            position:match.start()
        ]

        literal = decode_c_escapes_for_regex(literal)

        result.append(
            regex_escape_literal(literal)
        )

        placeholder = match.group(0)

        allowed_values = dynamic_values.get(
            placeholder_index,
            []
        )

        if placeholder == "<STR>" and allowed_values:

            # Constrain the string to known alternatives.
            placeholder_regex = (
                "(?:"
                + "|".join(
                    re.escape(v)
                    for v in sorted(
                        allowed_values,
                        key=len,
                        reverse=True
                    )
                )
                + ")"
            )

        else:

            placeholder_regex = PLACEHOLDER_REGEX.get(
                placeholder,
                r".*?"
            )

        # Named groups are useful for subsequent ranking.
        result.append(
            f"(?P<v{placeholder_index}>"
            f"{placeholder_regex})"
        )

        placeholder_index += 1

        position = match.end()

    remaining = normalized_template[position:]

    remaining = decode_c_escapes_for_regex(remaining)

    result.append(
        regex_escape_literal(remaining)
    )

    return (
        r"(?<!\w)"
        + "".join(result)
        + r"(?!\w)"
    )

# ============================================================
# 12. Source file traversal
# ============================================================

SOURCE_SUFFIXES = {
    ".c",
    ".h",
    ".inc",
}

SKIP_DIRS = {
    ".git",
    ".cache",
    "__pycache__",
    "node_modules",
    "build",
    "out",
    ".tmp_versions",
}


def iter_source_files(root):

    for current_dir, dirs, files in os.walk(root):

        dirs[:] = [
            d for d in dirs
            if d not in SKIP_DIRS
        ]

        for filename in files:

            if Path(filename).suffix in SOURCE_SUFFIXES:

                yield Path(current_dir) / filename


# ============================================================
# 13. Main collection method
# ============================================================

def collect_kernel_logs(kernel_root, output_csv):

    root = Path(kernel_root).resolve()

    if not root.is_dir():
        raise ValueError(
            f"Invalid kernel root: {root}"
        )

    language = Language(
        tree_sitter_c.language()
    )

    try:
        parser = Parser(language)

    except TypeError:
        parser = Parser()
        parser.set_language(language)

    fields = [
        "id",
        "file",
        "line",
        "call_line",
        "statement_start_line",
        "end_line",
        "function",
        "method",
        "severity",
        "template_kind",
        "log_template",
        "normalized_template",

        # New fields
        "format_arg_index",
        "string_literals",
        "string_placeholder_values",
        "regex_pattern",

        "statement",
        "match_rule",
    ]

    total_files = 0
    total_logs = 0
    parse_errors = 0
    syntax_error_files = 0

    output_path = Path(output_csv).resolve()

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        output_path,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as csv_file:

        writer = csv.DictWriter(
            csv_file,
            fieldnames=fields
        )

        writer.writeheader()

        for source_file in iter_source_files(root):

            try:

                source = source_file.read_bytes()

                if b"\x00" in source:
                    continue

                tree = parser.parse(source)

            except Exception as exc:

                parse_errors += 1

                print(
                    f"[WARN] Failed to parse "
                    f"{source_file}: {exc}"
                )

                continue

            total_files += 1

            if tree.root_node.has_error:
                syntax_error_files += 1

            relative_path = source_file.relative_to(
                root
            ).as_posix()

            for node in walk(tree.root_node):

                if node.type != "call_expression":
                    continue

                # ----------------------------------------
                # 1. Identify logging method.
                # ----------------------------------------

                method = get_callee_name(
                    node, source
                )

                if not method:
                    continue

                match_rule = classify_logging_method(
                    method
                )

                if match_rule is None:
                    continue

                # ----------------------------------------
                # 2. Extract complete statement.
                # ----------------------------------------

                statement, stmt_start, stmt_end = (
                    get_complete_statement(
                        node, source
                    )
                )

                call_line = node.start_point.row + 1

                function = get_enclosing_function(
                    node, source
                )

                # ----------------------------------------
                # 3. Extract strings.
                # ----------------------------------------

                log_template, string_literals, format_arg_index = (
                    extract_call_strings(node, source)
                )

                string_placeholder_values = (
                    extract_string_placeholder_values(
                        node,
                        source,
                        log_template,
                        format_arg_index
                    )
                )

                arguments_code = get_arguments_code(
                    node, source
                )

                # ----------------------------------------
                # 4. Classify severity.
                # ----------------------------------------

                severity = classify_severity(
                    method,
                    arguments_code
                )

                # ----------------------------------------
                # 5. Determine template type.
                # ----------------------------------------

                if not log_template:
                    template_kind = "none"

                elif method.lower().startswith(
                    "print_hex_dump"
                ):

                    template_kind = "prefix"

                else:

                    template_kind = "format"

                # ----------------------------------------
                # 6. Normalize template.
                # ----------------------------------------

                normalized_template = normalize_log_template(
                    log_template,
                    is_format=(
                        template_kind == "format"
                    )
                )
                

                regex_pattern = build_log_regex(
                    normalized_template,
                    string_placeholder_values
                )

                # Remove placeholders and inspect fixed text.
                fixed_text = PLACEHOLDER_RE.sub(
                    "",
                    normalized_template
                )

                has_fixed_letter = any(
                    c.isalpha() for c in fixed_text
                )

                has_dynamic_letter = any(
                    any(
                        c.isalpha()
                        for c in value
                    )
                    for item in string_placeholder_values
                    for value in item["values"]
                )

                if not (has_fixed_letter or has_dynamic_letter):
                    continue

                # ----------------------------------------
                # 7. Write CSV.
                # ----------------------------------------

                writer.writerow({

                    "id": total_logs,

                    "file": relative_path,

                    "line": call_line,

                    "call_line": call_line,

                    "statement_start_line": stmt_start,

                    "end_line": stmt_end,

                    "function": function,

                    "method": method,

                    "severity": severity,

                    "template_kind": template_kind,

                    "log_template": log_template,

                    "normalized_template": normalized_template,

                    # New fields
                    "format_arg_index": format_arg_index,

                    "string_literals": json.dumps(
                        string_literals,
                        ensure_ascii=False
                    ),

                    "string_placeholder_values": json.dumps(
                        string_placeholder_values,
                        ensure_ascii=False
                    ),

                    "regex_pattern": regex_pattern,

                    "statement": statement,

                    "match_rule": match_rule,
                })

                total_logs += 1

    print("=" * 65)
    print(f"Kernel root          : {root}")
    print(f"Files parsed         : {total_files}")
    print(f"Log records          : {total_logs}")
    print(f"Syntax error files   : {syntax_error_files}")
    print(f"Parse exceptions     : {parse_errors}")
    print(f"Output CSV           : {output_path}")
    print("=" * 65)

    return total_logs


# ============================================================
# 15. Command line entry
# ============================================================

if __name__ == "__main__":

    arg_parser = argparse.ArgumentParser(
        description=(
            "Collect and normalize Linux kernel "
            "logging statements"
        )
    )

    # Support both positional and --kernel_root arguments.
    arg_parser.add_argument(
        "kernel_root_pos",
        nargs="?",
        help="Path to Linux kernel source tree"
    )

    arg_parser.add_argument(
        "--kernel_root",
        dest="kernel_root_opt",
        help="Path to Linux kernel source tree"
    )

    arg_parser.add_argument(
        "-o",
        "--output",
        default="kernel_logging_calls.csv",
        help="Output CSV path"
    )


    args = arg_parser.parse_args()


    kernel_root = (
        args.kernel_root_opt
        or args.kernel_root_pos
    )

    if not kernel_root:
        arg_parser.error(
            "Please specify --kernel_root"
        )

    start_time = time.time()

    collect_kernel_logs(
        kernel_root,
        args.output
    )

    end_time = time.time()

    print(
        f"Time cost: "
        f"{(end_time - start_time) / 60:.2f} minutes"
    )


