#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# Copyright 2026 Stephen Lavelle. Prepared for the standalone edition 2026-12-20.
"""Import the included Distributed Proofreaders transcription, without OCR.

The sequential DP text retains article boundaries that the dictionary-shell
releases sometimes broke. Its explicit [=a]/[)a] marks are decoded, never inferred.
Original files and text remain alongside the searchable derivations.
"""
from __future__ import annotations

from bisect import bisect_right
from collections import Counter, defaultdict
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unicodedata

from reader_markup import lookup_key, structure, utf16

DP_LAYOUT = re.compile(r"^/\*\n(.*?)^\*/(?=\n|$)", re.M | re.S)
DP_LAYOUT_ROW = re.compile(r"(?:(?P<alternative>or)\s+)?<b>(?P<name>.*?)</b>(?P<label>.*?)\}(?P<text>.*)")
DP_DITTO = re.compile(r"^(----(?: ----)*)(.*)$")
DP_WORD_PART = r"(?:[^\W\d_][\u0300-\u036f]*)+"
DP_MARKED_BREAK = re.compile(
    rf"(?P<left>{DP_WORD_PART})-\*(?P<close></[a-z]+>)?[ \t]*\n\s*"
    rf"(?P<open><[a-z]+>)?\*(?P<right>{DP_WORD_PART})")
DP_HYPHENATED_BREAKS = {
    ("good", "will"), ("deeply", "seated"), ("senate", "house"),
    ("landscape", "painting"), ("fish", "nets"), ("honey", "combs"),
}
DP_SINGLE_BREAK = re.compile(
    rf"(?P<left>{DP_WORD_PART})(?P<close></[a-z]+>)?-\*"
    rf"(?P<open><[a-z]+>)?(?P<right>{DP_WORD_PART})")
# A single asterisk records an unresolved hyphen. Close forms attested
# without spaces or hyphens elsewhere in this edition. Keep the hyphen where
# the edition has conflicting spellings or gives no independent example.
DP_SINGLE_CLOSED = {
    "candle-stick", "counter-balance", "country-man", "ever-green", "faint-hearted", "father-land",
    "foot-steps", "fore-boding", "fore-fathers", "fore-going", "fore-head", "fore-thought",
    "frame-work", "free-hold", "freed-man", "freed-men", "friend-ship", "grand-father", "horse-back",
    "horse-man", "house-hold", "husband-man", "in-felix", "jury-man", "jury-men", "life-time",
    "mad-man", "mad-men", "mid-night", "mid-summer", "mid-way", "mile-stone", "multi-lateral",
    "off-spring", "one-self", "out-strip", "over-bearing", "over-come", "over-flowed", "over-grown",
    "over-much", "over-power", "over-powering", "over-shot", "over-weening", "post-meridianum",
    "praise-worthy", "re-mould", "re-unite", "sack-cloth", "school-men", "ship-wreck", "side-ways",
    "some-thing", "spend-thrift", "straight-forward", "sub-divisions", "sun-burnt", "tea-pot",
    "through-out", "tip-toe", "top-most", "un-lock", "un-sew", "under-takings", "unwar-like",
    "war-like", "watch-word", "water-course", "what-ever",
}
DP_SINGLE_OPEN = {"corn-crops", "free-woman", "nudius-tertius", "senatus-consulto"}

# The nearest fully printed entry can intervene inside one compound family.
# These exceptions use the surrounding printed family and its DP entry order.
DP_COMPOUND_FAMILIES = {
    "roundhead": "round", "snake's-head iris": "snake", "stiffly": "stiff",
    "sugared": "sugar", "talebearer": "tale", "therein": "there", "thimbleful": "thimble",
    "timepiece": "time", "toothless": "tooth", "turnkey": "turn",
    "undergrowth": "under", "undermine": "under", "underpin": "under",
    "waterfall": "water", "waterman": "water", "woodland": "wood",
}
DP_INVERTED_SUFFIXES = {"be", "be in", "become", "make", "to be", "to make", "to put to"}
DP_JOINED_FAMILIES = {"undervalue": "under", "somewhile": "some"}
DP_DITTO_VARIANTS = {"scarcely", "scottish", "sorely"}

DP_PHRASE_PARTS = {
    "about", "across", "after", "again", "against", "ahead", "along", "among", "apart", "around", "aside",
    "asunder", "at", "away", "back", "before", "behind", "beneath", "between", "by", "down", "for",
    "forth", "forward", "forwards", "from", "in", "into", "near", "of", "off", "on", "open", "out",
    "over", "past", "round", "through", "to", "toward", "towards", "under", "up", "upon", "wide",
}

