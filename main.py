"""Fastest run-length encoder.

Reads one line of lowercase letters from the single file in the input
directory and writes its run-length encoding (aaabbc -> a3b2c1) to the
matching file in the output directory.

Strategy, chosen from a sample of the input because the hidden tests
mix very different shapes:
- every run of length 1: interleave the letters with '1' by slice
  assignment, all in C;
- almost every run of length 1: build a run-start selector with
  big-integer arithmetic (xor of the data with itself shifted by one
  byte is zero exactly inside a run), take the run letters with
  itertools.compress and the run lengths from splitting the selector;
- a few very long runs among short ones: locate the long runs in the
  selector and encode only the short stretches byte by byte;
- otherwise a tight byte loop, which beats groupby/regex here because
  most runs are short and it allocates nothing per run.
"""
from itertools import compress
from os import environ, listdir

# Selector table: 0 stays 0 (inside a run), anything else becomes 1.
_SEL = bytes(0 if i == 0 else 1 for i in range(256))
# Segment length (run length minus 1) to its digit; ':' marks a run of
# 10 or more, fixed up afterwards.
_DIG = bytes(i + 49 if i < 9 else 58 for i in range(256))
_LONG = b"\x00" * 63


def _plain(data):
    out = bytearray()
    append = out.append
    prev = data[0]
    count = 1
    for ch in data[1:]:
        if ch == prev:
            count += 1
        else:
            append(prev)
            if count < 10:
                append(48 + count)
            else:
                out += str(count).encode()
            prev = ch
            count = 1
    append(prev)
    if count < 10:
        append(48 + count)
    else:
        out += str(count).encode()
    return bytes(out)


def _selector(data):
    # Byte i of the xor is data[i] ^ data[i+1]: zero exactly when the
    # run continues.  Shifted by one, that gives 1 at each run start.
    n = len(data)
    x = int.from_bytes(data, "little")
    return b"\x01" + (x ^ (x >> 8)).to_bytes(n, "little")[:-1].translate(_SEL)


def _segmented(data, sel):
    n = len(data)
    parts = []
    append = parts.append
    find = sel.find
    pos = 0
    while True:
        zero = find(_LONG, pos)
        if zero < 0:
            break
        start = zero - 1
        end = find(b"\x01", zero)
        if end < 0:
            end = n
        if start > pos:
            append(_plain(data[pos:start]))
        append(data[start:start + 1] + str(end - start).encode())
        pos = end
    if pos < n:
        append(_plain(data[pos:]))
    return b"".join(parts)


def encode(data):
    n = len(data)
    if n <= 4096:
        return _plain(data) if n else b""
    sample = data[:65536]
    sel_sample = _selector(sample)
    runs_sample = sel_sample.count(1)
    if runs_sample == 1:
        if data == data[:1] * n:
            return data[:1] + str(n).encode()
        return _segmented(data, _selector(data))
    if runs_sample > 0.9 * len(sample):
        x = int.from_bytes(data, "little")
        y = (x ^ (x >> 8)).to_bytes(n, "little")
        if b"\x00" not in y[:-1]:
            out = bytearray(2 * n)
            out[0::2] = data
            out[1::2] = b"1" * n
            return bytes(out)
        sel = b"\x01" + y[:-1].translate(_SEL)
        if b"\x00" * 256 in sel:
            return _plain(data)
        letters = bytes(compress(data, sel))
        segments = sel.split(b"\x01")
        digits = bytes(map(len, segments)).translate(_DIG)[1:]
        out = bytearray(2 * len(letters))
        out[0::2] = letters
        out[1::2] = digits
        if 58 in digits:
            counts = list(map(len, segments))
            parts = []
            pos = 0
            for i, seg_len in enumerate(counts[1:]):
                if seg_len >= 9:
                    parts.append(bytes(out[pos:2 * i]))
                    parts.append(letters[i:i + 1] + str(seg_len + 1).encode())
                    pos = 2 * i + 2
            parts.append(bytes(out[pos:]))
            return b"".join(parts)
        return bytes(out)
    sel = _selector(data)
    if _LONG in sel:
        return _segmented(data, sel)
    return _plain(data)


def main():
    in_dir = environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    name = listdir(in_dir)[0]
    with open(in_dir + "/" + name, "rb") as f:
        data = f.read()
    if data[-1:] in (b"\n", b"\r"):
        data = data.rstrip(b"\r\n")
    out_name = name[:-3] + ".out" if name.endswith(".in") else name + ".out"
    with open(out_dir + "/" + out_name, "wb") as f:
        f.write(encode(data))


main()
