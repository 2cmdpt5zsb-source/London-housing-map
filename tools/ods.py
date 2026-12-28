"""Minimal reader for OpenDocument spreadsheets (.ods): returns {sheet name: rows of cell text}. Standard library only."""
import zipfile, xml.etree.ElementTree as ET
T = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"; O = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"; X = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
def read(path, max_cols=80):
    out = {}
    root = ET.fromstring(zipfile.ZipFile(path).read("content.xml"))
    for sh in root.iter(T + "table"):
        rows = []
        for r in sh.iter(T + "table-row"):
            cells = []
            for c in r:
                if not c.tag.startswith(T + "table-cell") and not c.tag.startswith(T + "covered-table-cell"): continue
                rep = int(c.get(T + "number-columns-repeated", "1"))
                v = c.get(O + "value") if c.get(O + "value-type") in ("float", "currency", "percentage") else " ".join("".join(p.itertext()) for p in c.iter(X + "p"))
                cells.extend([v or ""] * min(rep, max_cols - len(cells)))
                if len(cells) >= max_cols: break
            n = int(r.get(T + "number-rows-repeated", "1"))
            if any(cells): rows.extend([cells] * min(n, 3))
        out[sh.get(T + "name")] = rows
    return out
