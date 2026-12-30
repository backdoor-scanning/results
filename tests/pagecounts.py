"""Read the numbers off a built page, with the standard library's HTML parser.

    python tests/pagecounts.py site/index.html --hand counts.yaml --recount recount.json

Shares no code with the page. Used by the tests, and by ``make check`` to compare three
things: the numbers on the page, the numbers written down by hand, and the recount.
"""

import argparse
import json
import sys
from html.parser import HTMLParser


class Page(HTMLParser):
    """Collects every element, with its attributes, text and ancestors."""

    VOID = {"meta", "br", "hr", "img", "input", "link"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.elements = []
        self.stack = []

    def handle_starttag(self, tag, attrs):
        element = {
            "tag": tag,
            "attrs": dict(attrs),
            "attr_names": [name for name, _ in attrs],
            "text": "",
            "parents": list(self.stack),
            "children": [],
        }
        if self.stack:
            self.stack[-1]["children"].append(element)
        self.elements.append(element)
        if tag not in self.VOID:
            self.stack.append(element)

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if not self.stack or self.stack[-1]["tag"] != tag:
            raise ValueError(f"</{tag}> closes nothing: the page's markup isn't well nested")
        self.stack.pop()

    def handle_data(self, data):
        for element in self.stack:
            element["text"] += data

    def find(self, tag=None, **attrs):
        return [
            e
            for e in self.elements
            if (tag is None or e["tag"] == tag)
            and all(
                name.replace("_", "-") in e["attrs"]
                and (value is True or e["attrs"][name.replace("_", "-")] == value)
                for name, value in attrs.items()
            )
        ]


def parse(html):
    page = Page()
    page.feed(html)
    page.close()
    if page.stack:
        raise ValueError(f"<{page.stack[-1]['tag']}> is never closed")
    return page


def descendants(element):
    for child in element["children"]:
        yield child
        yield from descendants(child)


def counts(page):
    """Every number the page shows as a count, and every "not measured", by key."""
    found = {}
    for element in page.find(data_count=True):
        key = element["attrs"]["data-count"]
        value = int(element["text"].strip())
        if found.setdefault(key, value) != value:
            raise ValueError(f"the page shows {key} twice, as {found[key]} and as {value}")
    for element in page.find(data_not_measured=True):
        if not element["text"].strip().startswith("not measured"):
            raise ValueError("a not-measured cell doesn't say not measured")
        found[element["attrs"]["data-not-measured"]] = "not measured"
    return found


def differences(name_a, a, name_b, b):
    return [
        f"{key}: {name_a} says {a.get(key, 'nothing')}, {name_b} says {b.get(key, 'nothing')}"
        for key in sorted(set(a) | set(b))
        if a.get(key) != b.get(key)
    ]


def main():
    import yaml

    parser = argparse.ArgumentParser()
    parser.add_argument("page")
    parser.add_argument("--hand", required=True)
    parser.add_argument("--recount", required=True)
    args = parser.parse_args()
    with open(args.page, encoding="utf-8") as handle:
        on_page = counts(parse(handle.read()))
    with open(args.hand, encoding="utf-8") as handle:
        by_hand = yaml.safe_load(handle)
    with open(args.recount, encoding="utf-8") as handle:
        recounted = json.load(handle)
    found = differences("the page", on_page, "the hand count", by_hand)
    found += differences("the page", on_page, "the recount", recounted)
    for line in found:
        print(line, file=sys.stderr)
    if found:
        return 1
    print(f"{len(on_page)} numbers on the page: the hand count and the recount both agree")
    return 0


if __name__ == "__main__":
    sys.exit(main())
