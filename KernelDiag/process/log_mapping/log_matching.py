
import csv
import re
import os
import sys
import math
import json
import argparse
import time
import multiprocessing as mp
from itertools import islice
from collections import Counter, defaultdict


# ============================================================
# 0. CSV configuration
# ============================================================

max_field_size = sys.maxsize

while True:
    try:
        csv.field_size_limit(max_field_size)
        break
    except OverflowError:
        max_field_size //= 10


# ============================================================
# 1. Typed placeholder regex
# ============================================================

PLACEHOLDER_REGEX = {
    "<INT>": r"[-+]?\d+",
    "<UINT>": r"\d+",
    "<OCT>": r"0?[0-7]+",
    "<HEX>": r"(?:0[xX])?[0-9a-fA-F]+",

    "<FLOAT>": (
        r"[-+]?(?:(?:\d+(?:\.\d*)?|\.\d+)"
        r"(?:[eE][-+]?\d+)?|inf|nan)"
    ),

    "<CHAR>": r"[^\r\n]",
    "<STR>": r"[^\r\n]*?",

    "<PTR>": (
        r"(?:0[xX])?[0-9a-fA-F]+"
        r"|\(null\)|\(____ptrval____\)"
    ),

    "<IPV4>": (
        r"(?:(?:25[0-5]|2[0-4]\d|"
        r"1?\d?\d)\.){3}"
        r"(?:25[0-5]|2[0-4]\d|1?\d?\d)"
    ),

    "<IPV6>": r"[0-9a-fA-F:.]+(?:%[\w.-]+)?",

    "<MAC>": (
        r"(?:[0-9a-fA-F]{2}(?::|-)){5}"
        r"[0-9a-fA-F]{2}|[0-9a-fA-F]{12}"
    ),

    "<UUID>": (
        r"[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?"
        r"[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?"
        r"[0-9a-fA-F]{12}"
    ),

    "<HEX_BYTES>": (
        r"(?:[0-9a-fA-F]{2}(?:[ :]+)?)+?"
    ),

    "<FOURCC>": r"[^\r\n]{4}",
    "<DMA_ADDR>": r"(?:0[xX])?[0-9a-fA-F]+",

    "<SYMBOL>": r"[A-Za-z0-9_.$+-]+",
    "<SOCKADDR>": r"[^\r\n]+?",
    "<DT_NODE>": r"[^\r\n]+?",
    "<FLAGS>": r"[^\r\n]+?",
    "<BITMAP>": r"[^\r\n]+?",
    "<ESCAPED>": r"[^\r\n]+?",
    "<DENTRY>": r"[^\r\n]+?",
    "<RESOURCE>": r"[^\r\n]+?",
    "<CLOCK>": r"[^\r\n]+?",
    "<ADDRESS>": r"[^\r\n]+?",

    "<VAR>": r"[^\r\n]*?",
}

PLACEHOLDER_RE = re.compile(r"<[A-Z0-9_]+>")

TOKEN_RE = re.compile(r"[A-Za-z0-9_]{2,}")


# ============================================================
# 2. Ranking configuration
# ============================================================

TYPE_SPECIFICITY = {
    "<INT>": 1.5,
    "<UINT>": 1.5,
    "<OCT>": 1.5,
    "<HEX>": 1.8,
    "<FLOAT>": 1.5,
    "<CHAR>": 1.0,
    "<STR>": 0.2,
    "<PTR>": 1.5,
    "<IPV4>": 3.5,
    "<IPV6>": 3.0,
    "<MAC>": 3.5,
    "<UUID>": 3.5,
    "<HEX_BYTES>": 2.0,
    "<FOURCC>": 2.5,
    "<DMA_ADDR>": 1.8,
    "<SYMBOL>": 1.0,
    "<SOCKADDR>": 0.5,
    "<DT_NODE>": 0.5,
    "<FLAGS>": 0.5,
    "<BITMAP>": 0.5,
    "<ESCAPED>": 0.5,
    "<DENTRY>": 0.5,
    "<RESOURCE>": 0.5,
    "<CLOCK>": 0.5,
    "<ADDRESS>": 0.5,
    "<VAR>": 0.0,
}

