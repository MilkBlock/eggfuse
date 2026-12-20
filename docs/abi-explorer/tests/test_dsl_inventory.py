"""Synthetic ABI catalog pages. Never open the paths contained in a fixture."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from offline import dsl_inventory as dsl
sys.path.pop(0)


REV = '7' * 40
A, B = 'egg-github-org--a', 'egg-github-org--b'
LOCAL, GIT = 'egg-files-local-01', 'egg-sources-git'


def page(name, **descriptions):
    items = [dict(id=k, description=v) for k, v in descriptions.items()]
    current = dict(version='survey', status='recorded', summary='commit ' + REV, interfaces=items)
    return dict(id=name, versions=[current, dict(version='old')])


def link(name):
    return f'/reference?page={name}&review=off'


def row(repo, path, prefix, tag='文本命令命中', size=20):
    url = f'https://github.com/org/{repo}/blob/{REV}/{path}'
    return f'- [`{path}`]({url}) · {tag} · {size} B · `{prefix*12}`'


def fixture():
    index = page(dsl.INDEX, github=link(A)+'\n'+link(B), local=link(GIT)+'\n'+link(LOCAL),
                 roots='- W01 · `/private/a`\n- W02 · `/private/b`',
                 **{'first-sources': f'- [org/a]({link(A)}) · 3 个文件。部分需要 TSV。\n'
                                     f'- [org/b]({link(B)}) · 4 个文件。IR 和调度，可能只有规则片段。'})
    return {
        dsl.INDEX: index,
        A: page(A, files='\n'.join([row('a','one.egg','a'), row('a','copy.egg','a'),
                                    row('a','mixed.egg','b')])),
        B: page(B, files='\n'.join([row('b','also.egg','a'), row('b','bad.egg','b','文本命令命中 · 负测'),
                                    row('b','unknown.egg','c','前缀未命中'), row('b','empty.egg','0','空文件',0)])),
        GIT: page(GIT, files=f'- `one.egg` · `{"a"*12}` · `{REV}`\n- `one.egg` · `{"e"*12}` · `{"8"*40}`'),
        LOCAL: page(LOCAL, files='`out/run`\n\n```text\none.egg  [W01,W02]\n```\n'
                                '`tests`\n```text\none.egg  [W01]\n```'),
    }


class InventoryTest(unittest.TestCase):
    def test_paths_versions_and_worktree_locations_have_separate_denominators(self):
        data = dsl.summarize(fixture())
        self.assertEqual(data['github']['paths'], 7)
        self.assertEqual(data['github']['empty'], 1)
        self.assertEqual(data['github']['prefix_misses'], 1)
        self.assertEqual(data['github']['blob_prefixes'], 4)
        self.assertEqual(data['git'], dict(path_blob_records=2, paths=1, blob_prefixes=2))
        self.assertEqual(data['worktrees']['relative_paths'], 2)
        self.assertEqual(data['worktrees']['locations'], 3)
        self.assertEqual(data['worktrees']['under_out'], 1)
        self.assertIsNone(data['worktrees']['blob_prefixes'])
        self.assertEqual(data['content']['shared_prefixes'], 1)
        self.assertEqual(data['content']['combined_prefixes'], 5)
        self.assertIsNone(data['content']['full_blob_ids'])

    def test_review_priority_excludes_mixed_negative_prefixes_and_repeated_copies(self):
        data = dsl.summarize(fixture())
        self.assertEqual(data['github']['unflagged_hit_paths'], 4)
        self.assertEqual(data['github']['unflagged_hit_prefixes'], 2)
        self.assertEqual(data['github']['also_negative_prefixes'], 1)
        self.assertEqual(data['github']['review_prefixes'], 1)
        a, b = data['priority']
        self.assertEqual([a['first_in_priority'], b['first_in_priority']], [1, 0])
        self.assertEqual(a['representative']['path'], 'one.egg')
        self.assertIsNone(b['representative'])
        self.assertIn('possible_external_tsv', a['source_flags'])
        self.assertIn('possible_rule_fragment', b['source_flags'])
        self.assertIn('needs_ir_and_schedule', b['source_flags'])

    def test_catalog_is_not_source_text_or_a_training_release(self):
        data = dsl.summarize(fixture())
        self.assertEqual(data['status'], 'metadata_only')
        source = data['source_text']
        self.assertEqual(source['records_without_embedded_text'], 12)
        self.assertEqual(source['unique_readable_candidates'], 0)
        for key in ('requires_external_input', 'rule_fragments', 'training_eligibility'):
            self.assertIsNone(source[key])
        self.assertNotIn('/private/', json.dumps(data))

    def test_hash_binds_active_pages_only_and_never_mutates_them(self):
        pages = fixture()
        before = deepcopy(pages)
        data = dsl.summarize(pages)
        self.assertEqual(pages, before)
        pages[A]['versions'][1]['description'] = 'ignore'
        self.assertEqual(dsl.summarize(pages), data)
        pages[A]['versions'][0]['summary'] += ' updated'
        self.assertNotEqual(dsl.summarize(pages)['metadata_sha256'], data['metadata_sha256'])

    def test_mixed_snapshots_unknown_roots_and_unrecognized_rows_fail_closed(self):
        for key, old, new in (
            (LOCAL, 'W02', 'W03'),
            (LOCAL, '```text', '```egg'),
            (A, 'one.egg', 'other.egg'),
            (A, '20 B', '30 B'),
            (GIT, 'one.egg', 'not an entry'),
            (dsl.INDEX, '3 个文件', '4 个文件'),
        ):
            pages = fixture()
            for item in pages[key]['versions'][0]['interfaces']:
                item['description'] = item['description'].replace(old, new, 1)
            with self.subTest(key=key, old=old), self.assertRaises(ValueError):
                dsl.summarize(pages)
        pages = fixture()
        pages[GIT]['versions'][0]['version'] = 'different survey'
        with self.assertRaises(ValueError):
            dsl.summarize(pages)


if __name__ == '__main__':
    unittest.main()