# The printer also shares words in compound and inverted headings. The
# surrounding definition distinguishes these from standalone synonyms.
DP_LOOKUP_ELLIPSES = {
    ("attention, deserving of", "attracting"): "attracting attention",
    ("behalf of", "in"): "in behalf of",
    ("behalf of", "on"): "on behalf of",
    ("brick-clay", "earth"): "brick-earth",
    ("coal-mine", "pit"): "coal-pit",
    ("coal-vessel", "barge"): "coal-barge",
    ("forward", "forwards"): "forwards",
    ("gaming-board", "table"): "gaming-table",
    ("gold-bringing", "producing"): "gold-producing",
    ("gold-thread", "wire"): "gold-wire",
    ("hair-oil", "ointment"): "hair-ointment",
    ("half done", "finished"): "half finished",
    ("hand, on the one", "the other"): "on the other hand",
    ("illustrious", "to be"): "to be illustrious",
    ("put apart", "p. aside"): "put aside",
    ("put apart", "p. asunder"): "put asunder",
    ("road, to make", "pave"): "pave a road",
    ("rose, wild", "dog"): "dog-rose",
    ("scorpion-grass", "wort"): "scorpion-wort",
    ("sea-mouse", "rat"): "sea-rat",
    ("stretch", "forth"): "stretch forth",
    ("sugar-house", "manufactory"): "sugar-manufactory",
    ("take again", "or back"): "take back",
    ("vine-branch", "shoot"): "vine-shoot",
    ("vine-fretter", "grub"): "vine-grub",
    ("vine-grower", "planter"): "vine-planter",
    ("virgin-earth", "soil"): "virgin-soil",
}

# Some headings use more dashes than their dictionary headword or put the
# verb after the noun. The Harper facsimile and the entry wording resolve them.
DP_REVIEWED_HEADINGS = {
    ("smith-hall-dp:00811", "---- ----, to be"): ("amazed, to be", 30),
    ("smith-hall-dp:21406", "---- give"): ("rise, give", 693),
    ("smith-hall-dp:21830", "---- bread"): ("Saint John's bread", 706),
    ("smith-hall-dp:27667:brace:5038", "---- ---- ---- over"): ("to gain a victory over", 919),
}

DP_REVIEWED_TEXT = {
    "smith-hall-dp:08143": ("of the earth. e.,", "of the earth, e.,", 242),
    "smith-hall-dp:08897": ("εὐχαριοτία", "εὐχαριστία", 267),
    "smith-hall-dp:16515": ("faiendum", "faciendum", 487),
    "smith-hall-dp:17015": ("notuiae", "notulae", 503),
    "smith-hall-dp:19979": ("com-*\nposition", "composition", 597),
    "smith-hall-dp:21215": ("de-*\n*beas", "debeas", 684),
    "smith-hall-dp:21560": ("2 rŏtābĭlis:", "2. rŏtābĭlis:", 697),
    "smith-hall-dp:22420": ("(Gr. αἰσχυνοένη:", "(Gr. αἰσχυνομένη):", 724),
}

DP_REVIEWED_HEADING_TAILS = {
    "smith-hall-dp:21558": (" in sheep's feet", 697),
}

DP_REVIEWED_SPLITS = {
    "smith-hall-dp:08129": ("<f>earnestness</f>:", 241),
    "smith-hall-dp:10191": ("<f>foreboding</f> (<i>subs.</i>):", 315),
    "smith-hall-dp:10212": ("<f>foreman</f>:", 315),
    "smith-hall-dp:15209": ("<b>love-poem</b>:", 453),
}

DP_REVIEWED_TYPOGRAPHY = {
    "smith-hall-dp:07754": ("<f>Phr</f>..", "<g>Phr.</g>.", 230),
}

DP_REVIEWED_REFERENCE_SPELLINGS = {
    # Both irregular readings are visible on the paper page. The link target
    # uses the dictionary's actual heading and the display keeps the print.
    "smith-hall-dp:09248": ("REMARKA LE", "remarkable"),
    "smith-hall-dp:22745": ("TO OIMT", "omit"),
}
DP_REFERENCE_CUE = re.compile(r"(?<!\w)(?:v\.|cf\.|see(?: also)?[.:]?)\s*$", re.I)
DP_REFERENCE_LITERAL = re.compile(r"[A-Z][A-Z'’ -]*[A-Z]")
DP_REFERENCE_SENSE = re.compile(r"^\s+[IVX]+\.[,)]")
DP_PRINTED_PART_OF_SPEECH = re.compile(r"\(\s*(v|subs|adj|adv|prep|interj|conj|pron)\.\s*\)\s*$")


DP_TYPE = {"b": "bold", "i": "emphasis", "f": "smallcaps", "sc": "smallcaps", "g": "spaced"}


