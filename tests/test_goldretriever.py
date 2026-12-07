"""
Tests of the gold retriever. All tests but the URL parsing ones send
requests to GitHub (four requests to the trees API in total).
"""
import os

import pytest

from clams_utils.aapb import goldretriever

REPO = 'https://github.com/clamsproject/aapb-annotations'
# a fixed commit of aapb-annotations, so the expected counts do not change
COMMIT = '935902ddf1f9f278f68b5a4b5eff80f564429348'


def test_parse_tree_url():
    owner, repo, rest = goldretriever.parse_tree_url(
        f'{REPO}/tree/main/projects/newshour-chyron/golds/')
    assert (owner, repo) == ('clamsproject', 'aapb-annotations')
    assert rest == ['main', 'projects', 'newshour-chyron', 'golds']


@pytest.mark.parametrize('url', [
    f'{REPO}/blob/main/batches/README.md',
    f'{REPO}/tree/main',
    'https://gitlab.com/clamsproject/aapb-annotations/tree/main/batches',
])
def test_parse_tree_url_rejects(url):
    with pytest.raises(ValueError):
        goldretriever.parse_tree_url(url)


def test_list_directory_beyond_1000_files():
    *_, names = goldretriever.list_directory(
        f'{REPO}/tree/{COMMIT}/projects/scene-recognition/golds')
    assert len(names) == 3447


def test_list_directory_not_found():
    with pytest.raises(ValueError):
        goldretriever.list_directory(f'{REPO}/tree/{COMMIT}/no-such-dir')


def test_download_batches(tmp_path):
    folder = goldretriever.download_batches(
        f'{REPO}/tree/{COMMIT}/batches', str(tmp_path / 'batches'))
    names = os.listdir(folder)
    assert len(names) == 27
    assert all(name.endswith('.txt') for name in names)
    with open(os.path.join(folder, 'hi-chy-hi-pre-2000.txt')) as f:
        assert 'cpb-aacip-' in f.read()


def test_download_into_non_empty_folder(tmp_path):
    (tmp_path / 'existing.txt').write_text('')
    with pytest.raises(Exception, match='not empty'):
        goldretriever.download_batches(
            f'{REPO}/tree/{COMMIT}/batches', str(tmp_path))
