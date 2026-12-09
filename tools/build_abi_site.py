"""Build the public ABI reference from the AIDE catalog (Python 3.11+)."""
import argparse
from html import escape
import json
from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).resolve().parents[1]
STYLE = """
:root{font:17px/1.6 'Source Sans 3',system-ui,sans-serif;color:#162c31;background:#f8faf9}
body{max-width:64rem;margin:auto;padding:2rem clamp(1rem,5vw,4rem) 5rem}
a{color:#00685b;text-underline-offset:.2em}
nav{padding-bottom:1rem;border-bottom:2px solid #00685b}h1,h2,h3{line-height:1.22}
h1{font-size:clamp(2rem,5vw,3.3rem)}section{background:white;border:1px solid #d7e2dd;padding:1rem 1.4rem;margin:1rem 0}
dt{font-weight:650;margin-top:.6rem}dd{margin-left:1rem}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eef4f2;padding:.8rem}
summary{cursor:pointer;color:#00685b;font-weight:600}code{overflow-wrap:anywhere}
"""


def page(title, body):
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}</title><style>{STYLE}</style>
<nav><a href="./">EggFuse ABI Doc</a></nav><main><h1>{escape(title)}</h1>{body}</main></html>"""


def groups(interface):
    parts = []
    for field in ('inputs', 'outputs', 'semantics', 'examples'):
        rows = interface.get(field, [])
        if not rows:
            continue
        parts.append(f'<h4>{field.title()}</h4><dl>')
        for row in rows:
            name = row.get('name', row.get('id', ''))
            parts.append(f'<dt>{escape(name)}</dt><dd>')
            if 'type' in row:
                requirement = 'required' if row.get('required') else 'optional'
                parts.append(f'<code>{escape(row["type"])}</code> ({requirement}) · ')
            parts.append(escape(row.get('description', '')))
            if 'value' in row:
                value = row['value']
                if not isinstance(value, str):
                    value = json.dumps(value, indent=2, ensure_ascii=False)
                parts.append(f'<pre>{escape(value)}</pre>')
            parts.append('</dd>')
        parts.append('</dl>')
    return ''.join(parts)


def build(out):
    config = tomllib.loads((ROOT / 'aidedoc.toml').read_text())
    out.mkdir(parents=True, exist_ok=True)
    links = []
    for path in sorted((ROOT / config['docs']).glob('*.json')):
        doc = json.loads(path.read_text())
        slug = doc['id']
        if not re.fullmatch(r'[a-zA-Z0-9_-]+', slug):
            raise ValueError(f'Invalid contract id in {path}')
        title = escape(doc['title'])
        latest = doc['versions'][0]
        links.append(f'<section><h2><a href="{slug}.html">{title}</a></h2>'
                     f'<p>{escape(latest["summary"])}</p></section>')
        body = [f'<a href="{slug}.json">Download contract JSON</a>']
        for n, version in enumerate(doc['versions']):
            label = escape(f'{version["version"]} · {version["status"]}')
            body.append(f'<details {"open" if n == 0 else ""}><summary>{label}</summary>'
                        f'<p>{escape(version["summary"])}</p>')
            source = version.get('source', '')
            if source.startswith('https://'):
                body.append(f'<a href="{escape(source)}">Version source</a>')
            for interface in version['interfaces']:
                body.append(f'<section><h3>{escape(interface["title"])}</h3>'
                            f'<code>{escape(interface["id"])}</code>'
                            f'<p>{escape(interface.get("description", ""))}</p>'
                            f'{groups(interface)}</section>')
            body.append('</details>')
        (out / f'{slug}.json').write_bytes(path.read_bytes())
        (out / f'{slug}.html').write_text(page(doc['title'], ''.join(body)))
    (out / 'index.html').write_text(page(config['title'], ''.join(links)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    build(parser.parse_args().output)
