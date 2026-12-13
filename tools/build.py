#!/usr/bin/env python3
"""Fill the lists in README.md from data/projects.csv.

python3 tools/build.py            rebuild README.md
python3 tools/build.py --refresh  first update stars, dates, licences, code size and Lean versions from GitHub (needs gh)
python3 tools/build.py --check    fail if README.md is out of date
"""
import csv, json, re, subprocess, sys
from collections import defaultdict
from datetime import date
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / 'data/projects.csv'
README = ROOT / 'README.md'
# country:flag code
CONTINENTS = {
    'Africa': 'Botswana:BW|Cameroon:CM|Egypt:EG|Kenya:KE|South Africa:ZA',
    'Asia': 'Bangladesh:BD|China:CN|Georgia:GE|India:IN|Indonesia:ID|Israel:IL|Japan:JP|Kazakhstan:KZ|Malaysia:MY|Nepal:NP|Northern Cyprus:|Pakistan:PK|Philippines:PH|South Korea:KR|Taiwan:TW|Thailand:TH|Turkey:TR|Vietnam:VN',
    'Europe': 'Austria:AT|Belgium:BE|Bulgaria:BG|Croatia:HR|Czechia:CZ|Denmark:DK|Finland:FI|France:FR|Germany:DE|Hungary:HU|Iceland:IS|Ireland:IE|Italy:IT|Lithuania:LT|Netherlands:NL|Norway:NO|Poland:PL|Portugal:PT|Romania:RO|Russia:RU|Serbia:RS|Slovakia:SK|Slovenia:SI|Spain:ES|Sweden:SE|Switzerland:CH|Ukraine:UA|United Kingdom:GB',
    'North America': 'Canada:CA|Costa Rica:CR|El Salvador:SV|Guatemala:GT|Honduras:HN|Mexico:MX|United States:US',
    'Oceania': 'Australia:AU|New Zealand:NZ',
    'South America': 'Argentina:AR|Brazil:BR|Chile:CL|Colombia:CO|Ecuador:EC|Paraguay:PY|Peru:PE|Venezuela:VE',
}
CONTINENTS = {k: dict(p.split(':') for p in v.split('|')) for k, v in CONTINENTS.items()}
BEYOND = {'European Union': '🇪🇺', 'International': '🌐', 'Several countries': '🌍'}
EDIT = 'https://github.com/kaminskypavel/lean-world-laws/edit/main/data/projects.csv'  # GitHub turns an edit here into a pull request
HIDDEN = {'Not a country'}  # football, canon law and the like: only in the CSV and on the globe


def repo_of(row):
    m = re.fullmatch(r'https://github\.com/([\w.-]+/[\w.-]+)', row['Link'])
    return m and m[1]