CAPTURE_PENALTY = {
    "<STR>": 1.0,
    "<VAR>": 1.3,
    "<SYMBOL>": 0.4,
    "<SOCKADDR>": 0.5,
    "<DT_NODE>": 0.5,
    "<FLAGS>": 0.5,
    "<BITMAP>": 0.5,
    "<ESCAPED>": 0.5,
    "<DENTRY>": 0.5,
    "<RESOURCE>": 0.5,
    "<CLOCK>": 0.5,
    "<ADDRESS>": 0.5,
}


# ============================================================
# 3. C escape decoding
# ============================================================

def decode_c_escapes(text):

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
                result.append(chr(int(text[i + 2:j], 16)))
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

            result.append(chr(int(text[i + 1:j], 8)))
            i = j

        else:
            result.append(nxt)
            i += 2

    return "".join(result)


# ============================================================
# 4. Extract template features
# ============================================================

def extract_template_features(template):

    raw_parts = PLACEHOLDER_RE.split(template)

    literal_texts = [
        decode_c_escapes(part)
        for part in raw_parts
        if part.strip()
    ]

    tokens = set()

    for part in literal_texts:
        tokens.update(
            token.lower()
            for token in TOKEN_RE.findall(part)
        )

    literal_chars = sum(
        not char.isspace()
        for part in literal_texts
        for char in part
    )

    literal_segments = len(literal_texts)

    placeholders = PLACEHOLDER_RE.findall(template)

    return {
        "tokens": tokens,
        "literal_texts": literal_texts,
        "literal_chars": literal_chars,
        "literal_segments": literal_segments,
        "placeholders": placeholders,
    }

def parse_string_placeholder_values(raw):
    """
    Parse string_placeholder_values from CSV JSON field.
    """

    if not raw:
        return []

    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []

    if not isinstance(data, list):
        return []

    results = []

    for item in data:

        if not isinstance(item, dict):
            continue

        try:
            placeholder_index = int(
                item.get("placeholder_index")
            )
        except (TypeError, ValueError):
            continue

        values = item.get("values", [])

        if not isinstance(values, list):
            values = []

        values = list(dict.fromkeys(
            str(v) for v in values
            if v is not None
        ))

        results.append({
            **item,
            "placeholder_index": placeholder_index,
            "values": values
        })

    return results


def build_capture_types(template, pattern):
    """
    Recover placeholder types from normalized_template.

    regex_pattern generated by the collector uses:
        (?P<v0>...)
        (?P<v1>...)

    Map them back to their placeholder types.
    """

    capture_types = []

    placeholders = PLACEHOLDER_RE.findall(template)

    for index, placeholder in enumerate(placeholders):

        group_name = f"v{index}"

        if group_name not in pattern.groupindex:
            continue

        capture_types.append({
            "group": group_name,
            "type": placeholder
        })

    return capture_types

    
# ============================================================
# 5. Compile typed template
# ============================================================

def compile_typed_template(
    template,
    string_placeholder_values=None
):
    """
    Compile normalized template.

    Supports static string constraints for <STR>.

    Example:

        Template:
            <STR> promiscuous mode

        Values:
            ["entered", "left"]

        Regex:
            (?P<v0>(?:entered|left)) promiscuous mode
    """

    string_placeholder_values = (
        string_placeholder_values or []
    )

    # Map placeholder index -> static values.
    dynamic_values = {}

    for item in string_placeholder_values:

        index = item["placeholder_index"]
        values = item.get("values", [])

        if values:
            dynamic_values[index] = values

    result = []
    capture_types = []

    position = 0

    for match in PLACEHOLDER_RE.finditer(template):

        literal = decode_c_escapes(
            template[position:match.start()]
        )

        result.append(re.escape(literal))

        placeholder = match.group(0)

        placeholder_index = len(capture_types)

        # ----------------------------------------
        # Dynamic string constraint.
        # ----------------------------------------

        allowed_values = dynamic_values.get(
            placeholder_index,
            []
        )

        if placeholder == "<STR>" and allowed_values:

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
                r"[^\r\n]*?"
            )

        group_name = f"v{placeholder_index}"

        result.append(
            f"(?P<{group_name}>(?:{placeholder_regex}))"
        )

        capture_types.append({
            "group": group_name,
            "type": placeholder
        })

        position = match.end()

    remaining = decode_c_escapes(
        template[position:]
    )

    result.append(re.escape(remaining))

    regex = (
        r"(?<!\w)"
        + "".join(result)
        + r"(?!\w)"
    )

    return re.compile(regex), capture_types

