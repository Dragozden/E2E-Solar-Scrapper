"""Conservative robots policy for the fixed Soltech catalog URLs.

Supports RFC 9309 path wildcards and end anchors. Not a general URL crawler.
Unknown/malformed access rules and unsupported throttling fail closed.
"""
from dataclasses import dataclass
import re
from urllib.parse import urlsplit

from scraper.inverter_catalog import CATEGORIES, page_url, product_url

_UNRESERVED = frozenset('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~')
_TOKEN = re.compile(r'[A-Za-z0-9_-]+\Z')
_HEX = re.compile(r'[0-9A-Fa-f]{2}\Z')


def _normalize(value: str) -> str:
    """Normalize unreserved percent escapes; preserve encoded reserved octets."""
    out = []
    i = 0
    while i < len(value):
        c = value[i]
        if c == '%':
            h = value[i+1:i+3]
            if not _HEX.fullmatch(h):
                raise ValueError('Malformed robots percent escape')
            decoded = chr(int(h, 16))
            out.append(decoded if decoded in _UNRESERVED else '%' + h.upper())
            i += 3
            continue
        if ord(c) < 33 or ord(c) == 127:
            raise ValueError('Unsupported whitespace/control in robots path')
        out.append(c if ord(c) < 128 else ''.join(f'%{b:02X}' for b in c.encode('utf-8')))
        i += 1
    return ''.join(out)


def _matches(pattern: str, path: str) -> bool:
    # Prefix anchored, with a linear sequence of literal searches rather than
    # a regex with potentially explosive wildcard backtracking.
    anchored = pattern.endswith('$')
    parts = (pattern[:-1] if anchored else pattern).split('*')
    if len(parts) == 1:
        return path == parts[0] if anchored else path.startswith(parts[0])
    if not path.startswith(parts[0]):
        return False
    start = len(parts[0])
    end = len(path)
    if anchored:
        suffix = parts.pop()
        if not path.endswith(suffix):
            return False
        end -= len(suffix)
        if start > end:
            return False
    for part in parts[1:]:
        if part:
            loc = path.find(part, start, end)
            if loc < 0:
                return False
            start = loc + len(part)
    return True


@dataclass(frozen=True)
class CatalogRobots:
    agent: str
    rules: tuple[tuple[str, bool], ...]

    def decision(self, url: str, *, detail: bool = False) -> tuple[bool, list[str]]:
        # Only the URL family this client actually requests is supported.
        supported = product_url(url) == url if detail else any(
            url == page_url(c, n) for c in CATEGORIES for n in range(1, 51)
        )
        if not supported:
            raise ValueError('Unsupported robots target URL')
        path = _normalize(urlsplit(url).path)
        matching = [(p, allow) for p, allow in self.rules if _matches(p, path)]
        if not matching:
            return True, []
        # RFC 9309: most specific matching rule. For this bounded ASCII target,
        # percent-encoded reserved/non-ASCII literals cannot match. Count
        # normalized pattern octets; on mixed nonidentical ties fail closed.
        def winners_by(score):
            longest = max(score(p) for p, _ in matching)
            return [(p, a) for p, a in matching if score(p) == longest]

        def permits(winners):
            patterns = {p for p, _ in winners}
            return (any(a for _, a in winners) if len(patterns) == 1
                    else all(a for _, a in winners))

        # Do not let wildcard/anchor padding turn a broader Allow into an
        # exception to a more literal Disallow. Both rankings must permit.
        full = winners_by(len)
        literal = winners_by(lambda p: len(p.replace('*', '').removesuffix('$')))
        allowed = permits(full) and permits(literal)
        return allowed, sorted({('Allow: ' if a else 'Disallow: ') + p
                                for p, a in full + literal})


    def can_fetch(self, agent: str, url: str) -> bool:
        if agent.casefold() != self.agent.casefold():
            raise ValueError('Robots agent mismatch')
        return self.decision(url)[0]


def parse_catalog_robots(data: bytes, agent: str, delay: float):
    if len(data) > 512 * 1024 or not 10 <= delay <= 300:
        raise ValueError('Invalid robots size or delay')
    groups = []
    agents, rules, delays = [], [], []
    has_directives = False
    for raw in data.decode('utf-8-sig').splitlines():
        line = raw.partition('#')[0].strip()
        if not line:
            continue
        key, sep, value = line.partition(':')
        if not sep:
            raise ValueError('Malformed robots directive')
        key, value = key.strip().lower(), value.strip()
        if key == 'user-agent':
            if value != '*' and not _TOKEN.fullmatch(value):
                raise ValueError('Unsupported robots user-agent token')
            if has_directives:
                groups.append((agents, rules, delays))
                agents, rules, delays = [], [], []
                has_directives = False
            agents.append(value.casefold())
        elif key in {'allow', 'disallow', 'crawl-delay', 'request-rate'}:
            if not agents:
                raise ValueError('Robots directive outside user-agent group')
            has_directives = True
            if key in {'allow', 'disallow'}:
                if not value:
                    continue
                if not value.startswith(('/', '*')) or '$' in value[:-1]:
                    raise ValueError('Unsupported robots path pattern')
                rules.append((_normalize(value), key == 'allow'))
            elif key == 'crawl-delay':
                if not re.fullmatch(r'[0-9]{1,6}(?:\.[0-9]{1,6})?', value):
                    raise ValueError('Unsupported robots crawl-delay')
                delays.append(float(value))
            else:
                # Soltech uses an explicit seconds suffix (1/1s). Also
                # retain the existing bare-seconds form. Other units and
                # time-window extensions remain unsupported, not ignored.
                match = re.fullmatch(r'([0-9]{1,6})/([0-9]{1,6})s?', value)
                if match is None:
                    raise ValueError('Unsupported robots request-rate')
                count, seconds = map(int, match.groups())
                if not count or not seconds:
                    raise ValueError('Invalid robots request-rate')
                delays.append(seconds / count)
        # Other records (e.g. Sitemap) are not access rules or group boundaries.
    if agents:
        groups.append((agents, rules, delays))
    if not groups:
        raise ValueError('robots.txt could not be interpreted')
    token = agent.split('/', 1)[0].casefold()
    if not _TOKEN.fullmatch(token):
        raise ValueError('Invalid client product token')
    exact = [g for g in groups if token in g[0]]
    wildcard = [g for g in groups if '*' in g[0]]
    # An ambiguous partial agent match is not interpreted as permission.
    if any(t != token and t != '*' and t in agent.casefold() for g in groups for t in g[0]):
        raise ValueError('Ambiguous robots user-agent; manual policy review required')
    selected = exact or wildcard
    effective = max([delay] + [d for g in selected for d in g[2]])
    if effective > 300:
        raise ValueError('Robots delay exceeds interactive preview limit')
    return CatalogRobots(agent, tuple(rule for g in selected for rule in g[1])), effective
