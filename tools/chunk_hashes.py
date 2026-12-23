"""MD5 of every 4 MB chunk of a file, one per line: python3 chunk_hashes.py <image> <out.txt>

Reading a big file on the Windows drive (/mnt/c) from WSL sometimes fails with "Cannot allocate memory"
when the page cache is full; that read is retried a few times before giving up.
"""
import errno
import hashlib
import sys
import time

CH = 4 * 1024 * 1024


def read_chunk(f, pos, tries=6):
    for i in range(tries):
        try:
            f.seek(pos)
            return f.read(CH)
        except OSError as e:
            if e.errno != errno.ENOMEM or i == tries - 1:
                raise
            time.sleep(1 + i)


with open(sys.argv[1], "rb") as f, open(sys.argv[2], "w") as o:
    pos = 0
    while True:
        b = read_chunk(f, pos)
        if not b:
            break
        o.write(hashlib.md5(b).hexdigest() + "\n")
        pos += len(b)
