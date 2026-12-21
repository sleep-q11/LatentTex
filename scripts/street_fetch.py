"""Fetch the optional street props. Run Blender street_assets.py after this step."""
import hashlib
import json
from pathlib import Path
import tarfile
from urllib.request import Request, urlopen

ROOT = Path('data/processed/street_ph')
EZ = 'https://registry.npmjs.org/@dgreenheck/ez-tree/-/ez-tree-1.1.0.tgz'
SHA = '4147b49d22b01f09c9d7f3c3c34f788ad37841103a758da25e399af3cbce2f98'


def download(url):
    with urlopen(Request(url, headers={'User-Agent': 'LatentTex student project'}), timeout=60) as stream:
        return stream.read()


def fetch_model(name):
    manifest = ROOT / (name + '.json')
    if not manifest.exists():
        data = download('https://api.polyhaven.com/files/' + name)
        json.loads(data)
        manifest.write_bytes(data)
    catalog = json.loads(manifest.read_bytes())
    gltf = catalog['gltf']['1k']['gltf']
    files = {name + '.gltf': gltf, **gltf['include']}
    if name.startswith('potted'):
        files['leaves_alpha.png'] = catalog['leaves_alpha']['1k']['png']
    folder = ROOT / name
    for rel, info in files.items():
        path = folder / rel
        if not path.resolve().is_relative_to(folder.resolve()) or not info['url'].startswith('https://dl.polyhaven.org/'):
            raise ValueError(rel)
        if path.exists() and hashlib.md5(path.read_bytes()).hexdigest() == info['md5']:
            continue
        data = download(info['url'])
        if hashlib.md5(data).hexdigest() != info['md5']:
            raise ValueError(rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    print(name, len(files), 'files verified')


def fetch_tree():
    archive = ROOT / 'ez.tgz'
    if not archive.exists():
        archive.write_bytes(download(EZ))
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA:
        raise ValueError('Unexpected EZ Tree archive')
    with tarfile.open(archive) as tar:
        for member in ['LICENSE', 'src/lib/assets/leaves/oak_color.png',
                       'src/lib/assets/bark/oak_color_1k.jpg', 'src/lib/assets/bark/oak_normal_1k.jpg']:
            data = tar.extractfile('package/' + member).read()
            (ROOT / Path(member).name).write_bytes(data)
    print('EZ Tree 1.1.0 verified')


if __name__ == '__main__':
    ROOT.mkdir(parents=True, exist_ok=True)
    for key in ('potted_plant_01', 'potted_plant_02', 'bark_debris_01', 'namaqualand_stones_01'):
        fetch_model(key)
    fetch_tree()
