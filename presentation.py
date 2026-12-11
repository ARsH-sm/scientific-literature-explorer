"""Shared Markdown citation formatting for dashboard and demo transcript."""

import re

from models import Finding, Paper


def markdown_text(text: str) -> str:
    return re.sub(r"([\\`*_{}\[\]<>()#!|])", r"\\\1", text)


def markdown_url(url: str) -> str:
    for character in " ()<>\\":
        url = url.replace(character, f"%{ord(character):02X}")
    return url


def cited_finding(finding: Finding, papers: list[Paper]) -> str:
    urls = {paper["source_id"]: markdown_url(paper["url"]) for paper in papers}
    links = " ".join(f"[{ref}]({urls[ref]})" for ref in finding["source_ids"])
    return f"{markdown_text(finding['text'])} {links}"
