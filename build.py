"""Tek dosyalık Python eklentilerinden ZIP + TSV üretir (SDK 3/4)."""
from pathlib import Path
from urllib.parse import urlsplit
import ast
import hashlib
import re
import zipfile

ROOT = Path(__file__).resolve().parent
SECTION_FUNCTIONS = {"sonbolumler": "get_home", "diziler": "get_series", "filmler": "get_movies", "animeler": "get_animes"}
REQUIRED = ("search", "get_details", "resolve")
METADATA = ("ID", "NAME", "VERSION", "TYPE", "BASE_URL", "PREVIOUS_HOSTS", "ENABLED")

def require(condition, message):
    if not condition:
        raise ValueError(message)

def inspect_source(file):
    tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file), feature_version=(3, 11))
    cfg = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            names = [x.id for x in node.targets if isinstance(x, ast.Name)]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names = [node.target.id]
        else:
            continue
        for name in names:
            if name in METADATA:
                require(name not in cfg, f"{file.name}: {name} tekrarlanmış")
                cfg[name] = ast.literal_eval(node.value)
    require(set(cfg) == set(METADATA), f"{file.name}: metadata eksik: {set(METADATA)-set(cfg)}")
    require(type(cfg['ENABLED']) is bool, f"{file.name}: ENABLED bool olmalı")
    if not cfg['ENABLED']:
        return cfg, []
    require(isinstance(cfg['ID'], str) and re.fullmatch(r"[a-z][a-z0-9_]{0,49}", cfg['ID']) and cfg['ID'] == file.stem, f"{file.name}: ID hatalı")
    require(type(cfg['VERSION']) is int and 0 < cfg['VERSION'] < 2147483647, f"{file.name}: VERSION hatalı")
    require(isinstance(cfg['NAME'], str) and 1 <= len(cfg['NAME']) <= 100, f"{file.name}: NAME hatalı")
    require(cfg['TYPE'] in ('series','movie','mixed'), f"{file.name}: TYPE hatalı")
    u = urlsplit(cfg['BASE_URL'])
    require(u.scheme == 'https' and u.hostname and not u.username and not u.password and not u.path and not u.query and not u.fragment and u.port is None, f"{file.name}: BASE_URL yalnız HTTPS origin olmalı")
    require(isinstance(cfg['PREVIOUS_HOSTS'], (list,tuple)) and all(isinstance(h,str) and re.fullmatch(r'[a-zA-Z0-9.-]+',h) for h in cfg['PREVIOUS_HOSTS']), f"{file.name}: PREVIOUS_HOSTS hatalı")
    funcs = {}
    known = set(SECTION_FUNCTIONS.values()) | set(REQUIRED) | {"find_sources", "resolve_source"}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in known:
            require(isinstance(node, ast.FunctionDef) and node.name not in funcs, f"{file.name}: {node.name} tek bir normal def olmalı")
            a = node.args
            expected = 2
            require(len(a.posonlyargs)+len(a.args)==expected and not a.vararg and not a.kwarg and not a.kwonlyargs, f"{file.name}: {node.name} iki parametre almalı")
            funcs[node.name] = node
    sections = [section for section, fn in SECTION_FUNCTIONS.items() if fn in funcs]
    if "find_sources" in funcs and not sections:
        # SDK4 catalogue-only provider. The existing TSV sections field now
        # advertises supported media types, not mandatory feed functions.
        sections = {"series": ["diziler", "animeler"], "movie": ["filmler"],
                    "mixed": ["diziler", "filmler", "animeler"]}[cfg["TYPE"]]
    else:
        require(sections, f"{file.name}: en az bir içerik fonksiyonu gerekli")
        require(set(REQUIRED) <= funcs.keys(), f"{file.name}: zorunlu fonksiyon eksik: {set(REQUIRED)-funcs.keys()}")
    return cfg, sections

