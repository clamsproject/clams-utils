"""
Downloader for gold files and batch files from the aapb-annotations
repository, or from any directory in a public GitHub repository.

The directory listing comes from the Git trees API of GitHub
(https://docs.github.com/en/rest/git/trees). Unauthenticated requests to
the API are limited to 60 per hour; set the ``GITHUB_TOKEN`` environment
variable to use a higher limit. File contents are downloaded from
``raw.githubusercontent.com``, which does not count against that limit, over
one connection. Requests that fail with HTTP 429 (too many requests) or a
server error are retried a few times with increasing delays.
"""

import os
import tempfile
from urllib.parse import quote, urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

API_URL = 'https://api.github.com'
RAW_URL = 'https://raw.githubusercontent.com'
# delays of 1, 2, 4, 8 and 16 seconds; Retry-After is not followed, as its
# value can be up to an hour for the API rate limit
RETRY = Retry(total=5, backoff_factor=1,
              status_forcelist=(429, 500, 502, 503, 504),
              allowed_methods=('GET',), respect_retry_after_header=False,
              raise_on_status=False)


def new_session() -> requests.Session:
    """
    Create a session that reuses connections and retries failed requests.
    """
    session = requests.Session()
    session.mount('https://', HTTPAdapter(max_retries=RETRY))
    return session


def download_golds(gold_dir_url, output_folder=None):
    """
    Download gold files from the aapb-annotations repository and save them to a
    local directory. If no output folder is given then the files are saved to a
    temporary directory. Returns the name of the local directory.
    """
    return download_files(gold_dir_url, output_folder)


def download_batches(batch_dir_url, output_folder=None):
    """
    Download batch files from the aapb-annotations repository and save them to a
    local directory. If no output folder is given then the files are saved to a
    temporary directory. Returns the name of the local directory.
    """
    return download_files(batch_dir_url, output_folder, suffix='.txt')


def download_files(url: str, output_folder=None, suffix=None) -> str:
    """
    Download the files in a GitHub directory and save them to a local
    directory. Subdirectories are not downloaded. If no output folder is given
    then the files are saved to a temporary directory. Returns the name of the
    local directory. The suffix parameter allows the caller to specify whether
    files need to have a particular suffix.

    :param url: URL of a directory on GitHub, in the form of
        ``https://github.com/<owner>/<repo>/tree/<ref>/<path>``, where
        ``<ref>`` is a branch, a tag or a commit
    """
    if output_folder is None:
        output_folder = tempfile.mkdtemp()
    os.makedirs(output_folder, exist_ok=True)
    if os.listdir(output_folder):
        raise Exception(
            f"The folder '{output_folder}' already exists and is not empty")

    session = new_session()
    owner, repo, ref, path, file_names = list_directory(url, session)
    if suffix is not None:
        file_names = [name for name in file_names if name.endswith(suffix)]

    for name in file_names:
        raw_url = '/'.join(
            (RAW_URL, owner, repo, quote(ref), quote(f'{path}/{name}')))
        response = session.get(raw_url)
        response.raise_for_status()
        with open(os.path.join(output_folder, name), 'wb') as file:
            file.write(response.content)
    return output_folder


def parse_tree_url(url: str):
    """
    Split a GitHub directory URL into the owner, the repository name, and the
    parts after ``tree/``. The parts hold the ref followed by the directory
    path; a ref can contain slashes, so the split between the two is left to
    the caller.
    """
    parsed = urlparse(url)
    parts = [p for p in parsed.path.split('/') if p]
    if (parsed.netloc not in ('github.com', 'www.github.com')
            or len(parts) < 5 or parts[2] != 'tree'):
        raise ValueError(
            f"Not a URL to a directory in a GitHub repository: {url} . "
            "Expected https://github.com/<owner>/<repo>/tree/<ref>/<path>")
    return parts[0], parts[1], parts[3:]


def list_directory(url: str, session: requests.Session = None):
    """
    List the files (not the subdirectories) in a GitHub directory with the Git
    trees API. Returns a tuple of the owner, the repository name, the ref, the
    directory path, and the list of file names. A new session is created if
    none is given.
    """
    if session is None:
        session = new_session()
    owner, repo, rest = parse_tree_url(url)
    headers = {'Accept': 'application/vnd.github+json'}
    if os.environ.get('GITHUB_TOKEN'):
        headers['Authorization'] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    # try the shortest ref first, as most refs have no slash
    for i in range(1, len(rest)):
        ref, path = '/'.join(rest[:i]), '/'.join(rest[i:])
        response = session.get(
            f'{API_URL}/repos/{owner}/{repo}/git/trees/'
            f'{quote(ref)}:{quote(path)}',
            headers=headers)
        if response.status_code == 404:
            continue
        response.raise_for_status()
        tree = response.json()
        if tree['truncated']:
            raise Exception(
                f"The listing of {url} is truncated by GitHub; the directory "
                "has too many entries to download with this module.")
        names = [entry['path'] for entry in tree['tree']
                 if entry['type'] == 'blob']
        return owner, repo, ref, path, names
    raise ValueError(f"Directory not found on GitHub: {url}")


def prep_argparser(subparsers):
    """
    Prepare the argument parser for the goldretriever command.
    """
    goldretriever_parser = subparsers.add_parser(
        __name__.split('.')[-1],
        description="Download 'gold' release files from a GitHub repository.",
        help="Download 'gold' release files from a GitHub repository.")
    goldretriever_parser.add_argument("gold_dir_url", help="URL to a directory in a GitHub repository")
    goldretriever_parser.add_argument("-o", "--output-folder", dest="folder_name", help="local folder to store the downloaded files")
    goldretriever_parser.set_defaults(func=main)


def main(args):
    """
    Main function for the goldretriever command.
    """
    folder = download_golds(args.gold_dir_url, args.folder_name)
    print(f"Downloaded files to: {folder}")