class Text(HTMLParser):
    """Visible source text only; CSS and scripting are not article prose."""
    def __init__(self, *, typography=False):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0
        self.typography = typography
        self.visible_length = 0
        self.open_marks: list[tuple[str, int]] = []
        self.marks: list[tuple[str, int, int]] = []
        self.emphasis_interruptions: list[tuple[int, int]] = []

    def append(self, value):
        self.parts.append(value)
        self.visible_length += len(value)

    def handle_starttag(self, tag, attrs):
        if tag in {"style", "script"}:
            self.skip += 1
        if self.skip:
            return
        if tag in {"br", "div", "p", "sense", "def", "deftext", "ar", "entryfree"}:
            self.append("\n")
        if self.typography and tag in DP_TYPE:
            self.open_marks.append((tag, self.visible_length))
        marker = dict(attrs).get("marker")
        if marker:
            self.append(marker + " ")

    def handle_endtag(self, tag):
        if tag in {"style", "script"}:
            self.skip = max(0, self.skip - 1)
        elif not self.skip and tag in {"div", "p", "sense", "def", "deftext", "ar", "entryfree"}:
            self.append("\n")
        elif not self.skip and self.typography and tag in DP_TYPE:
            for index in range(len(self.open_marks) - 1, -1, -1):
                opened, start = self.open_marks[index]
                if opened == tag:
                    self.marks.append((tag, start, self.visible_length))
                    if tag == "f" and any(parent == "i" for parent, _ in self.open_marks[:index]):
                        self.emphasis_interruptions.append((start, self.visible_length))
                    del self.open_marks[index]
                    break

    def handle_data(self, data):
        if not self.skip:
            self.append(data)

    @staticmethod
    def normalize(raw):
        lines = [re.sub(r"[\t \r\f]+", " ", line).strip() for line in raw.split("\n")]
        return unicodedata.normalize("NFC", "\n".join(line for line in lines if line))

    def value(self):
        return self.normalize("".join(self.parts))

    def styled_ranges(self, raw):
        # Lowercase f inside italic prose changes back to upright type. The
        # same tag outside italics has other uses in this transcription.
        upright = sorted((start, end) for start, end in self.emphasis_interruptions
                         if any(letter.islower() for letter in raw[start:end]))
        for tag, start, end in self.marks:
            if tag == "i":
                cursor = start
                for opening, closing in upright:
                    if start <= opening < closing <= end:
                        if cursor < opening:
                            yield tag, cursor, opening
                        cursor = max(cursor, closing)
                start = cursor
            if start < end:
                yield tag, start, end

    def reading(self):
        raw = "".join(self.parts)
        value = self.normalize(raw)
        encoded = value.encode("utf-16-le")
        marks = []
        seen = set()
        for tag, start, end in self.styled_ranges(raw):
            piece = raw[start:end]
            # The transcript reuses f for several changes of type. Its
            # uppercase targets are small capitals; lowercase uses vary.
            if not piece.strip() or tag == "f" and not piece.isupper():
                continue
            # The normalized prefix locates the visible end even when a tag
            # crosses a line break or follows a run of spaces.
            end = start + len(piece.rstrip())
            fragment = self.normalize(piece).encode("utf-16-le")
            limit = utf16(self.normalize(raw[:end]))
            offset = limit - len(fragment) // 2
            if not fragment or offset < 0 or encoded[2 * offset:2 * limit] != fragment:
                continue
            mark = DP_TYPE[tag], offset, limit
            if mark not in seen:
                marks.append({"kind": mark[0], "start": offset, "end": limit})
                seen.add(mark)
        return value, sorted(marks, key=lambda mark: (mark["start"], -mark["end"]))


def plain(markup: str) -> str:
    parser = Text()
    parser.feed(markup)
    return parser.value()


def join_dp_breaks(markup: str) -> str:
    def reunite(match):
        # Paired asterisks mark a continued word in the DP transcription.
        # Carry the surrounding style across the break when the tags agree.
        closing, opening = match["close"] or "", match["open"] or ""
        if closing.replace("/", "") != opening:
            return match[0]
        left, right = match["left"], match["right"]
        hyphen = "-" if (left.casefold(), right.casefold()) in DP_HYPHENATED_BREAKS else ""
        return left + hyphen + right

    def resolve_single(match):
        left, right = match["left"], match["right"]
        word = unicodedata.normalize("NFD", f"{left}-{right}".casefold())
        word = "".join(letter for letter in word if not unicodedata.combining(letter))
        separator = "-"
        if word in DP_SINGLE_CLOSED:
            separator = ""
        elif word in DP_SINGLE_OPEN:
            separator = " "
        return left + (match["close"] or "") + separator + (match["open"] or "") + right

    return DP_SINGLE_BREAK.sub(resolve_single, DP_MARKED_BREAK.sub(reunite, markup))


def dp_reading(markup: str):
    parser = Text(typography=True)
    parser.feed(join_dp_breaks(markup))
    return parser.reading()


def dp_text_correction(text, inline, before, after, record_id):
    if text.count(before) != 1:
        raise ValueError(f"Reviewed Smith–Hall text no longer matches {record_id}")
    at = utf16(text.split(before, 1)[0])
    end = at + utf16(before)
    shift = utf16(after) - utf16(before)
    retained = []
    for mark in inline:
        start, stop = mark["start"], mark["end"]
        if at < start < end or at < stop < end:
            continue
        retained.append({**mark, "start": start + (shift if start >= end else 0),
                         "end": stop + (shift if stop >= end else 0)})
    return text.replace(before, after, 1), retained


