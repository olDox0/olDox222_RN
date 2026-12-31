# -*- coding: utf-8 -*-
"""
Busca de um banco Hades para o ORN (contrato de engine/tools/thoth_bridge.py).

Pode ficar em qualquer pasta (no ORN, em engine\\tools); precisa RODAR na pasta
do Doxarchives (ORN_THOTH_CWD). Não altera nenhum arquivo nem o banco.
  entrada (stdin):  {"query": "...", "limit": 3}
  saída   (stdout): {"results": [{"title","path","passage","score","source"}]}

Teste:  echo {"query": "reverse list"} | python orn_thoth_api.py --db data\\thoth_sap.db

Limite conhecido: o índice só tem o título e as 300 primeiras palavras de cada
artigo. O trecho devolvido pode vir de qualquer parte dele, mas um artigo cujos
termos só aparecem depois disso não é encontrado.
"""
import argparse
import html
import json
import os
import re
import sqlite3
import sys
from html.parser import HTMLParser
from pathlib import Path

import zstandard as zstd

ROOT = Path.cwd()  # pasta do THOTH (ORN_THOTH_CWD), onde quer que este arquivo esteja
sys.path.insert(0, str(ROOT))

PASSAGE_CHARS = 500
TOKEN = re.compile(r"[A-Za-z0-9À-ÿ_]+")
STOPWORDS = frozenset("""
a an and are as at be by can could do does for from how i if in is it its me my of on or
should that the there this to use used using was what when where which who why will with
would you your
ao aos as com como da das de do dos e é em eu faço fazer me meu na nas no nos o os
ou para por porque pra qual quais quando que se um uma usar uso
""".split())


def terms_of(query: str) -> list[str]:
    words = [w.lower() for w in TOKEN.findall(query or "")]
    useful = [w for w in words if len(w) > 1 and w not in STOPWORDS]
    return list(dict.fromkeys(useful or words))[:10]


def stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s", "e"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def candidates(conn, terms: list[str], wanted: int) -> list[int]:
    """Primeiro exige todos os termos; se faltar resultado, aceita qualquer um."""
    ids: list[int] = []
    for joiner in (" AND ", " OR "):
        match = joiner.join('"%s"' % t for t in terms)
        rows = conn.execute(
            "SELECT rowid FROM articles_fts WHERE articles_fts MATCH ? "
            "ORDER BY bm25(articles_fts, 10.0, 1.0) LIMIT ?", (match, wanted)).fetchall()
        ids += [r[0] for r in rows if r[0] not in ids]
        if len(ids) >= wanted:
            break
    return ids[:wanted]


def tidy(text: str, title: str) -> str:
    """Tira legendas de imagem ⟦...⟧ e o título repetido no começo (gasta contexto à toa)."""
    text = re.sub(r"⟦[^⟧]*⟧", " ", text).strip()
    if title:
        head = re.escape(title) + r"(?!\S)\s*"
        repeated = re.match(rf"(?:{head}){{1,}}", text)
        if repeated and len(re.findall(head, repeated.group())) > 1:
            text = text[repeated.end():]
    return re.sub(r"[ \t]{2,}(?=\S)", " ", text) if "\n" not in text else text