def build():
    target = ROOT / 'packages'; target.mkdir(exist_ok=True)
    rows = ['ZEROIPTV-PYTHON-3']
    common = ROOT / 'common'
    helpers = sorted(common.glob('*.py')) if common.is_dir() else []
    if helpers:
        require((common/'__init__.py').is_file(), 'common/__init__.py eksik')
    for helper in helpers:
        ast.parse(helper.read_text(encoding='utf-8'), filename=str(helper), feature_version=(3,11))
    for file in sorted((ROOT/'plugins').glob('*.py')):
        if file.name.startswith('_'): continue
        cfg, sections = inspect_source(file)
        if not cfg['ENABLED']: continue
        ident, ver = cfg['ID'], cfg['VERSION']
        package = f'zeroext_{ident}_v{ver}'
        relative = f'packages/{ident}-{ver}.zip'
        archive = ROOT/relative
        entries = [(f'{package}/__init__.py',file.read_bytes())] + [(f'{package}/common/{h.name}',h.read_bytes()) for h in helpers]
        require(len(entries)<=100 and all(len(data)<=500_000 for _,data in entries) and sum(len(data) for _,data in entries)<=2_000_000, f'{ident}: paket çok büyük')
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
            for name,data in entries:
                entry = zipfile.ZipInfo(name,(2020,1,1,0,0,0)); entry.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(entry,data)
        require(archive.stat().st_size<=2_000_000, f'{ident}: ZIP çok büyük')
        values = [ident,str(ver),cfg['NAME'],cfg['TYPE'],cfg['BASE_URL'],','.join(cfg['PREVIOUS_HOSTS']),','.join(sections),relative,hashlib.sha256(archive.read_bytes()).hexdigest()]
        require(all('\t' not in v and '\n' not in v and '\r' not in v for v in values),f'{ident}: geçersiz TSV alanı')
        rows.append('\t'.join(values))
    require(len(rows)<=101,'En fazla 100 eklenti desteklenir')
    (ROOT/'repo.tsv').write_text('\n'.join(rows)+'\n',encoding='utf-8')

def build_extractors():
    rows = ['ZEROIPTV-EXTRACTORS-1']
    for file in sorted((ROOT/'extractors').glob('*.py')):
        if file.name.startswith('_'): continue
        tree=ast.parse(file.read_text(encoding='utf-8'),filename=str(file),feature_version=(3,11))
        cfg={}
        for node in tree.body:
            if isinstance(node,ast.Assign):
                for name in node.targets:
                    if isinstance(name,ast.Name) and name.id in ('ID','VERSION','ENABLED'):
                        require(name.id not in cfg,'Tekrarlanan metadata'); cfg[name.id]=ast.literal_eval(node.value)
        ident,ver=cfg['ID'],cfg['VERSION']
        require(ident==file.stem and re.fullmatch(r'[a-z][a-z0-9_]{0,49}',ident),'Extractor ID hatalı')
        require(type(ver) is int and 0<ver<2147483647 and type(cfg['ENABLED']) is bool,'Extractor metadata hatalı')
        if not cfg['ENABLED']: continue
        require(any(isinstance(n,ast.FunctionDef) and n.name=='resolve' and len(n.args.args)==2 for n in tree.body),'resolve(ctx, source) eksik')
        relative=f'packages/extractor_{ident}-{ver}.zip'; archive=ROOT/relative
        data=file.read_bytes(); require(len(data)<=500_000,'Extractor çok büyük')
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
            entry=zipfile.ZipInfo(f'zeroextract_{ident}_v{ver}/__init__.py',(2020,1,1,0,0,0)); entry.compress_type=zipfile.ZIP_DEFLATED; z.writestr(entry,data)
        rows.append('\t'.join((ident,str(ver),relative,hashlib.sha256(archive.read_bytes()).hexdigest())))
    require(len(rows)<=101,'Çok fazla extractor')
    (ROOT/'extractors.tsv').write_text('\n'.join(rows)+'\n',encoding='utf-8')


import shutil
import tempfile

def channel(file):
    values = [ast.literal_eval(n.value) for n in ast.parse(file.read_text(encoding="utf-8")).body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "CHANNEL" for t in n.targets)]
    require(len(values) <= 1 and (not values or values[0] in ("stable", "beta")), f"{file}: CHANNEL hatalı")
    return values[0] if values else None