def remove_comments(text: str) -> tuple[str, list[str]]:
    """DP editorial comments may themselves contain bracketed mark macros."""
    parts: list[str] = []
    comments: list[str] = []
    # These two source notes are visibly closed with ')' instead of ']'. Keep
    # the correction narrowly bound to the exact DP transcription fragments;
    # otherwise the generic unclosed-comment safeguard would retain the rest
    # of the article in plainText. The untouched spelling remains in sourceText.
    malformed = {
        "[**unclear i": "unclear i [malformed source comment: missing ']' before source ')']",
        "[**hard to read but prev page is better":
            "hard to read but prev page is better [malformed source comment: missing ']' before source ')']",
    }
    pos = 0
    while (start := text.find("[**", pos)) >= 0:
        parts.append(text[pos:start])
        known = next(((fragment, note) for fragment, note in malformed.items()
                      if text.startswith(fragment + ")", start)), None)
        if known:
            fragment, note = known
            comments.append(note)
            pos = start + len(fragment)
            continue
        depth, end = 1, start + 3
        while end < len(text) and depth:
            if text[end] == "[":
                depth += 1
            elif text[end] == "]":
                depth -= 1
            end += 1
        if depth:
            # A damaged comment must not silently consume the remaining article.
            parts.append(text[start:])
            comments.append("Unclosed DP editorial comment")
            return "".join(parts), comments
        comments.append(text[start + 3:end - 1])
        pos = end
    parts.append(text[pos:])
    return "".join(parts), comments


def decode_quantity_macros(text: str) -> str:
    marks = {"=": "\u0304", ")": "\u0306", "~": "\u0303"}
    return unicodedata.normalize("NFC", re.sub(r"\[([=)~])([A-Za-z])\]", lambda m: m[2] + marks[m[1]], text))


def cleaned_dp(text: str):
    text, comments = remove_comments(text)
    text = re.sub(r"^-----File:.*$", "", text, flags=re.M)
    text = re.sub(r"^\s*(?:/\*|\*/|/#|#/|\[Blank Page\])\s*$", "", text, flags=re.M)
    return decode_quantity_macros(text), comments


def dp_heading_names(markup: str) -> list[str]:
    return [" ".join(plain(cleaned_dp(name)[0]).split())
            for name in re.findall(r"<b>(.*?)</b>", markup, re.S)]


def dp_brace_rows(layout: str) -> list[re.Match[str]]:
    """The DP /* … */ wrapper represents a printed table or shared brace."""
    cleaned, _ = remove_comments(layout)
    rows = []
    for line in cleaned.splitlines():
        if line.strip():
            match = DP_LAYOUT_ROW.fullmatch(line.strip())
            if not match:
                return []
            rows.append(match)
    return rows if len(rows) > 1 else []


def dp_ditto_heading(heading: str, previous: str) -> tuple[str, str]:
    match = DP_DITTO.fullmatch(heading)
    if not match or not previous:
        return heading, ""
    repeated, suffix = match.groups()
    base = previous.partition(",")[0]
    words = re.split(r"[ -]+", base)
    if not suffix:
        return base, "whole preceding headword"
    if repeated != "----":
        if repeated.count("----") != len(words):
            return heading, ""
        return base + suffix, "preceding headword matches the number of ditto marks"
    if not re.fullmatch(r"[^\W\d_]+(?:['’][^\W\d_]+)*", words[0]):
        return heading, ""
    if base in DP_JOINED_FAMILIES:
        return DP_JOINED_FAMILIES[base] + suffix.strip(), "compound family in source order"
    local_family = DP_COMPOUND_FAMILIES.get(base)
    stem = local_family or words[0]
    if suffix.strip() in DP_INVERTED_SUFFIXES or suffix.startswith(" -to "):
        return f"{stem}, {suffix.strip().removeprefix('-')}", "inverted phrase in source order"
    # Phrasal entries retain the first component of their local print family.
    # E.g. 'bear away; ---- down; ---- off' means 'bear off'.
    basis = "compound family in source order" if local_family else "preceding headword family"
    return stem + re.sub(r"^\s*-", "-", suffix), basis


def dp_lookup_alternatives(aliases: list[str], reconstructed: list[str], primary: str) -> list[str]:
    alternatives = list(aliases)
    for heading in reconstructed:
        base, comma, modifier = heading.partition(", ")
        if comma and modifier in DP_DITTO_VARIANTS:
            alternatives.append(modifier)
        elif comma and re.fullmatch(r"[\w’' -]+", modifier):
            reordered = modifier + ("" if modifier.endswith("-") else " ") + base
            alternatives.append(reordered)
            if reordered.startswith("to "):
                alternatives.append(reordered[3:])
    return list(dict.fromkeys(alias for alias in alternatives if alias != primary and not alias.startswith("----")))


