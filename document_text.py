"""On-demand local document extraction for the vision panel."""
from pathlib import Path
from xml.etree.ElementTree import fromstring
from zipfile import ZipFile


def extract(path):
    path = Path(path)
    if path.stat().st_size > 30 * 1024 * 1024:
        raise ValueError("O limite por documento é 30 MiB.")
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(path)
        pages = []
        for n,page in enumerate(reader.pages[:12],1):
            pages.append(f"Página {n}\n{(page.extract_text() or '')[:9000]}")
        text = "\n".join(pages)
        if not any(ch.isalpha() for ch in "".join(p.partition("\n")[2] for p in pages)):
            raise ValueError("O PDF não contém texto extraível nas primeiras 12 páginas. Use uma imagem da página para leitura visual.")
    elif suffix == ".docx":
        with ZipFile(path) as package:
            info = package.getinfo("word/document.xml")
            if info.file_size > 12*1024*1024:
                raise ValueError("O XML do documento excede 12 MiB.")
            root = fromstring(package.read(info))
        text = "\n".join(el.text or "" for el in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"))
    else:
        with path.open(encoding="utf-8-sig") as f:
            text = f.read(9000)
    return text[:9000]

