"""Reconstruct the exact signed Android build using only the two verified inputs."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent
BASE='a76dbe9e6bb6cea4e4c76cc81e4f72725ef497ba2d6366323ce60016faca6d59'
OUTPUT='802e4d15c32c8a8fc62eaa843df5404c11dd0fc957bc92c5ebccfa0f832956bc'
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as src:
        for data in iter(lambda:src.read(1048576),b''):h.update(data)
    return h.hexdigest()
def main(src,output):
    if digest(src)!=BASE:raise ValueError('0.3.15 APK SHA-256 mismatch')
    ranges=json.loads((HERE/'ranges.json').read_bytes())
    with output.open('xb') as dst,src.open('rb') as old,(HERE/'blocks.bin').open('rb') as data:
        for at,start,size in ranges:
            if at<dst.tell() or start<0 or size<=0:raise ValueError('Invalid range')
            dst.write(data.read(at-dst.tell()))
            old.seek(start)
            while size:
                buf=old.read(min(size,1048576))
                if not buf:raise ValueError('Short read')
                dst.write(buf)
                size-=len(buf)
        dst.write(data.read())
    if digest(output)!=OUTPUT:raise ValueError('Reconstructed file hash mismatch, do not install')
    print('PASS',OUTPUT,output.name)
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