def dp_direct_aliases(header: str, names: list[str]) -> list[str]:
    """Index coordinated headwords; a bold fragment inside a note can be partial."""
    anchors = list(re.finditer(r"<b>(.*?)</b>", header, re.S))
    aliases = []
    for index, (previous, current) in enumerate(zip(anchors, anchors[1:]), 1):
        gap = plain(cleaned_dp(header[previous.end():current.start()])[0])
        alias = names[index]
        if alias and not alias.startswith("-") and re.fullmatch(r"[,;=\s]*(?:or\b)?[,;\s]*", gap):
            primary = names[0]
            if reading := DP_LOOKUP_ELLIPSES.get((primary, alias)):
                aliases.append(reading)
                continue
            base, comma, modifier = primary.partition(", ")
            first, _, particle = base.partition(" ")
            if comma and modifier.split()[0] in {"to", "be", "make"}:
                aliases.append(f"{alias} {base}")
            elif particle and particle.split()[0] in DP_PHRASE_PARTS and alias.split()[0] in DP_PHRASE_PARTS:
                aliases.append(f"{first} {alias}")
            elif alias.split()[0] not in DP_PHRASE_PARTS or " " in alias:
                aliases.append(alias)
    return aliases


def dp_group_markup(rows, headings: list[str], remainder: str) -> str:
    """Read a single print brace as one group without discarding either column."""
    labels, right = [], []
    for row, heading in zip(rows, headings, strict=True):
        labels.append(f"<b>{escape(heading)}</b>" + decode_quantity_macros(row["label"]).rstrip(" ,:\t"))
        right.append(row["text"].lstrip(" {\t"))
    payload = " ".join(part for part in right if part)
    title = "; ".join(labels)
    if payload.startswith("(<i>"):
        return f"{title} {payload}\n{remainder}"
    return f"{title}: {payload}\n{remainder}"


def dp_scan_url(page: int) -> str:
    # The 1871 Harper scan has 19 preliminary images before numbered pages.
    return f"https://archive.org/download/copiouscriticale00smit/page/n{page + 19}.jpg"


def index_dp_references(records):
    owners = defaultdict(set)
    roles = {}
    for record in records:
        identity = record["id"]
        for name in (record["headword"], *record.get("lookupHeadwords", [])):
            owners[lookup_key(name)].add(identity)
        if role := DP_PRINTED_PART_OF_SPEECH.search(record["plainText"].split(":", 1)[0]):
            roles[identity] = role[1]

    for record in records:
        identity = record["id"]
        inline = record.get("structuredContent", {}).get("inline", [])
        text = record["plainText"].encode("utf-16-le")
        checked = DP_REVIEWED_REFERENCE_SPELLINGS.get(identity)
        checked_found = False
        references = []
        for mark in inline:
            if mark["kind"] != "smallcaps":
                continue
            start, end = mark["start"] * 2, mark["end"] * 2
            literal = " ".join(text[start:end].decode("utf-16-le").split())
            if not DP_REFERENCE_LITERAL.fullmatch(literal):
                continue
            if checked and literal == checked[0]:
                query = checked[1]
                matches = owners[lookup_key(query)]
                if checked_found or len(matches) != 1:
                    raise ValueError(f"Reviewed Smith–Hall reference no longer matches {identity}")
                checked_found = True
                destination = next(iter(matches))
            else:
                cue = DP_REFERENCE_CUE.search(text[:start].decode("utf-16-le")[-65:])
                if not cue:
                    continue
                query = literal.lower()
                matches = owners.get(lookup_key(query))
                if not matches and literal.startswith("TO "):
                    query = query.removeprefix("to ")
                    matches = owners.get(lookup_key(query))
                if not matches:
                    continue
                verb = literal.startswith("TO ") and len(matches) > 1 and all(target in roles for target in matches)
                if verb:
                    verbs = [target for target in matches if roles[target] == "v"]
                    if len(verbs) != 1:
                        continue
                    destination = verbs[0]
                elif len(matches) == 1 and (cue[0].lower().startswith("see") or
                                            DP_REFERENCE_SENSE.match(text[end:].decode("utf-16-le")[:26])):
                    destination = next(iter(matches))
                else:
                    continue
            if destination != identity:
                references.append({**mark, "kind": "reference", "target": query, "mode": "english", "lang": "en",
                                   "targetIdentity": f"composition:smith-hall-1871-dp:{destination}"})
        if checked and not checked_found:
            raise ValueError(f"Reviewed Smith–Hall reference text no longer matches {identity}")
        inline.extend(references)