class _Answers(HTMLParser):
    """Coleta o corpo de cada resposta de uma página Stack Exchange (formato sotoki)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.answers: list[dict] = []
        self.current: dict | None = None
        self.depth = 0      # <div> abertas dentro do corpo; 0 = fora do corpo
        self.quote = 0      # citações repetem a pergunta: ficam de fora
        self.kind = ""      # "code" ou "text"
        self.buffer: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag == "div":
            if self.depth:
                self.depth += 1
            elif "answer" in classes and "data-answerid" in a:
                score = a.get("data-score") or "0"
                self.current = {"accepted": "accepted-answer" in classes,
                                "score": int(score) if score.lstrip("-").isdigit() else 0,
                                "blocks": []}
                self.answers.append(self.current)
            elif "js-post-body" in classes and self.current is not None:
                self.depth = 1
        elif not self.depth:
            return
        elif tag == "blockquote":
            self.quote += 1
        elif tag in ("pre", "p", "li") and self.kind != "code":
            self._flush()
            self.kind = "code" if tag == "pre" else "text"

    def handle_endtag(self, tag):
        if not self.depth:
            return
        if tag == "div":
            self.depth -= 1
            if not self.depth:
                self._flush()
                self.current = None
        elif tag == "blockquote":
            self.quote = max(0, self.quote - 1)
        elif tag == "pre" or (tag in ("p", "li") and self.kind == "text"):
            self._flush()

    def handle_data(self, data):
        if self.depth and self.kind and not self.quote:
            self.buffer.append(data)

    def _flush(self):
        raw = "".join(self.buffer)
        if self.kind == "code":
            text = "\n".join(line.rstrip() for line in raw.strip("\n").splitlines())
        else:
            text = " ".join(raw.split())
        if text and self.current is not None:
            self.current["blocks"].append((self.kind, text))
        self.buffer, self.kind = [], ""


def _cut(text: str, room: int) -> str:
    """Corta em fim de linha (código) ou de palavra (texto)."""
    if len(text) <= room:
        return text
    head = text[: room + 1]
    end = max(head.rfind("\n"), -1)
    if end <= 0:
        end = head.rfind(" ")
    return text[: end if end > 0 else room].rstrip()


def answer_passage(content: str) -> str | None:
    """Trecho da melhor resposta. None: não é Stack Exchange. "": sem resposta útil."""
    if "js-post-body" not in content:
        return None
    parser = _Answers()
    # o PatternStore do THOTH pode deixar um <title> sem fechar no cabeçalho; sem este corte
    # o parser leria a página inteira como texto do título
    parser.feed(content[max(content.find("<body"), 0):])
    useful = [a for a in parser.answers if a["blocks"] and (a["accepted"] or a["score"] >= 0)]
    if not useful:
        return ""
    best = max(useful, key=lambda a: (a["accepted"], a["score"]))
    label = "Resposta aceita:" if best["accepted"] else "Resposta:"
    blocks = best["blocks"]
    room = PASSAGE_CHARS - len(label)
    keep = {}
    # o primeiro bloco de código tem prioridade, junto da frase que o apresenta
    first_code = next((i for i, (kind, _) in enumerate(blocks) if kind == "code"), None)
    priority = [first_code, first_code - 1] if first_code is not None else []
    priority += range(len(blocks))
    for i in priority:
        if i is None or i < 0 or i in keep or room <= 40:
            continue
        kind, text = blocks[i]
        limit = room - 1
        if i == first_code and first_code > 0:
            limit -= min(len(blocks[first_code - 1][1]) + 1, 160)  # sobra para a frase
        if kind == "text" and i == (first_code or 0) - 1:
            limit = room - 1
        piece = _cut(text, max(limit, 40))
        keep[i] = piece
        room -= len(piece) + 1
    return "\n".join([label] + [keep[i] for i in sorted(keep)])


CODE = "\x01"  # marca as linhas que vieram de <pre>: nelas a indentação fica


def plain_text(content: str) -> str:
    if not re.search(r"<(html|body|div|p|h[1-6]|table|ul|span|pre)\b", content, re.I):
        return content
    content = re.sub(r"(?is)<(script|style|title)\b.*?</\1\s*>|<!--.*?-->", " ", content)
    out = []
    for i, part in enumerate(re.split(r"(?is)<pre\b[^>]*>(.*?)</pre\s*>", content)):
        if i % 2:  # dentro de <pre>
            code = html.unescape(re.sub(r"<[^>]+>", "", part)).strip("\r\n")
            out.append("\n" + "\n".join(CODE + line.rstrip() for line in code.splitlines()) + "\n")
        else:      # fora dele, quebra de linha do HTML não significa nada
            part = " ".join(part.split())
            part = re.sub(r"(?i)</?(p|div|br|li|tr|h[1-6]|table|ul|ol)\b[^>]*>", "\n", part)
            out.append(html.unescape(re.sub(r"<[^>]+>", "", part)))
    return "".join(out)


def best_passage(text: str, terms: list[str]) -> tuple[str, int]:
    """Janela de linhas e frases, até PASSAGE_CHARS, que cobre mais termos da pergunta."""
    units: list[str] = []
    for line in text.split("\n"):
        if line.startswith(CODE):
            pieces = [line[1:]]
        else:
            pieces = [" ".join(p.split()) for p in re.split(r"(?<=[.!?])\s+", line)]
        for piece in pieces:
            while piece.strip():
                units.append(piece[:PASSAGE_CHARS])
                piece = piece[PASSAGE_CHARS:]
    patterns = [re.compile(r"\b" + re.escape(stem(t)), re.I) for t in terms]
    found = [[len(p.findall(u)) for p in patterns] for u in units]

    best, best_key = "", (-1, -1)
    for start in range(len(units)):
        end, size = start, 0
        while end < len(units) and size + len(units[end]) + (end > start) <= PASSAGE_CHARS:
            size += len(units[end]) + (end > start)
            end += 1
        columns = list(zip(*found[start:end]))
        key = (sum(1 for c in columns if any(c)), sum(map(sum, columns)))
        if key > best_key:
            best, best_key = "\n".join(units[start:end]), key
    return best, max(best_key[0], 0)


def is_index(passage: str) -> bool:
    """Sumário ou lista de links: muitas linhas curtas, sem frases nem código."""
    lines = [line for line in passage.split("\n") if line.strip()]
    if len(lines) < 6:
        return False
    content = sum(1 for line in lines
                  if len(line) > 80 or re.search(r"[.!?:;{}=]$|=|\w\(", line.rstrip()))
    return content / len(lines) < 0.15


def decompressor(dict_path: Path | None):
    if not dict_path:
        return zstd.ZstdDecompressor()
    return zstd.ZstdDecompressor(dict_data=zstd.ZstdCompressionDict(dict_path.read_bytes()))


def open_readonly(db: Path) -> sqlite3.Connection:
    return sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=5.0)


def dump(db: Path, dict_path: Path | None, query: str, out: Path) -> int:
    """Grava o conteúdo cru (como está no banco) do primeiro artigo da busca."""
    results = search(db, dict_path, query, 1)
    if not results:
        print("nenhum artigo para essa busca", file=sys.stderr)
        return 1
    from src.houses.thoth_engine.pattern_codec import decompress

    conn = open_readonly(db)
    try:
        blob = conn.execute("SELECT compressed_content FROM articles WHERE path = ?",
                            (results[0]["path"],)).fetchone()[0]
    finally:
        conn.close()
    content = decompress(blob, decompressor(dict_path))
    out.write_text(content, encoding="utf-8")
    print(f"{results[0]['path']}: {len(content)} caracteres gravados em {out}")
    return 0


def search(db: Path, dict_path: Path | None, query: str, limit: int) -> list[dict]:
    terms = terms_of(query)
    if not terms or limit <= 0:
        return []
    from src.houses.thoth_engine.pattern_codec import decompress

    dctx = decompressor(dict_path)
    conn = open_readonly(db)
    try:
        found, errors = [], []
        for order, rowid in enumerate(candidates(conn, terms, max(limit * 4, 30))):
            row = conn.execute("SELECT path, title, compressed_content FROM articles WHERE id = ?",
                               (rowid,)).fetchone()
            if not row:
                continue
            path, title, blob = row
            try:
                content = decompress(blob, dctx)
                passage = answer_passage(content)
                if passage is None:
                    passage, _ = best_passage(tidy(plain_text(content), title or ""), terms)
            except Exception as exc:  # noqa: BLE001 - um artigo ruim não derruba a busca
                errors.append(f"{path}: {exc}")
                continue
            if not passage:  # pergunta sem resposta não ajuda o modelo
                continue
            title = re.sub(r"\s+-\s+[\w ]+Stack Exchange$", "", title or "")
            # termo no título também conta para a ordem
            covered = sum(1 for t in terms
                          if re.search(r"\b" + re.escape(stem(t)), f"{title} {passage}", re.I))
            found.append((is_index(passage), -covered, order, title or "", path or "", passage))
    finally:
        conn.close()
    if errors:
        print(f"{len(errors)} artigo(s) ilegível(is), ex.: {errors[0]}", file=sys.stderr)
        if not found:
            raise SystemExit(f"nenhum artigo pôde ser lido (dicionário certo?): {errors[0]}")
    found.sort()
    top = found[:limit]
    return [{"title": title, "path": path, "passage": passage,
             "score": round(1.0 - i / len(top), 3), "source": db.stem}
            for i, (_, _, _, title, path, passage) in enumerate(top)]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--dict", dest="dict_path", help="dicionário .zdict (padrão: ao lado do banco)")
    ap.add_argument("--dump", metavar="BUSCA", help="grava o artigo cru do 1º resultado em --out")
    ap.add_argument("--out", default="artigo.txt")
    args = ap.parse_args()

    db = Path(args.db)
    if not db.is_file():  # sqlite criaria um banco vazio
        print(f"banco não encontrado: {db.resolve()}", file=sys.stderr)
        return 2
    if args.dict_path:
        dict_path = Path(args.dict_path)
    else:
        near = sorted(db.parent.glob("*.zdict")) or sorted((db.parent / "dicts").glob("*.zdict"))
        dict_path = near[0] if near else None
    patterns = db.parent / "thoth_patterns.ptst"
    if patterns.is_file():
        os.environ.setdefault("THOTH_PATTERN_STORE", str(patterns.resolve()))

    if args.dump:
        return dump(db, dict_path, args.dump, Path(args.out))

    request = json.loads(sys.stdin.buffer.read().decode("utf-8-sig") or "{}")
    real_stdout, sys.stdout = sys.stdout, sys.stderr  # avisos do THOTH não sujam o JSON
    results = search(db, dict_path, str(request.get("query", "")), int(request.get("limit", 3)))
    sys.stdout = real_stdout
    sys.stdout.buffer.write(json.dumps({"results": results}, ensure_ascii=False).encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