# ============================================================
# 6. Calculate IDF
# ============================================================

def calculate_idf(groups):

    # Count unique normalized templates.
    unique_templates = {}

    for item in groups:

        unique_templates.setdefault(
            item["template"],
            item["tokens"]
        )

    total = max(len(unique_templates), 1)

    document_frequency = Counter()

    for tokens in unique_templates.values():

        for token in tokens:
            document_frequency[token] += 1

    idf = {}

    for token, df in document_frequency.items():

        idf[token] = (
            math.log((total + 1) / (df + 1)) + 1
        )

    return idf, document_frequency


# ============================================================
# 7. Build inverted anchor index
# ============================================================

def build_inverted_index(groups, document_frequency):

    index = defaultdict(list)
    fallback = []

    for idx, item in enumerate(groups):

        tokens = item["tokens"]

        if not tokens:
            fallback.append(idx)
            continue

        # One rarest token per template.
        anchor = min(
            tokens,
            key=lambda token: (
                document_frequency[token],
                token
            )
        )

        index[anchor].append(idx)

        item["anchor"] = anchor

    return dict(index), fallback


# ============================================================
# 8. Extract log substrings for anchor lookup
# ============================================================

def extract_anchor_substrings(line, max_anchor_length):
    """
    Generate all substrings of length >= 2 from
    alphanumeric log tokens.

    This is important when fixed text is adjacent
    to a placeholder.

    Example:
        Template: device<INT>
        Log:      device123

    The anchor "device" must still be discoverable.
    """

    anchors = set()

    if max_anchor_length < 2:
        return anchors

    for word in TOKEN_RE.findall(line.lower()):

        word_length = len(word)

        for start in range(word_length - 1):

            max_end = min(
                word_length,
                start + max_anchor_length
            )

            for end in range(start + 2, max_end + 1):

                anchors.add(word[start:end])

    return anchors


# ============================================================
# 9. Candidate retrieval
# ============================================================

def retrieve_candidates(
    line,
    groups,
    inverted_index,
    fallback,
    max_anchor_length
):

    line_lower = line.lower()

    # Generate query anchors.
    query_anchors = extract_anchor_substrings(
        line,
        max_anchor_length
    )

    # Retrieve candidates from the index.
    candidate_set = set(fallback)

    for anchor in query_anchors:

        posting = inverted_index.get(anchor)

        if posting:
            candidate_set.update(posting)

    # Verify every fixed literal segment.
    candidates = []

    for idx in candidate_set:

        item = groups[idx]

        if all(
            literal.lower() in line_lower
            for literal in item["literal_texts"]
        ):

            candidates.append(idx)

    return candidates


# ============================================================
# 10. Calculate ranking score
# ============================================================