def read_index(root, name, header, width):
    path = root / name
    if not path.exists(): return {}
    lines = path.read_text(encoding="utf-8").splitlines()
    require(bool(lines) and lines[0] == header, f"{name}: başlık hatalı")
    result = {}
    for line in lines[1:]:
        fields = line.split("\t")
        require(len(fields) == width and fields[0] not in result, f"{name}: satır hatalı")
        ident, ver = fields[:2]
        require(re.fullmatch(r"[a-z][a-z0-9_]{0,49}", ident) and re.fullmatch(r"[1-9][0-9]*", ver), "ID/VERSION hatalı")
        expected = f"packages/{'extractor_' if width == 4 else ''}{ident}-{ver}.zip"
        require(fields[-2] == expected, "Paket yolu hatalı")
        package = root / expected
        require(package.is_file() and hashlib.sha256(package.read_bytes()).hexdigest() == fields[-1], f"Eksik veya bozuk paket: {expected}")
        result[ident] = fields
    return result

def build_channels():
    global ROOT
    live = ROOT
    specs = [("plugins", "repo.tsv", "repo_beta.tsv", "ZEROIPTV-PYTHON-3", 9), ("extractors", "extractors.tsv", "extractors_beta.tsv", "ZEROIPTV-EXTRACTORS-1", 4)]
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for folder in ("plugins", "extractors", "common"):
            if (live/folder).exists(): shutil.copytree(live/folder, stage/folder)
        for folder in ("plugins", "extractors"):
            for file in (stage/folder).glob("*.py"):
                raw = file.read_bytes()
                file.write_bytes(re.sub(rb"(?m)^CHANNEL[ \t]*=[^\r\n]*(?:\r?\n|$)", b"", raw))
        try:
            ROOT = stage
            build(); build_extractors()
        finally: ROOT = live
        outputs = {}; packages = {}
        for folder, stable_name, beta_name, header, width in specs:
            old = read_index(live, stable_name, header, width)
            previous_beta = read_index(live, beta_name, header, width)
            fresh = read_index(stage, stable_name, header, width)
            stable = {}; beta = {}
            for ident, row in fresh.items():
                mode = channel(live/folder/(ident+".py"))
                # Existing unchanged sources stay stable; new/changed sources default to beta.
                if mode is None: mode = "stable" if old.get(ident) == row else "beta"
                for prior in (old.get(ident), previous_beta.get(ident)):
                    if prior:
                        require(int(row[1]) >= int(prior[1]), f"{ident}: VERSION düşürülemez")
                        # Promotion changes only CHANNEL metadata; use identical version with identical package bytes.
                        require(row[1] != prior[1] or row[-1] == prior[-1], f"{ident}: VERSION artırılmalı")
                if mode == "stable": stable[ident] = row
                elif ident in old: stable[ident] = old[ident]
                beta[ident] = row
                packages[row[-2]] = stage/row[-2]
            # Missing or disabled sources are removed from both channels.
            for name, rows in ((stable_name, stable), (beta_name, beta)):
                require(len(rows) <= 100, "Kanal sınırı")
                outputs[name] = header + "\n" + "".join("\t".join(rows[k])+"\n" for k in sorted(rows))
        # No existing package can be overwritten with different bytes.
        for relative, source in packages.items():
            dest = live/relative
            require(not dest.exists() or dest.read_bytes() == source.read_bytes(), f"Paket değişmezliği: {relative}")
        (live/"packages").mkdir(exist_ok=True)
        for relative, source in packages.items(): shutil.copyfile(source, live/relative)
        for name, content in outputs.items(): (live/name).write_text(content, encoding="utf-8")
        keep = set()
        for _, stable_name, beta_name, header, width in specs:
            for name in (stable_name, beta_name):
                keep.update(row[-2] for row in read_index(live,name,header,width).values())
        for path in (live/"packages").glob("*.zip"):
            if re.fullmatch(r"[a-z][a-z0-9_]*-[1-9][0-9]*\.zip",path.name) and path.relative_to(live).as_posix() not in keep: path.unlink()

if __name__ == '__main__':
    build_channels()