def refresh(rows):
    todo = [r for r in rows if repo_of(r) and r['State'] != 'Link is dead']
    for i in range(0, len(todo), 40):
        part = todo[i:i + 40]
        q = ''.join(
            'r%d:repository(owner:"%s",name:"%s"){stargazerCount pushedAt licenseInfo{spdxId} languages(first:30){edges{size node{name}}} '
            't:object(expression:"HEAD:lean-toolchain"){...on Blob{text}}}' % (j, *repo_of(r).split('/'))
            for j, r in enumerate(part))
        out = subprocess.run(['gh', 'api', 'graphql', '-f', f'query={{{q}}}'], capture_output=True, text=True)
        data = (json.loads(out.stdout or '{}').get('data')) or {}
        if not data:
            sys.exit(f'GitHub gave no data: {out.stderr.strip()}')
        for j, r in enumerate(part):
            d = data.get(f'r{j}')
            if not d:
                print('not found, check by hand:', r['Link'])
                continue
            lic = (d['licenseInfo'] or {}).get('spdxId')
            r['Last scraped'] = date.today().isoformat()
            r['Stars'], r['Last change'] = str(d['stargazerCount']), d['pushedAt'][:10]
            r['Licence'] = {None: 'none', 'NOASSERTION': 'custom'}.get(lic, lic)
            r['Lean KB'] = str(sum(e['size'] for e in d['languages']['edges'] if e['node']['name'] == 'Lean') // 1024)
            r['Lean'] = ((d['t'] or {}).get('text') or '').strip().removeprefix('leanprover/lean4:')


def flag(country):
    code = next((v[country] for v in CONTINENTS.values() if country in v), '')
    return BEYOND.get(country) or ''.join(chr(0x1F1E6 + ord(c) - 65) for c in code)


def biggest(rows):
    """Most stars. Under 10 stars they say little, so then the most Lean code."""
    top = max(rows, key=lambda r: (int(r['Stars'] or 0), int(r['Lean KB'] or 0)))
    return top if int(top['Stars'] or 0) >= 10 else max(rows, key=lambda r: (int(r['Lean KB'] or 0), int(r['Stars'] or 0)))


def social(r):
    """The X and LinkedIn cells. Strangers edit these by pull request, so anything odd stops the build."""
    icon = '<img src="assets/{}.svg" alt="{}" width="20" align="top">'
    add = f'[{icon.format("add", "?")}<br>add&nbsp;yours]({EDIT})'
    x, li = r['X'].strip(), r['LinkedIn'].strip()
    assert re.fullmatch(r'\w{0,15}', x, re.A), f'{r["Project"]}: X needs only the name, like KaminskyPavel'
    assert not li or re.fullmatch(r'https://www\.linkedin\.com/(in|company)/[\w%-]+/?', li), f'{r["Project"]}: LinkedIn needs the full link, like https://www.linkedin.com/in/name'
    return (f'[{icon.format("x", "X")}<br>{x.replace("_", chr(92) + "_")}](https://x.com/{x})' if x else add,
            f'[{icon.format("linkedin", "LinkedIn")}]({li})' if li else add)


def table(names, by):
    out = ['| Country | Biggest project | X | LinkedIn | Checks | Stars |', '|---|---|---|---|---|--:|']
    for c in names:
        r = biggest(by[c])
        covers = r['Covers'].replace('|', '\\|')
        x, linkedin = social(r)
        out.append(f'| {flag(c)} {c} | [{r["Project"].split("/")[-1]}]({r["Link"]}): {covers} | {x} | {linkedin} | {r["Kind"]} | {r["Stars"]} |')
    return '\n'.join(out)


def build(rows):
    live = [r for r in rows if r['State'] == 'Code']
    assert all(r['Kind'] for r in live), f"no Kind: {[r['Link'] for r in live if not r['Kind']]}"
    by = defaultdict(list)
    for r in live:
        by[r['Country']].append(r)
    known = {c for v in CONTINENTS.values() for c in v} | set(BEYOND) | HIDDEN
    assert set(by) <= known, f'fix the spelling or add to CONTINENTS: {set(by) - known}'
    groups = {k: sorted(c for c in v if by[c]) for k, v in CONTINENTS.items()}
    order = sorted(groups, key=lambda k: (-len(groups[k]), k))
    count = {c: len(by[c]) for v in groups.values() for c in v}
    alt = f'A turning globe: law from {len(count)} countries in Lean. Most projects: ' + ', '.join(
        f'{c} {count[c]}' for c in sorted(count, key=lambda c: (-count[c], c))[:6]) + '.'
    for r in rows:
        social(r)  # check every row, not only the ones shown
    scraped = date.fromisoformat(max(r['Last scraped'] for r in live))
    block = {
        # the <p> keeps it one HTML block: without it GitHub pulls the dark version and the image apart
        'globe': '<p align="center"><picture>\n  <source media="(prefers-color-scheme: dark)" srcset="assets/globe-dark.gif">\n'
               f'  <img src="assets/globe-light.gif" alt="{escape(alt)}" width="320">\n</picture></p>',
        'numbers': f'Laws written in [Lean](https://lean-lang.org), by country. {len(live)} projects, {len(count)} countries. Last scraped {scraped.day} {scraped:%B %Y}.',
        'lists': '\n\n'.join(f'## {k}\n\n{table(v, by)}' for k, v in [*((k, groups[k]) for k in order), ('Beyond one country', list(BEYOND))]),
    }
    text = README.read_text()
    for k, v in block.items():
        text, hits = re.subn(rf'(<!-- {k} -->\n).*?(<!-- /{k} -->)', lambda m: m[1] + v + '\n' + m[2], text, flags=re.S)
        assert hits == 1, f'README.md needs exactly one {k} block'
    return text


def main():
    with CSV.open(newline='', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    links = [r['Link'].lower() for r in rows]
    assert len(links) == len(set(links)), f'listed twice: {sorted({x for x in links if links.count(x) > 1})}'
    assert all(x.startswith('https://') for x in links), 'every project needs an https link'
    if '--refresh' in sys.argv:
        refresh(rows)
        with CSV.open('w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, rows[0].keys(), lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
    text = build(rows)
    if '--check' in sys.argv:
        sys.exit('README.md is out of date, run tools/build.py' if README.read_text() != text else 0)
    README.write_text(text)


main()