def calculate_match_score(item, match, idf):

    tokens = item["tokens"]
    placeholders = item["placeholders"]

    # ----------------------------------------
    # 1. IDF score.
    # ----------------------------------------

    idf_score = sum(
        idf.get(token, 1.0)
        for token in tokens
    )

    # ----------------------------------------
    # 2. Typed placeholder specificity.
    # ----------------------------------------

    type_specificity = sum(
        TYPE_SPECIFICITY.get(p, 0.0)
        for p in placeholders
    )

    # ----------------------------------------
    # 3. Dynamic string constraints.
    # ----------------------------------------

    constraints = {}

    for constraint in item.get(
        "string_placeholder_values", []
    ):

        index = constraint["placeholder_index"]

        values = set(
            constraint.get("values", [])
        )

        if values:
            constraints[index] = values

    # ----------------------------------------
    # 4. Capture values and wildcard penalty.
    # ----------------------------------------

    capture_chars = 0
    wildcard_penalty = 0.0
    captured_values = {}

    constraint_count = 0
    constraint_specificity = 0.0

    for index, capture in enumerate(
        item["capture_types"]
    ):

        group = capture["group"]
        placeholder = capture["type"]

        value = match.group(group) or ""

        length = len(value)
        capture_chars += length

        captured_values[group] = {
            "type": placeholder,
            "value": value,
        }

        weight = CAPTURE_PENALTY.get(
            placeholder, 0.05
        )

        # ------------------------------------
        # Constrained placeholders are NOT
        # generic wildcards.
        # ------------------------------------

        allowed_values = constraints.get(index)

        if allowed_values and value in allowed_values:

            constraint_count += 1

            constraint_specificity += (
                1.0 / math.log2(
                    len(allowed_values) + 1
                )
            )

            # Reduce wildcard penalty for
            # statically constrained values.
            weight *= 0.25

        wildcard_penalty += (
            weight * math.log1p(length)
        )

    # ----------------------------------------
    # 5. Literal density.
    # ----------------------------------------

    literal_chars = item["literal_chars"]

    density = literal_chars / (
        literal_chars + capture_chars + 1
    )

    # ----------------------------------------
    # 6. Match coverage.
    # ----------------------------------------

    original_log = match.string
    matched_text = match.group(0)

    total_chars = sum(
        not char.isspace()
        for char in original_log
    )

    matched_chars = sum(
        not char.isspace()
        for char in matched_text
    )

    match_coverage = (
        matched_chars / max(total_chars, 1)
    )

    # ----------------------------------------
    # 7. Additional ranking bonuses.
    # ----------------------------------------

    coverage_bonus = 30.0 * match_coverage

    constraint_bonus = (
        3.0 * constraint_specificity
    )

    # ----------------------------------------
    # 8. Original score + new bonuses.
    # ----------------------------------------

    base_score = (
        4.0 * idf_score
        + 0.35 * literal_chars
        + 1.5 * item["literal_segments"]
        + 1.5 * type_specificity
        + 3.0 * density
        - 2.0 * wildcard_penalty
    )

    score = (
        base_score
        + coverage_bonus
        + constraint_bonus
    )

    return {

        "score": score,

        "base_score": base_score,

        "idf_score": idf_score,

        "token_count": len(tokens),

        "literal_chars": literal_chars,

        "literal_segments": item["literal_segments"],

        "type_specificity": type_specificity,

        "wildcard_penalty": wildcard_penalty,

        "density": density,

        "capture_chars": capture_chars,

        "captured_values": captured_values,

        "constraint_count": constraint_count,

        "constraint_specificity": constraint_specificity,

        "constraint_bonus": constraint_bonus,

        "match_coverage": match_coverage,

        "coverage_bonus": coverage_bonus,

        "matched_text": matched_text,

        "match_start": match.start(),

        "match_end": match.end(),
    }


# ============================================================
# 11. Match candidates
# ============================================================

def match_candidate_indices(indices, line, groups, idf):

    results = []

    for idx in indices:

        item = groups[idx]

        match = item["pattern"].search(line)

        if match is None:
            continue

        score_info = calculate_match_score(
            item,
            match,
            idf
        )

        first_source = item["sources"][0]

        results.append({

            "id": first_source.get("id", ""),

            "ids": [
                source.get("id", "")
                for source in item["sources"]
            ],

            "method": item["method"],

            "severity": item["severity"],

            "template": item["template"],

            "regex_pattern": item["regex_pattern"],

            "string_placeholder_values": (
                item["string_placeholder_values"]
            ),

            "statement": first_source.get("statement", ""),

            "file": first_source.get("file", ""),

            "source_line": first_source.get("line", ""),

            "function": first_source.get("function", ""),

            "source_count": len(item["sources"]),

            "sources": item["sources"],

            **score_info,
        })

    return results


