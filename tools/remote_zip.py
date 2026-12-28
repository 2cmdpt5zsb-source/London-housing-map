"""Read single files out of a large zip on the web without downloading all of it (uses HTTP range requests through curl)."""
import io, subprocess, zipfile
class Remote(io.RawIOBase):
    def __init__(self, url, size, block=4 << 20): self.url, self.size, self.pos, self.block, self.cache = url, size, 0, block, {}
    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.pos
    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off; return self.pos
    def _get(self, a, b):
        for _ in range(4):
            r = subprocess.run(["curl", "-sS", "-L", "-m", "600", "-r", f"{a}-{b - 1}", self.url], capture_output=True)
            if len(r.stdout) == b - a: return r.stdout
        raise IOError(f"range {a}-{b} failed")
    def read(self, n=-1):
        if n < 0: n = self.size - self.pos
        n = min(n, self.size - self.pos); out = b""
        while n > 0:
            i = self.pos // self.block
            if i not in self.cache:
                if len(self.cache) > 6: self.cache.pop(next(iter(self.cache)))
                self.cache[i] = self._get(i * self.block, min((i + 1) * self.block, self.size))
            o = self.pos - i * self.block; piece = self.cache[i][o:o + n]; out += piece; self.pos += len(piece); n -= len(piece)
        return out
    def readinto(self, b): d = self.read(len(b)); b[:len(d)] = d; return len(d)
def open_zip(url, size): return zipfile.ZipFile(io.BufferedReader(Remote(url, size), 1 << 20))
