"""Inventory the current ABI .egg catalog. Never open a listed path or fetch a link.

Run offline/dsl_inventory.py with python -IB. The only accepted input format
is the metadata-only survey. Fail on unfamiliar rows instead of guessing that
a future source-bearing catalog has no readable files.
"""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


INDEX = 'egg-source-index'
LINK = re.compile(r'/reference\?page=(egg-[a-z0-9-]+)&review=off')
PAGE = re.compile(r'egg-(?:github-[a-z0-9-]+|sources-git|files-local-[0-9]+)')
GITHUB = re.compile(
    r'- \[`(?P<path>[^`]+\.egg)`\]\(https://github.com/([^/]+/[^/]+)/blob/'
    r'([0-9a-f]{40})/(?P=path)\) · (文本命令命中|前缀未命中|空文件)( · 负测)? · '
    r'([0-9]+) B · `([0-9a-f]{12})`'
)
GIT = re.compile(r'- `([^`]+\.egg)` · `([0-9a-f]{12})` · `([0-9a-f]{40})`')
LOCAL = re.compile(r'(.+\.egg)  \[(W[0-9]+(?:,W[0-9]+)*)\]')
PRIORITY = re.compile(r'- \[(.+?)\]\(/reference\?page=(egg-github-[a-z0-9-]+)&review=off\) · (\d+) 个文件。(.+)')
REVIEW = (('TSV', 'possible_external_tsv'), ('IR', 'needs_ir_and_schedule'),
          ('规则片段', 'possible_rule_fragment'), ('留出集', 'check_holdout_overlap'),
          ('预期失败', 'check_negative_tests'))


def _check(value):
    if not value:
        raise ValueError('unexpected, inconsistent or incomplete .egg catalog')


def _current(page, name):
    _check(page['id'] == name and page['versions'])
    current = page['versions'][0]
    _check(current['status'] == 'recorded')
    for item in current['interfaces']:
        _check(not any(item.get(k) for k in ('inputs', 'outputs', 'semantics', 'examples', 'source')))
    return current


def _sections(index):
    return {item['id']: item['description'] for item in index['interfaces']}


def _names(sections):
    names = set(LINK.findall(sections['github'] + '\n' + sections['local']))
    _check('egg-sources-git' in names and all(PAGE.fullmatch(key) for key in names))
    return names


def _lines(page):
    for item in page['interfaces']:
        for line in item['description'].splitlines():
            if line:
                yield line


def _worktrees(pages, roots):
    # Fenced "text" lists filenames and root identifiers, never file bodies.
    paths, seen_roots = set(), set()
    positions = 0
    for page in pages:
        directory, listing = None, False
        for line in _lines(page):
            if line == '```text':
                _check(directory and not listing)
                listing = True
            elif line == '```':
                _check(listing)
                directory, listing = None, False
            elif not listing:
                _check(directory is None and re.fullmatch(r'`[^`]+`', line))
                directory = line[1:-1]
            else:
                match = LOCAL.fullmatch(line)
                _check(match)
                key = directory + '/' + match[1]
                codes = match[2].split(',')
                _check(key not in paths and len(set(codes)) == len(codes) and set(codes) <= roots)
                paths.add(key)
                positions += len(codes)
                seen_roots.update(codes)
        _check(directory is None and not listing)
    return dict(roots_listed=len(roots), roots_with_rows=len(seen_roots), locations=positions,
                relative_paths=len(paths), under_out=sum(p.startswith('out/') for p in paths),
                blob_prefixes=None)


def _github(pages):
    entries, sizes = {}, {}
    flags = Counter()
    hits, negative = set(), set()
    for name, page in pages.items():
        if not name.startswith('egg-github-'):
            continue
        paths, candidates = set(), {}
        identity = None
        for line in _lines(page):
            match = GITHUB.fullmatch(line)
            _check(match)
            path, repo, commit, tag, bad, size, prefix = match.groups()
            _check(identity in (None, (repo, commit)) and path not in paths)
            identity = (repo, commit)
            paths.add(path)
            _check(sizes.setdefault(prefix, int(size)) == int(size) and (int(size) == 0) == (tag == '空文件'))
            flags[tag] += 1
            if bad:
                flags['negative'] += 1
                negative.add(prefix)
            elif tag == '文本命令命中':
                flags['unflagged_hits'] += 1
                hits.add(prefix)
                candidates.setdefault(prefix, dict(path=path, blob_prefix=prefix, bytes=int(size)))
        _check(identity and identity[1] in page['summary'])
        entries[name] = dict(repo=identity[0], commit=identity[1], paths=len(paths), candidates=candidates)
    counts = dict(repositories=len(entries), paths=sum(e['paths'] for e in entries.values()),
                  blob_prefixes=len(sizes), command_hits=flags['文本命令命中'],
                  prefix_misses=flags['前缀未命中'], empty=flags['空文件'], negative_tagged=flags['negative'],
                  unflagged_hit_paths=flags['unflagged_hits'], unflagged_hit_prefixes=len(hits),
                  also_negative_prefixes=len(hits & negative), review_prefixes=len(hits - negative))
    return counts, set(sizes), entries, hits - negative