# ============================================================
# 12. Ranking
# ============================================================

def rank_results(results, top_k=10):

    results.sort(
        key=lambda x: (
            x["score"],
            x["match_coverage"],
            x["constraint_specificity"],
            x["idf_score"],
            x["literal_chars"],
            x["type_specificity"],
            -x["wildcard_penalty"],
        ),
        reverse=True
    )

    return results[:top_k]

# ============================================================
# 13. Multiprocessing workers
# ============================================================

_WORKER_GROUPS = None
_WORKER_INDEX = None
_WORKER_FALLBACK = None
_WORKER_IDF = None
_WORKER_MAX_ANCHOR_LENGTH = 0


def init_worker(
    groups,
    inverted_index,
    fallback,
    idf,
    max_anchor_length
):

    global _WORKER_GROUPS
    global _WORKER_INDEX
    global _WORKER_FALLBACK
    global _WORKER_IDF
    global _WORKER_MAX_ANCHOR_LENGTH

    _WORKER_GROUPS = groups
    _WORKER_INDEX = inverted_index
    _WORKER_FALLBACK = fallback
    _WORKER_IDF = idf
    _WORKER_MAX_ANCHOR_LENGTH = max_anchor_length


def worker_match_candidate_chunk(task):

    line, indices = task

    return match_candidate_indices(
        indices,
        line,
        _WORKER_GROUPS,
        _WORKER_IDF
    )


def worker_match_line(task):

    line_number, line, top_k = task

    candidates = retrieve_candidates(
        line,
        _WORKER_GROUPS,
        _WORKER_INDEX,
        _WORKER_FALLBACK,
        _WORKER_MAX_ANCHOR_LENGTH
    )

    results = match_candidate_indices(
        candidates,
        line,
        _WORKER_GROUPS,
        _WORKER_IDF
    )

    results = rank_results(
        results,
        top_k
    )

    return (
        line_number,
        line,
        len(candidates),
        results
    )


# ============================================================
# 14. Kernel Log Matcher
# ============================================================