def dp_records(text: str) -> list[dict]:
    markers = list(re.finditer(r"^-----File: (\S+?)-+\s*$", text, re.M))
    marker_offsets = [m.start() for m in markers]
    supplement = text.index("INDEX OF PROPER NAMES.")
    # Entries are bold paragraphs. Adjacent bold lines belong to one combined
    # heading (often a brace joining two synonyms), not two empty articles.
    starts = list(re.finditer(r"(?m)(?<=\n\n)<b>(?=[^\n]*</b>)", text[:supplement]))
    records = []
    previous_explicit = ""
    previous_explicit_id = ""
    for index, start in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else text.rfind("THE END.", start.start(), supplement)
        if end < start.start():
            end = supplement
        begin = start.start()
        parent = f"smith-hall-dp:{index + 1:05d}"
        splits = {m.start(): m for m in DP_LAYOUT.finditer(text, begin, end) if dp_brace_rows(m[1])}
        boundaries = list(splits)
        reviewed_split = None
        if review := DP_REVIEWED_SPLITS.get(parent):
            anchor, printed_page = review
            if text.count(anchor, begin, end) != 1:
                raise ValueError(f"Reviewed Smith–Hall boundary no longer matches {parent}")
            reviewed_split = text.index(anchor, begin, end)
            boundaries.append(reviewed_split)
        positions = [begin, *sorted(boundaries), end]
        for lo, hi in zip(positions, positions[1:]):
            raw = text[lo:hi].strip()
            layout = splits.get(lo)
            kind = "brace" if layout else "entry"
            ident = parent if lo == begin else f"{parent}:{kind}:{lo - begin}"
            # A suffix ID anchored to the source offset preserves existing IDs
            # and the identity of this group if another split is added later.
            # Some reviewed print headings were filed under a different DP tag.
            # Keep the archival source slice and recover its typography for reading.
            reading_raw = re.sub(r"^<f>([^<>]+)</f>", r"<b>\1</b>", raw) if lo == reviewed_split else raw
            typography_review = DP_REVIEWED_TYPOGRAPHY.get(ident)
            if typography_review:
                before_type, after_type, _ = typography_review
                if reading_raw.count(before_type) != 1:
                    raise ValueError(f"Reviewed Smith–Hall typography no longer matches {ident}")
                reading_raw = reading_raw.replace(before_type, after_type)
            header = layout[1] if layout else reading_raw.split("\n\n", 1)[0]
            printed_names = dp_heading_names(header)
            if not printed_names:
                raise ValueError(f"DP entry {ident} has no closed heading")
            markup, comments = cleaned_dp(reading_raw)
            quality = {"status": "transcribed-unverified", "quantityAuthority": False,
                       "editorialCommentCount": len(comments)}
            if comments:
                quality["editorialComments"] = comments
            first_page = max(0, bisect_right(marker_offsets, lo) - 1)
            locator = {"sourceId": "smith-hall-1871-dp", "file": "sh_F2_latest.txt",
                       "characterStart": lo, "characterEnd": hi,
                       "sourceImages": [markers[first_page][1], *[m[1] for m in markers[first_page + 1:] if m.start() < hi]]}
            if typography_review:
                page = typography_review[2]
                locator["reviewPrintedPage"] = page
                locator["reviewImage"] = dp_scan_url(page)
            if records:
                locator["previousRecordId"] = records[-1]["id"]
            names, recoveries = [], []
            brace_rows = dp_brace_rows(layout[1]) if layout else []
            for number, printed_name in enumerate(printed_names):
                if printed_name.startswith("----"):
                    quality["dittoHeading"] = True
                    reading, basis = dp_ditto_heading(printed_name, previous_explicit)
                    if reviewed := DP_REVIEWED_HEADINGS.get((ident, printed_name)):
                        reading, page = reviewed
                        basis = "checked against printed page"
                        locator["reviewPrintedPage"] = page
                        locator["reviewImage"] = dp_scan_url(page)
                    if basis:
                        recoveries.append({"printed": printed_name, "reading": reading, "basis": basis,
                                           "fromRecordId": previous_explicit_id})
                    else:
                        quality.setdefault("flags", ["unresolved-ditto-heading"])
                else:
                    reading = printed_name
                    if brace_rows and brace_rows[number]["alternative"] and names and recoveries:
                        reading = names[0].split()[0] + " " + printed_name
                    if not names:
                        previous_explicit, previous_explicit_id = reading, ident
                names.append(reading)
            if recoveries:
                quality["headingRecovery"] = recoveries
            if layout:
                rest, _ = cleaned_dp(text[layout.end():hi])
                body, inline = dp_reading(dp_group_markup(brace_rows, names, rest))
                locator["splitFromRecordId"] = parent
                quality["boundaryRecovery"] = "DP brace layout"
            else:
                headings = iter(zip(printed_names, names))

                def replace_heading(match):
                    printed_name, reading = next(headings)
                    return match[0] if printed_name == reading else f"<b>{escape(reading)}</b>"

                body, inline = dp_reading(re.sub(r"<b>(.*?)</b>", replace_heading, markup, count=len(names), flags=re.S))
                if repair := DP_REVIEWED_HEADING_TAILS.get(ident):
                    tail, page = repair
                    if not body.startswith(names[0] + tail):
                        raise ValueError(f"Reviewed Smith–Hall heading no longer matches {ident}")
                    names[0] += tail
                    recoveries[0].update(reading=names[0], basis="checked against printed page")
                    locator["reviewPrintedPage"] = page
                    locator["reviewImage"] = dp_scan_url(page)
                if lo == reviewed_split:
                    locator["splitFromRecordId"] = parent
                    locator["reviewPrintedPage"] = printed_page
                    locator["reviewImage"] = dp_scan_url(printed_page)
                    quality["boundaryRecovery"] = "checked against printed page"
            if repair := DP_REVIEWED_TEXT.get(ident):
                old, new, page = repair
                if join_dp_breaks(old) == new:
                    if plain(markup).count(old) != 1:
                        raise ValueError(f"Reviewed Smith–Hall break no longer matches {ident}")
                else:
                    body, inline = dp_text_correction(body, inline, old, new, ident)
                quality["textCorrection"] = {"printedPage": page, "before": old, "after": new}
                locator["reviewPrintedPage"] = page
                locator["reviewImage"] = dp_scan_url(page)
            entry = {"id": ident, "headword": names[0], "aliases": names[1:],
                     "plainText": body, "sourceText": raw, "sourceLocator": locator, "quality": quality}
            if inline:
                entry["structuredContent"] = structure([], inline)
            recovered = [r["reading"] for r in recoveries]
            aliases = names[1:] if layout else [*dp_direct_aliases(header, names), *recovered]
            if alternatives := dp_lookup_alternatives(aliases, recovered, names[0]):
                entry["lookupHeadwords"] = alternatives
            records.append(entry)
    # The separately formatted proper-name supplement is a sequence of italic
    # heading paragraphs; preserve all of it as additional searchable records.
    tail = text[supplement:]
    proper = list(re.finditer(r"(?m)(?<=\n\n)<i>(?=[^\n]*</i>)", tail))
    for index, start in enumerate(proper):
        end = proper[index + 1].start() if index + 1 < len(proper) else tail.rfind("THE END.")
        if end < start.start():
            end = len(tail)
        raw = tail[start.start():end].strip()
        markup, comments = cleaned_dp(raw)
        heading = re.match(r"<i>(.*?)</i>", markup, re.S)
        if not heading:
            raise ValueError("Proper-name heading did not survive markup cleanup")
        absolute_start, absolute_end = supplement + start.start(), supplement + end
        first_page = max(0, bisect_right(marker_offsets, absolute_start) - 1)
        pages = [markers[first_page][1]] + [m[1] for m in markers[first_page + 1:] if m.start() < absolute_end]
        body, inline = dp_reading(markup)
        records.append({"id": f"smith-hall-dp-name:{index + 1:05d}",
                        "headword": plain(heading[1]), "aliases": [], "plainText": body,
                        "sourceText": raw,
                        "structuredContent": structure([], inline),
                        "sourceLocator": {"sourceId": "smith-hall-1871-dp", "file": "sh_F2_latest.txt",
                                          "characterStart": absolute_start, "characterEnd": absolute_end,
                                          "sourceImages": pages, "section": "proper-names"},
                        "quality": {"status": "transcribed-unverified", "quantityAuthority": False,
                                    "editorialCommentCount": len(comments), "editorialComments": comments}})
    index_dp_references(records)
    return records


