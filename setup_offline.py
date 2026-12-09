"""Install the pinned, checksum-verified Windows x64 engine and multilingual model."""
import argparse
import hashlib
import os
from pathlib import Path
import platform
import shutil
import tempfile
import urllib.request
import zipfile
from engine import OFFLINE, ROOT, executable, model

CLI_ASSET = "https://github.com/ggml-org/whisper.cpp/releases/download/v1.8.3/whisper-bin-x64.zip"
CLI_HASH = "d824b1e37599f882b396e73f1ee0bfd5d0529f700314c48311dcbd00b803321d"
MODEL_ASSET = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base-q5_1.bin"
MODEL_HASH = "422f1ae452ade6f30a004d7e5c6a43195e4433bc370bf23fac9cc591f01a8898"

def copy_and_check(target, url, digest, limit, source=None):
    current=hashlib.sha256()
    size=0
    handle=source.open("rb") if source else urllib.request.urlopen(url,timeout=45)
    with handle,target.open("wb") as out:
        while part:=handle.read(1024*1024):
            size+=len(part)
            if size>limit: raise RuntimeError("Downloaded file was larger than expected.")
            out.write(part);current.update(part)
    if current.hexdigest()!=digest:
        raise RuntimeError("The file checksum did not match. Nothing from that file was installed.")

def install_bin(path):
    dest=OFFLINE/"bin"
    with zipfile.ZipFile(path) as archive, tempfile.TemporaryDirectory(dir=OFFLINE) as temp_name:
        temp=Path(temp_name);seen=set()
        for info in archive.infolist():
            if info.is_dir(): continue
            flat=Path(info.filename.replace("\\","/")).name
            if (Path(flat).suffix.casefold() not in (".exe",".dll") or flat.casefold() in seen or
                info.file_size>24*1024*1024 or not all(x.isalnum() or x in "._-" for x in flat)): continue
            with archive.open(info) as src,(temp/flat).open("wb") as out:
                shutil.copyfileobj(src,out)
            seen.add(flat.casefold())
        if "whisper-cli.exe" not in seen:
            raise RuntimeError("The archive did not contain whisper-cli.exe.")
        dest.mkdir(exist_ok=True)
        for file in temp.iterdir():
            file.replace(dest/file.name)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli-zip",type=Path,help="Use a manually downloaded official Windows ZIP.")
    parser.add_argument("--model-file",type=Path,help="Use a manually downloaded model file.")
    args=parser.parse_args()
    OFFLINE.mkdir(exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=OFFLINE) as temp_name:
            temp=Path(temp_name)
            if os.name=="nt" and platform.machine().lower() in ("amd64","x86_64") and not executable():
                print("Getting the free Windows x64 speech engine…",flush=True)
                copy_and_check(temp/"cli.zip",CLI_ASSET,CLI_HASH,24*1024*1024,args.cli_zip)
                install_bin(temp/"cli.zip")
            elif not executable():
                print("Install whisper-cli from github.com/ggml-org/whisper.cpp for your OS and put it on PATH or set WORDSTREAM_WHISPER to its location.",flush=True)
            if not model():
                print("Getting the free multilingual model (about 60 MB)…",flush=True)
                copy_and_check(temp/"model.bin",MODEL_ASSET,MODEL_HASH,80*1024*1024,args.model_file)
                (temp/"model.bin").replace(OFFLINE/"ggml-base-q5_1.bin")
        if not executable() or not model():
            print("Setup still needs a local whisper-cli executable.",flush=True)
            raise SystemExit(1)
        print(f"Offline mode is ready to try. Start {ROOT/'server.py'} and reload the app.",flush=True)
    except (OSError,RuntimeError,zipfile.BadZipFile) as e:
        print(f"Setup did not finish: {e}",flush=True)
        print("If your downloads are blocked, see the verified manual-download option in README.md.",flush=True)
        raise SystemExit(1)

if __name__=="__main__": main()