class KernelLogMatcher:

    def __init__(
        self,
        csv_file,
        workers=8,
        chunk_size=2000,
        parallel_threshold=5000
    ):

        self.csv_file = csv_file

        self.workers = max(1, workers)

        self.chunk_size = chunk_size

        self.parallel_threshold = parallel_threshold

        self.pool = None

        start_time = time.time()

        print("[1/4] Loading templates...")

        self.groups = self.load_templates(csv_file)

        print(
            f"      Unique templates: {len(self.groups)}"
        )

        print("[2/4] Calculating IDF...")

        self.idf, self.document_frequency = (
            calculate_idf(self.groups)
        )

        print("[3/4] Building inverted index...")

        self.inverted_index, self.fallback = (
            build_inverted_index(
                self.groups,
                self.document_frequency
            )
        )

        self.max_anchor_length = max(
            (len(anchor) for anchor in self.inverted_index),
            default=2
        )

        print("[4/4] Initialization completed.")

        print(
            f"      Index anchors: {len(self.inverted_index)}"
        )

        print(
            f"      Fallback templates: {len(self.fallback)}"
        )

        print(
            f"      Initialization time: "
            f"{time.time() - start_time:.2f}s"
        )

    # --------------------------------------------------------
    # Load CSV and merge identical candidates
    # --------------------------------------------------------

    def load_templates(self, csv_file):

        groups = {}

        invalid = 0
        missing_capture_groups = 0
        fallback_count = 0

        with open(
            csv_file,
            encoding="utf-8-sig",
            newline=""
        ) as f:

            reader = csv.DictReader(f)

            for row in reader:

                # ----------------------------------------
                # 1. Read normalized template.
                # ----------------------------------------

                template = (
                    row.get("normalized_template") or ""
                ).strip()

                if not template:
                    continue

                method = row.get("method", "")

                severity = row.get(
                    "severity", "UNKNOWN"
                )

                # ----------------------------------------
                # 2. Read dynamic string constraints.
                # ----------------------------------------

                string_placeholder_values = (
                    parse_string_placeholder_values(
                        row.get("string_placeholder_values")
                    )
                )

                # ----------------------------------------
                # 3. Read pre-generated regex.
                # ----------------------------------------

                regex_text = (
                    row.get("regex_pattern") or ""
                ).strip()

                try:

                    if regex_text:

                        # Preferred:
                        # Directly use regex generated by collector.
                        pattern = re.compile(regex_text)

                    else:

                        # Fallback:
                        # Reconstruct regex using normalized template
                        # and dynamic string constraints.

                        pattern, _ = compile_typed_template(
                            template,
                            string_placeholder_values
                        )

                        fallback_count += 1

                    # Recover capture types.
                    capture_types = build_capture_types(
                        template,
                        pattern
                    )

                except re.error as exc:

                    invalid += 1

                    if invalid <= 10:
                        print(
                            f"[WARN] Invalid regex: "
                            f"method={method}, "
                            f"template={template}, "
                            f"error={exc}"
                        )

                    continue

                # ----------------------------------------
                # 4. Validate named capture groups.
                # ----------------------------------------

                expected_count = len(
                    PLACEHOLDER_RE.findall(template)
                )

                if len(capture_types) != expected_count:
                    missing_capture_groups += 1

                # ----------------------------------------
                # 5. Read source information.
                # ----------------------------------------

                source = {

                    "id": row.get("id", ""),

                    "file": row.get("file", ""),

                    "line": (
                        row.get("line")
                        or row.get("call_line", "")
                    ),

                    "statement_start_line": row.get(
                        "statement_start_line", ""
                    ),

                    "end_line": row.get("end_line", ""),

                    "function": row.get("function", ""),

                    "statement": row.get("statement", ""),

                    "format_arg_index": row.get(
                        "format_arg_index", ""
                    ),

                    "string_placeholder_values": (
                        string_placeholder_values
                    ),
                }

                # ----------------------------------------
                # 6. Merge identical matching patterns.
                # ----------------------------------------

                # Important:
                # Different dynamic string constraints must
                # NOT be merged into the same template group.

                key = (
                    method,
                    severity,
                    template,
                    pattern.pattern
                )

                if key in groups:

                    groups[key]["sources"].append(source)

                    continue

                # ----------------------------------------
                # 7. Extract template features.
                # ----------------------------------------

                features = extract_template_features(
                    template
                )

                groups[key] = {

                    "method": method,

                    "severity": severity,

                    "template": template,

                    "regex_pattern": pattern.pattern,

                    "pattern": pattern,

                    "capture_types": capture_types,

                    "string_placeholder_values": (
                        string_placeholder_values
                    ),

                    "sources": [source],

                    **features,
                }

        print(
            f"      Invalid templates skipped: {invalid}"
        )

        print(
            f"      Regex fallback templates: {fallback_count}"
        )

        print(
            f"      Missing capture groups: {missing_capture_groups}"
        )

        return list(groups.values())


    # --------------------------------------------------------
    # Start persistent process pool
    # --------------------------------------------------------

    def start_pool(self):

        if self.pool is not None:
            return

        if self.workers <= 1:
            return

        print(
            f"[Multiprocessing] Starting "
            f"{self.workers} workers..."
        )

        # Linux: fork + copy-on-write.
        ctx = mp.get_context("fork")

        self.pool = ctx.Pool(
            processes=self.workers,

            initializer=init_worker,

            initargs=(
                self.groups,
                self.inverted_index,
                self.fallback,
                self.idf,
                self.max_anchor_length,
            )
        )

    # --------------------------------------------------------
    # Candidate retrieval
    # --------------------------------------------------------

    def get_candidates(self, line):

        return retrieve_candidates(
            line,
            self.groups,
            self.inverted_index,
            self.fallback,
            self.max_anchor_length
        )

    # --------------------------------------------------------
    # Match one log
    # --------------------------------------------------------

    def match(
        self,
        line,
        top_k=10,
        verbose=True
    ):

        start_time = time.time()

        # 1. Inverted index retrieval.
        candidates = self.get_candidates(line)

        candidate_count = len(candidates)

        # 2. Regex matching.
        if (
            self.workers > 1
            and candidate_count >= self.parallel_threshold
        ):

            self.start_pool()

            tasks = (
                (
                    line,
                    candidates[i:i + self.chunk_size]
                )
                for i in range(
                    0,
                    candidate_count,
                    self.chunk_size
                )
            )

            partial_results = self.pool.imap_unordered(
                worker_match_candidate_chunk,
                tasks,
                chunksize=1
            )

            results = []

            for part in partial_results:
                results.extend(part)

        else:

            # Usually faster after index filtering.
            results = match_candidate_indices(
                candidates,
                line,
                self.groups,
                self.idf
            )

        # 3. Ranking.
        results = rank_results(results, top_k)

        elapsed = time.time() - start_time

        if verbose:

            self.print_results(
                line,
                results,
                candidate_count,
                elapsed
            )

        return results

    # --------------------------------------------------------
    # Match multiple log lines in parallel
    # --------------------------------------------------------

    def iter_match_many(
        self,
        lines,
        top_k=10,
        chunksize=4
    ):

        if self.workers <= 1:

            for line_number, raw_line in enumerate(
                lines, 1
            ):

                line = raw_line.rstrip("\r\n")

                candidates = self.get_candidates(line)

                results = match_candidate_indices(
                    candidates,
                    line,
                    self.groups,
                    self.idf
                )

                results = rank_results(
                    results,
                    top_k
                )

                yield (
                    line_number,
                    line,
                    len(candidates),
                    results
                )

            return

        self.start_pool()

        tasks = (
            (
                line_number,
                raw_line.rstrip("\r\n"),
                top_k
            )
            for line_number, raw_line in enumerate(
                lines, 1
            )
        )

        # Each worker processes a separate log line.
        # imap preserves input order.
        for result in self.pool.imap(
            worker_match_line,
            tasks,
            chunksize=chunksize
        ):

            yield result

    # --------------------------------------------------------
    # Print results
    # --------------------------------------------------------

    @staticmethod
    def print_results(
        line,
        results,
        candidate_count,
        elapsed
    ):

        print("\n" + "=" * 90)

        print("Input Log:")
        print(line)

        print("-" * 90)

        print(
            f"Candidate templates: {candidate_count}"
        )

        print(
            f"Matched templates: {len(results)}"
        )

        print(
            f"Matching time: {elapsed:.4f}s"
        )

        for rank, item in enumerate(results, 1):

            print("\n" + "-" * 70)

            print(f"Rank: {rank}")

            print(f"ID: {item['id']}")

            print(f"Score: {item['score']:.3f}")

            print(f"Method: {item['method']}")

            print(f"Severity: {item['severity']}")

            print(f"Template: {item['template']}")

            print(f"Statement: {item['statement']}")

            print(f"Sources: {item['source_count']}")

            print(
                f"Source: "
                f"{item['file']}:{item['source_line']}"
            )

            print(f"Function: {item['function']}")

            print(f"IDF: {item['idf_score']:.3f}")

            print(
                f"Literal chars: {item['literal_chars']}"
            )

            print(
                f"Type specificity: "
                f"{item['type_specificity']:.3f}"
            )

            print(
                f"Wildcard penalty: "
                f"{item['wildcard_penalty']:.3f}"
            )

            print(f"Matched text: {item['matched_text']}")

            print(
                f"Captured values: "
                f"{item['captured_values']}"
            )

            if item["source_count"] > 1:

                print("Additional source locations:")

                for source in item["sources"][1:6]:

                    print(
                        f"  {source['file']}:"
                        f"{source['line']} "
                        f"({source['function']})"
                    )

        print("\n" + "=" * 90)

    # --------------------------------------------------------
    # Close pool
    # --------------------------------------------------------

    def close(self):

        if self.pool is not None:

            self.pool.close()
            self.pool.join()

            self.pool = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()