def self_test():
    assert decode_quantity_macros("r[)e]l[=i]nquo [=n] [~i]") == "rĕlīnquo n̄ ĩ"
    assert remove_comments("a[** [=i] poss. ï]b") == ("ab", [" [=i] poss. ï"])
    malformed_fixture = "ὕλη[**hard to read but prev page is better): following prose [**P1: unclear]"
    cleaned, notes = remove_comments(malformed_fixture)
    assert cleaned == "ὕλη): following prose "
    assert notes == [
        "hard to read but prev page is better [malformed source comment: missing ']' before source ')']",
        "P1: unclear",
    ]
    assert plain('<style>not prose</style><sense marker="II.">text<br/>next</sense>') == "II. text\nnext"
    text, marks = dp_reading(' 𐌰 <b>word</b>:\n\n<i> a\n  lengthy   example </i>, <i>unclosed')
    assert text == '𐌰 word:\na\nlengthy example , unclosed'
    encoded = text.encode('utf-16-le')
    assert [(mark['kind'], encoded[2 * mark['start']:2 * mark['end']].decode('utf-16-le')) for mark in marks] == [
        ('bold', 'word'), ('emphasis', 'a\nlengthy example'),
    ]
    projected, adjusted = dp_text_correction(text, marks, 'word', 'words', 'fixture')
    assert projected == '𐌰 words:\na\nlengthy example , unclosed'
    assert adjusted[1]['start'] == marks[1]['start'] + 1
    joined, marks = dp_reading("<i>en-*</i>\n\n<i>*dure</i> good-*\n*will; *coined word")
    assert joined == "endure good-will; *coined word"
    assert marks == [{"kind": "emphasis", "start": 0, "end": 6}]
    joined, marks = dp_reading("<i>house-*hold</i>, nudius-*tertius, cow-*dung, *vice-*cancellarius")
    assert joined == "household, nudius tertius, cow-dung, *vice-cancellarius"
    assert marks == [{"kind": "emphasis", "start": 0, "end": 9}]
    assert dp_reading("in-*<i>felix</i> (<i>Pro</i>-*nuntiare)") == (
        "infelix (Pro-nuntiare)",
        [{"kind": "emphasis", "start": 2, "end": 7}, {"kind": "emphasis", "start": 9, "end": 12}],
    )
    text, marks = dp_reading("<sc>Note.</sc> v. <f><sc>LEAVE</sc></f>. <g>Phr</g>.: <i><f>or</f> take it</i>.")
    assert text == "Note. v. LEAVE. Phr.: or take it."
    assert [(mark['kind'], text[mark['start']:mark['end']]) for mark in marks] == [
        ('smallcaps', 'Note.'), ('smallcaps', 'LEAVE'), ('spaced', 'Phr'), ('emphasis', 'take it'),
    ]
    text, marks = dp_reading("v. <f>TO\nLEAVE</f>; see <f>ABSENCE</f>. <f>HOME</f>.")
    derived = [
        {"id": "fixture", "headword": "departure", "plainText": text, "structuredContent": structure([], marks)},
        {"id": "verb", "headword": "leave", "plainText": "leave (v.): abire."},
        {"id": "noun", "headword": "leave", "plainText": "leave (subs.): licentia."},
        {"id": "absence", "headword": "absence", "plainText": "absence: absentia."},
        {"id": "home", "headword": "home", "plainText": "home: domus."},
    ]
    index_dp_references(derived)
    assert [(text[mark["start"]:mark["end"]], mark["target"], mark["targetIdentity"]) for mark in marks
            if mark["kind"] == "reference"] == [
        ("TO\nLEAVE", "leave", "composition:smith-hall-1871-dp:verb"),
        ("ABSENCE", "absence", "composition:smith-hall-1871-dp:absence"),
    ]
    fixture = (
        "\n-----File: c0001l.png-----\n\n<b>cat</b>: f[=e]les.\n\n<b>---- ---- out</b>: phrase.\n\n"
        "<b>bear away</b>: asporto.\n\n<b>---- down</b>: dejicio.\n\n<b>---- off</b>: aufero.\n"
        "\n/*\n<b>bearer</b>   } portitor;\n<b>bearing</b> } gestatio.\n*/\n\n"
        "<b>keen</b>, <b>eager</b>: cupidus.\n\n<b>test heading</b> (see <b>fragment</b>): probatio.\n\n"
        "THE END.\nINDEX OF PROPER NAMES.\n\n<i>Roma</i>, Roma.\n\nTHE END.\n"
    )
    records = dp_records(fixture)
    assert len(records) == 9
    assert records[0]["plainText"] == "cat: fēles."
    assert records[1]["aliases"] == []
    assert records[1]["quality"]["flags"] == ["unresolved-ditto-heading"]
    assert [entry["headword"] for entry in records[3:6]] == ["bear down", "bear off", "bearer"]
    assert records[4]["id"] == "smith-hall-dp:00005"
    assert records[5]["id"].startswith("smith-hall-dp:00005:brace:")
    assert records[5]["plainText"] == "bearer; bearing: portitor; gestatio."
    assert records[5]["lookupHeadwords"] == ["bearing"]
    assert [(mark["start"], mark["end"]) for mark in records[5]["structuredContent"]["inline"]] == [(0, 6), (8, 15)]
    assert records[6]["id"] == "smith-hall-dp:00006"
    assert records[6]["lookupHeadwords"] == ["eager"]
    assert "lookupHeadwords" not in records[7]
    assert records[8]["headword"] == "Roma"
    assert dp_direct_aliases("<b>---- about</b>, or <b>along</b>:", ["drag about", "along"]) == ["drag along"]
    assert dp_direct_aliases("<b>---- before</b>, <b>in the way of</b>:", ["throw before", "in the way of"]) == ["throw in the way of"]
    assert dp_direct_aliases("<b>----, to fall</b>, <b>be taken</b>:", ["ill, to fall", "be taken"]) == ["be taken ill"]
    assert dp_direct_aliases("<b>roll of bread</b>, or <b>bun</b>:", ["roll of bread", "bun"]) == ["bun"]
    print("Smith–Hall importer self-test passed")


if __name__ == "__main__":
    import sys
    if "--self-test" in sys.argv:
        self_test()
    else:
        source = Path(__file__).resolve().parents[1] / "upstream/sh_F2_latest.txt"
        for record in dp_records(source.read_text(encoding="utf-8")):
            print(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