def _priorities(description, entries, review):
    result, used = [], set()
    for line in description.splitlines():
        if not line.startswith('- '):
            continue
        match = PRIORITY.fullmatch(line)
        _check(match and match[2] in entries)
        repo, page, count, note = match.groups()
        entry = entries[page]
        _check(repo == entry['repo'] and int(count) == entry['paths'])
        candidates = entry['candidates']
        eligible = [p for p in candidates if p in review and p not in used]
        used.update(eligible)
        result.append(dict(page=page, repository=repo, commit=entry['commit'], paths=entry['paths'],
                           review_prefixes=len(candidates.keys() & review), first_in_priority=len(eligible),
                           representative=candidates[eligible[0]] if eligible else None,
                           source_flags=[flag for marker, flag in REVIEW if marker in note], note=note))
    return result


def summarize(pages):
    """Use the first version of each referenced page, without counting prior revisions."""
    index = _current(pages[INDEX], INDEX)
    sections = _sections(index)
    current = {k: _current(pages[k], k) for k in sorted(_names(sections))}
    _check(all(v['version'] == index['version'] for v in current.values()))
    roots = set(re.findall(r'^- (W[0-9]+) · ', sections['roots'], re.MULTILINE))
    local = _worktrees((v for k, v in current.items() if k.startswith('egg-files-local-')), roots)
    git = set()
    for line in _lines(current['egg-sources-git']):
        match = GIT.fullmatch(line)
        _check(match and (match[1], match[2]) not in git)
        git.add((match[1], match[2]))
    prefixes = {blob for _, blob in git}
    github, external, entries, review = _github(current)
    records = github['paths'] + len(git) + local['locations']
    metadata = json.dumps({INDEX: index, **current}, sort_keys=True, separators=(',', ':')).encode()
    return dict(
        version='dsl-inventory/1', status='metadata_only', catalog_version=index['version'],
        pages=1+len(current), metadata_sha256=sha256(metadata).hexdigest(),
        github=github, git=dict(path_blob_records=len(git), paths=len({p for p, _ in git}),
                                blob_prefixes=len(prefixes)),
        worktrees=local,
        content=dict(blob_prefix_digits=12, combined_prefixes=len(prefixes | external),
                     shared_prefixes=len(prefixes & external), full_blob_ids=None),
        source_text=dict(catalog_records=records, records_without_embedded_text=records,
                         readable_candidates=0, unique_readable_candidates=0,
                         requires_external_input=None, rule_fragments=None, training_eligibility=None),
        priority=_priorities(sections['first-sources'], entries, review),
        limitations=[
            '目录只有路径、链接与部分 Git blob 前缀，没有 .egg 正文。文件位置、路径版本和仓库路径可重叠。',
            '12 位前缀用于初筛，不能验证全文一致。工作树路径没有内容摘要，未纳入前缀合并。',
            '复核名单取前 32 KiB 文本命中，并排除关联任一负测标记的前缀。代表按来源和目录原序选取。',
            '依赖及片段提示只来自来源说明，逐文件情况缺测。未访问链接、读取工作树、执行 DSL 或核验训练资格。',
        ],
    )


def inventory():
    folder = Path(__file__).resolve().parents[2] / 'abi-contracts'

    def load(name):
        path = folder / (name + '.json')
        _check(path.is_file() and not path.is_symlink())
        return json.loads(path.read_bytes())

    pages = {INDEX: load(INDEX)}
    for name in sorted(_names(_sections(_current(pages[INDEX], INDEX)))):
        pages[name] = load(name)
    return summarize(pages)


if __name__ == '__main__':
    if len(sys.argv) != 1:
        raise SystemExit('Expected no arguments')
    print(json.dumps(inventory(), ensure_ascii=False, indent=2, allow_nan=False))