# ============================================================
# 15. Main
# ============================================================

if __name__ == "__main__":

    arg_parser = argparse.ArgumentParser(
        description="Kernel Log Template Matching"
    )

    arg_parser.add_argument(
        "--csv",
        required=True
    )

    arg_parser.add_argument(
        "--log",
        default=None
    )

    arg_parser.add_argument(
        "--log-file",
        default=None
    )

    arg_parser.add_argument(
        "--top-k",
        type=int,
        default=10
    )

    arg_parser.add_argument(
        "--workers",
        type=int,
        default=min(8, os.cpu_count() or 1)
    )

    arg_parser.add_argument(
        "--chunk-size",
        type=int,
        default=2000
    )

    arg_parser.add_argument(
        "--parallel-threshold",
        type=int,
        default=5000
    )

    arg_parser.add_argument(
        "--output",
        default=None
    )

    args = arg_parser.parse_args()

    with KernelLogMatcher(
        csv_file=args.csv,
        workers=args.workers,
        chunk_size=args.chunk_size,
        parallel_threshold=args.parallel_threshold
    ) as matcher:

        # ----------------------------------------
        # Single log mode
        # ----------------------------------------

        if args.log is not None:

            matcher.match(
                args.log,
                top_k=args.top_k
            )

        # ----------------------------------------
        # Multiple log mode
        # ----------------------------------------

        elif args.log_file is not None:

            output_file = None

            if args.output:

                output_file = open(
                    args.output,
                    "w",
                    encoding="utf-8"
                )

            try:

                with open(
                    args.log_file,
                    encoding="utf-8",
                    errors="replace"
                ) as log_file:

                    start_time = time.time()

                    total_lines = 0
                    matched_lines = 0

                    for (
                        line_number,
                        line,
                        candidate_count,
                        results
                    ) in matcher.iter_match_many(
                        log_file,
                        top_k=args.top_k,
                        chunksize=4
                    ):

                        total_lines += 1

                        if results:
                            matched_lines += 1

                        if output_file is not None:

                            record = {
                                "line_number": line_number,
                                "log": line,
                                "candidate_count": candidate_count,
                                "results": results,
                            }

                            output_file.write(
                                json.dumps(
                                    record,
                                    ensure_ascii=False
                                ) + "\n"
                            )

                        elif results:

                            print(
                                f"\n[Log line {line_number}] "
                                f"{line}"
                            )

                            for rank, item in enumerate(
                                results, 1
                            ):

                                print(
                                    f"  Rank {rank}: "
                                    f"{item['method']} "
                                    f"[{item['severity']}] "
                                    f"Score={item['score']:.2f} "
                                    f"ID={item['id']} "
                                    f"({item['file']}:"
                                    f"{item['source_line']})"
                                )

                    elapsed = time.time() - start_time

                    print("\n" + "=" * 70)

                    print(f"Total log lines: {total_lines}")

                    print(f"Matched log lines: {matched_lines}")

                    print(
                        f"Unmatched log lines: "
                        f"{total_lines - matched_lines}"
                    )

                    print(
                        f"Matching time: {elapsed:.2f}s"
                    )

                    if total_lines:

                        print(
                            f"Throughput: "
                            f"{total_lines / max(elapsed, 1e-9):.2f} "
                            f"logs/s"
                        )

                    if output_file is not None:
                        print(f"Output: {args.output}")

                    print("=" * 70)

            finally:

                if output_file is not None:
                    output_file.close()

        else:

            arg_parser.error(
                "Please specify --log or --log-file"
            )
