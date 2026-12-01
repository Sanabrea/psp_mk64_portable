#!/usr/bin/env python3
"""Convert a Mario Kart 64 ROM in any byte order (.z64 / .v64 / .n64) to the
big-endian .z64 the build expects, and check it against mk64.us.sha1.

usage: tools/psp/rom_to_z64.py "Mario Kart 64 (USA).n64" baserom.us.z64
"""
import hashlib, sys

def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    data = open(sys.argv[1], 'rb').read()
    magic = data[:4].hex()
    if magic == '80371240':    # .z64, already big-endian
        out = data
    elif magic == '37804012':  # .v64, byte-swapped pairs
        out = b''.join(data[i:i + 2][::-1] for i in range(0, len(data), 2))
    elif magic == '40123780':  # .n64, little-endian words
        out = b''.join(data[i:i + 4][::-1] for i in range(0, len(data), 4))
    else:
        sys.exit('not an N64 ROM (header %s)' % magic)
    open(sys.argv[2], 'wb').write(out)
    want = open('mk64.us.sha1').read().split()[0]
    got = hashlib.sha1(out).hexdigest()
    print('%s: %s' % (sys.argv[2], 'SHA-1 matches the USA ROM' if got == want else 'SHA-1 %s does NOT match %s' % (got, want)))
    sys.exit(0 if got == want else 1)

if __name__ == '__main__':
    main()
