#!/usr/bin/env python3
"""Guild reference acquisition — Python 3.10+, standard library, no credentials."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import time
import uuid
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = Path(__file__).with_name("guild_reference_catalog.json")
API = "https://www.ebi.ac.uk/europepmc/webservices/rest"
AGENT = "GuildReferenceCollector/1.0 (local research; respects robots.txt)"
VERSION = "1.0.0"


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def atomic(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        tmp.write_bytes(data)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def json_file(path, obj):
    atomic(path, (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def safe_https(url, hosts):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in hosts or p.username or p.password or p.port not in (None, 443):
        raise ValueError(f"URL refusée (HTTPS/hôte non autorisé): {url}")
    return url


class Redirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, hosts, check):
        self.hosts = hosts
        self.check = check

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        safe_https(newurl, self.hosts)
        self.check(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Client:
    def __init__(self, hosts, delay=1.5, timeout=35):
        self.hosts, self.delay, self.timeout = hosts, delay, timeout
        self.last = {}
        self.robots = {}
        self.raw_opener = urllib.request.build_opener(Redirects(hosts, self.pace))
        self.opener = urllib.request.build_opener(Redirects(hosts, self.redirect_check))

    def pace(self, url):
        host = urllib.parse.urlsplit(url).hostname
        wait = self.delay - (time.monotonic() - self.last.get(host, -1000))
        if wait > 0:
            time.sleep(wait)
        self.last[host] = time.monotonic()

    def robot_check(self, url):
        # The documented REST endpoints are intended for programmatic access.
        if url.startswith(API + "/"):
            return
        p = urllib.parse.urlsplit(url)
        origin = f"https://{p.netloc}"
        if origin not in self.robots:
            robot_url = origin + "/robots.txt"
            try:
                self.pace(robot_url)
                req = urllib.request.Request(robot_url, headers={"User-Agent": AGENT})
                with self.raw_opener.open(req, timeout=self.timeout) as response:
                    payload = response.read(512 * 1024 + 1)
                    if len(payload) > 512 * 1024:
                        raise ValueError("robots.txt trop volumineux")
                robot = urllib.robotparser.RobotFileParser()
                robot.parse(payload.decode("utf-8", "replace").splitlines())
                self.robots[origin] = robot
            except urllib.error.HTTPError as e:
                if e.code in (404, 410):
                    self.robots[origin] = None
                else:
                    raise RuntimeError(f"robots.txt inaccessible ({e.code}); arrêt prudent") from e
        rules = self.robots[origin]
        if rules is not None:
            if not rules.can_fetch(AGENT, url):
                raise PermissionError(f"robots.txt interdit {url}")
            wait = rules.crawl_delay(AGENT) or rules.crawl_delay("*")
            if wait is not None:
                self.delay = max(self.delay, wait)

    def redirect_check(self, url):
        self.robot_check(url)
        self.pace(url)

    def get(self, url, max_bytes, accept):
        safe_https(url, self.hosts)
        self.robot_check(url)
        for attempt in range(3):
            self.pace(url)
            req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": accept})
            try:
                with self.opener.open(req, timeout=self.timeout) as res:
                    final = safe_https(res.geturl(), self.hosts)
                    length = res.headers.get("Content-Length")
                    if length and int(length) > max_bytes:
                        raise ValueError("Taille supérieure à la limite")
                    data = res.read(max_bytes + 1)
                    if len(data) > max_bytes:
                        raise ValueError("Taille supérieure à la limite")
                    return data, final, res.headers.get("Content-Type", ""), {
                        k: res.headers.get(k) for k in ("ETag", "Last-Modified") if res.headers.get(k)
                    }
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504) or attempt == 2:
                    raise
                retry = e.headers.get("Retry-After", "")
                # Do not retry if the server requests a wait longer than our bound.
                if retry and not retry.isdigit():
                    raise
                if retry and int(retry) > 60:
                    raise
                time.sleep(max(2 ** (attempt + 1), int(retry or 0)))
            except (urllib.error.URLError, TimeoutError):
                if attempt == 2:
                    raise
                time.sleep(2 ** (attempt + 1))
        raise RuntimeError("Téléchargement non abouti")


def validate_pdf(data):
    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-4096:]:
        raise ValueError("Réponse non PDF ou PDF incomplet (aucune page HTML enregistrée comme PDF)")


def xml_info(data, pmcid):
    # A bounded JATS document; no external entity expansion or DTD processing.
    if re.search(br"<!ENTITY\s", data, flags=re.I):
        raise ValueError("Déclaration d’entité XML refusée")
    root = ET.fromstring(data)
    if root.tag.rsplit("}", 1)[-1] not in ("article", "article-set", "pmc-articleset"):
        raise ValueError("Réponse non JATS")
    article = next((e for e in root.iter() if e.tag.rsplit("}", 1)[-1] == "article"), None)
    if article is None or not any(e.tag.rsplit("}", 1)[-1] == "body" for e in article.iter()):
        raise ValueError("Texte intégral absent")
    ids = [str(e.text or "").strip().upper() for e in article.iter()
           if e.tag.rsplit("}", 1)[-1] == "article-id" and e.get("pub-id-type") in ("pmc", "pmcid")]
    if ids and pmcid.upper() not in [i if i.startswith("PMC") else "PMC" + i for i in ids]:
        raise ValueError("Identifiant PMC de la réponse inattendu")
    licenses = []
    for e in article.iter():
        if e.tag.rsplit("}", 1)[-1] == "license":
            text = " ".join(" ".join(e.itertext()).split())[:2000]
            href = e.get("{http://www.w3.org/1999/xlink}href", "")
            licenses.append({"text": text, "url": href})
    return licenses


def store_blob(dest, content, ext):
    digest = hashlib.sha256(content).hexdigest()
    path = dest / "objects" / digest[:2] / digest / ("document." + ext)
    if path.exists():
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Objet local corrompu: {path}")
        status = "unchanged"
    else:
        atomic(path, content)
        status = "downloaded"
    return {"path": path.relative_to(dest).as_posix(), "sha256": digest,
            "bytes": len(content), "format": ext, "status": status}


def aliases(item):
    tokens = []
    for field in ("doi", "pmcid", "pmid"):
        value = str(item.get(field) or "").strip().lower()
        if value:
            tokens.append(f"{field}:{value}")
    source, uid = item.get("epmc_source"), item.get("epmc_id")
    if source and uid:
        tokens.append(f"epmc:{source}:{uid}")
    return tokens


def merge_record(records, index, record):
    # Merge overlapping identifiers, including a bridge across two prior records.
    matched = list(dict.fromkeys(index[a] for a in aliases(record) if a in index))
    if not matched:
        rid = record["id"]
        if rid in records:
            raise ValueError(f"Identifiant dupliqué: {rid}")
        records[rid] = record
    else:
        rid = matched[0]
        base = records[rid]
        for other in matched[1:] + [None]:
            incoming = records[other] if other is not None else record
            base["topics"] = sorted(set(base.get("topics", [])) | set(incoming.get("topics", [])))
            base["queries"] = sorted(set(base.get("queries", [])) | set(incoming.get("queries", [])))
            for k, value in incoming.items():
                if not base.get(k) and value:
                    base[k] = value
            if other is not None:
                for alias, target in list(index.items()):
                    if target == other:
                        index[alias] = rid
                del records[other]
        if record.get("open_access"):
            base["open_access"] = True
    for alias in aliases(record) + aliases(records[rid]):
        index[alias] = rid


def discovery_record(r, topic, query):
    source, uid = str(r.get("source") or ""), str(r.get("id") or "")
    if not source or not uid or not r.get("title"):
        return None
    pmcid = str(r.get("pmcid") or "").upper()
    if not re.fullmatch(r"PMC\d+", pmcid):
        pmcid = ""
    doi = str(r.get("doi") or "").strip()
    ident = hashlib.sha256(f"{source}:{uid}".encode()).hexdigest()[:20]
    url = "https://europepmc.org/article/" + urllib.parse.quote(source, safe="") + "/" + urllib.parse.quote(uid, safe="")
    return {
        "id": "epmc-" + ident, "title": str(r["title"]), "author": str(r.get("authorString") or ""),
        "year": str(r.get("pubYear") or ""), "lang": str(r.get("language") or "unknown"),
        "jurisdiction": "unknown", "topics": [topic], "type": "article", "url": url,
        "doi": doi, "pmcid": pmcid, "pmid": (uid if source == "MED" else str(r.get("pmid") or "")),
        "epmc_source": source, "epmc_id": uid, "journal": str(r.get("journalTitle") or (r.get("journalInfo") or {}).get("journal", {}).get("title") or ""),
        "open_access": r.get("isOpenAccess") == "Y",
        "rights": "Europe PMC: indicateur d’accès libre; licence JATS à examiner. Notice sinon.",
        "queries": [query], "selection": "candidate-not-reviewed",
        "publication_type": (r.get("pubTypeList") or {}).get("pubType", []),
        "retraction_flag": any("retract" in str(t).lower() for t in (r.get("pubTypeList") or {}).get("pubType", [])),
        "metadata_source": "Europe PMC", "retrieved_at": utc(),
    }


def query_api(client, query, size):
    url = API + "/search?" + urllib.parse.urlencode({
        "query": query, "format": "json", "resultType": "core", "pageSize": size
    })
    data, final, _, _ = client.get(url, 20 * 1024 * 1024, "application/json")
    response = json.loads(data)
    result = response.get("resultList", {}).get("result", [])
    if not isinstance(result, list):
        raise ValueError("Réponse Europe PMC inattendue")
    return result, response.get("hitCount"), final


def acquire(client, dest, item, url, kind, max_bytes):
    data, final, content_type, headers = client.get(url, max_bytes, "application/pdf" if kind == "pdf" else "application/xml,text/xml")
    if kind == "pdf":
        validate_pdf(data)
        license_info = []
    else:
        license_info = xml_info(data, item["pmcid"])
    out = store_blob(dest, data, kind)
    out.update({"retrieved_at": utc(), "requested_url": url, "final_url": final,
                "content_type": content_type, "http_validators": headers, "license_info": license_info})
    return out


def csv_cell(value):
    s = str(value or "")
    # Neutralize potential spreadsheet formulas from external metadata.
    return "'" + s if s.lstrip().startswith(("=", "+", "-", "@")) else s


def exports(run, receipt):
    json_file(run / "catalog.json", receipt)
    fields = ["id", "title", "author", "year", "lang", "jurisdiction", "type", "topics",
              "doi", "pmcid", "url", "rights", "status", "path", "sha256", "error"]
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    for item in receipt["records"]:
        doc = item.get("document") or {}
        row = {k: item.get(k, "") for k in fields}
        row.update(topics="; ".join(item.get("topics", [])), status=item["status"], path=doc.get("path", ""), sha256=doc.get("sha256", ""))
        writer.writerow({k: csv_cell(v) for k, v in row.items()})
    atomic(run / "catalog.csv", buf.getvalue().encode("utf-8-sig"))
    lines = ["# Guild — index de références candidates", "", f"Collecte : {receipt['created_at']}", "",
             "**Aucun document n’est automatiquement validé, admis ou redistribué.**", "",
             "Les chemins d’objets sont relatifs à la racine des données.", ""]
    for item in receipt["records"]:
        title = str(item["title"]).replace("\n", " ").replace("[", "\\[").replace("]", "\\]")
        lines += [f"- **{title}** — {item.get('author','')} ({item.get('year','')})",
                  f"  - {item['status']} · {', '.join(item.get('topics', []))} · <{item['url']}>"]
        if item.get("document"):
            lines.append(f"  - Fichier : `{item['document']['path']}`")
        if item.get("error"):
            lines.append(f"  - Erreur : {item['error']}")
    atomic(run / "INDEX.md", ("\n".join(lines) + "\n").encode("utf-8"))


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ids", nargs="*", help="Identifiants du catalogue; sans ID, toutes les sources")
    p.add_argument("--catalog", type=Path, default=CATALOG)
    p.add_argument("--dest", type=Path, default=ROOT / "guild-reference-data")
    p.add_argument("--list", action="store_true", help="Catalogue et thèmes sans aucun réseau")
    p.add_argument("--offline", action="store_true", help="Notices présélectionnées uniquement")
    p.add_argument("--no-discovery", action="store_true", help="Pas de recherche Europe PMC")
    p.add_argument("--no-download", action="store_true", help="Notices uniquement, y compris pour les résultats API")
    p.add_argument("--topic", action="append", default=[], help="Limiter à un thème, répétable")
    p.add_argument("--query", action="append", default=[], help="Requête Europe PMC supplémentaire, répétable")
    p.add_argument("--per-query", type=int, default=12, help="Résultats maximum par requête (1-100)")
    p.add_argument("--max-articles", type=int, default=18, help="Nombre maximal de tentatives de texte intégral OA")
    p.add_argument("--max-mb", type=int, default=50, help="Taille maximale de chaque document")
    p.add_argument("--delay", type=float, default=1.5, help="Délai minimum entre requêtes du même hôte (>=1)")
    return p


def main(argv=None):
    p = parser()
    args = p.parse_args(argv)
    if not 1 <= args.per_query <= 100 or not 0 <= args.max_articles <= 200 or not 1 <= args.max_mb <= 200 or not 1 <= args.delay <= 60:
        p.error("Limites invalides; voir --help.")
    cat = json.loads(args.catalog.read_text(encoding="utf-8"))
    if cat.get("schema_version") != 1:
        p.error("Version de catalogue non prise en charge")
    seeds, queries = cat["sources"], cat["discovery"]
    seed_ids = [s["id"] for s in seeds]
    if len(seed_ids) != len(set(seed_ids)):
        p.error("Identifiants de catalogue dupliqués")
    all_topics = sorted({t for s in seeds for t in s["topics"]} | {q["topic"] for q in queries})
    if args.list:
        for s in seeds:
            print(f"{s['id']:<38} {'PDF' if s.get('download') else 'NOTICE':<7} {s['title']}")
        print("\nThèmes:", ", ".join(all_topics))
        return 0
    if set(args.ids) - set(seed_ids):
        p.error("ID inconnu : " + ", ".join(sorted(set(args.ids) - set(seed_ids))))
    if set(args.topic) - set(all_topics):
        p.error("Thème inconnu : " + ", ".join(sorted(set(args.topic) - set(all_topics))))
    seeds = [s for s in seeds if (not args.ids or s["id"] in args.ids)
             and (not args.topic or set(args.topic) & set(s["topics"]))]
    queries = [q for q in queries if not args.topic or q["topic"] in args.topic]
    # Selecting specific IDs means exact curated selection, unless custom queries are requested.
    if args.ids:
        queries = []
    queries += [{"topic": "custom", "query": x} for x in args.query]
    if args.offline or args.no_discovery:
        queries = []
    hosts = {"www.ebi.ac.uk", "link.springer.com", "download.springer.com", "rd.springer.com",
             "iris.who.int", "www.who.int", "cdn.who.int",
             "www.healthcareexcellence.ca", "healthcareexcellence.ca", "cms.cmq.org",
             "www.has-sante.fr", "www.legisquebec.gouv.qc.ca", "legisquebec.gouv.qc.ca"}
    # Additional curated domains are a deliberate configuration decision, not discovered from remote pages.
    for s in seeds:
        if s.get("download"):
            h = urllib.parse.urlsplit(s["download"]).hostname
            if h:
                hosts.add(h)
    client = Client(hosts, args.delay)
    dest = args.dest.resolve()
    # Prevent ordinary accidental Git staging of locally acquired documents.
    dest.mkdir(parents=True, exist_ok=True)
    if not (dest / ".gitignore").exists():
        atomic(dest / ".gitignore", b"# Local research corpus; rights review required.\n*\n!.gitignore\n")
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    run = dest / "runs" / run_id
    records, index, errors, query_receipts = {}, {}, [], []
    for s in seeds:
        merge_record(records, index, {**s, "selection": "curated-candidate", "metadata_source": "local-catalog"})
    queries = queries if not args.offline else []
    for q in queries:
        print(f"[RECHERCHE] {q['topic']}: {q['query']}", flush=True)
        try:
            results, count, response_url = query_api(client, q["query"], args.per_query)
            for r in results[:args.per_query]:
                item = discovery_record(r, q["topic"], q["query"])
                if item:
                    merge_record(records, index, item)
            query_receipts.append({**q, "hit_count": count, "returned": len(results), "endpoint": response_url, "status": "ok"})
        except Exception as e:
            msg = f"{type(e).__name__}: {e}"
            query_receipts.append({**q, "status": "error", "error": msg})
            errors.append({"stage": "discovery", "topic": q["topic"], "error": msg})
            print(f"[ERREUR] {msg}", file=sys.stderr)
    article_attempts = 0
    for item in records.values():
        item["status"] = "metadata-only"
        if args.offline or args.no_download:
            continue
        url, kind = item.get("download"), "pdf"
        if not url and item.get("open_access") and item.get("pmcid") and article_attempts < args.max_articles:
            url, kind = API + "/" + item["pmcid"] + "/fullTextXML", "xml"
            article_attempts += 1
        if not url:
            continue
        print(f"[DOCUMENT] {item['id']}", flush=True)
        try:
            doc = acquire(client, dest, item, url, kind, args.max_mb * 1024 * 1024)
            item["document"] = doc
            item["status"] = doc["status"]
            print(f"  {doc['status']} · {doc['bytes']} octets")
        except Exception as e:
            item["status"] = "error"
            item["error"] = f"{type(e).__name__}: {e}"
            errors.append({"stage": "download", "id": item["id"], "error": item["error"]})
            print(f"[ERREUR] {item['error']}", file=sys.stderr)
    receipt = {
        "schema_version": 1, "collector_version": VERSION, "run_id": run_id, "created_at": utc(),
        "catalog_sha256": hashlib.sha256(args.catalog.read_bytes()).hexdigest(),
        "parameters": {"ids": args.ids, "topics": args.topic, "offline": args.offline,
                       "no_discovery": args.no_discovery, "no_download": args.no_download,
                       "per_query": args.per_query, "max_articles": args.max_articles, "max_mb": args.max_mb},
        "admission": "all-candidates-review-required", "queries": query_receipts,
        "counts": dict(Counter(i["status"] for i in records.values())),
        "records": list(records.values()), "errors": errors,
    }
    exports(run, receipt)
    json_file(dest / "latest.json", {"run": run.relative_to(dest).as_posix(), "counts": receipt["counts"], "errors": len(errors)})
    print(f"\nIndex : {run / 'INDEX.md'}\nNotices : {len(records)} | Erreurs : {len(errors)} | {receipt['counts']}")
    return int(bool(errors))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nCollecte interrompue. Les objets terminés sont conservés; aucun index de fin de collecte n'est publié.", file=sys.stderr)
        sys.exit(130)
