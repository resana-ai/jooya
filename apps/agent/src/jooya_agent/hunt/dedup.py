import hashlib
import re
from typing import Any, Dict, List, Optional

from jooya_api.models.blocked_employer import normalize_employer_name


def normalize_title(title: str) -> str:
    """Normalize job title for clustering (lowercasing, punctuation removal)."""
    if not title:
        return ""
    text = title.strip().lower()
    text = text.replace("ي", "ی").replace("ك", "ک").replace("ة", "ه").replace("ۀ", "ه")
    text = text.replace("\u200c", " ")
    text = re.sub(r"[،,;؛.\-_/\\()\[\]{}'\"`«»!؟?]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def compute_cluster_key(
    company_name: str,
    title: str,
    city: Optional[str] = None,
) -> str:
    """
    Generate deterministic cluster key to detect duplicate job postings
    syndicated across multiple job boards or platforms.
    Formula: SHA256(normalize(company) + '|' + normalize(title) + '|' + normalize(city))
    """
    norm_comp = normalize_employer_name(company_name)
    norm_title = normalize_title(title)
    norm_city = (city.strip().lower() if city else "any")

    raw_signature = f"{norm_comp}|{norm_title}|{norm_city}"
    digest = hashlib.sha256(raw_signature.encode("utf-8")).hexdigest()[:16]
    return f"clk_{digest}"


def deduplicate_postings(postings: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Deduplicate a list of job postings using the cluster key.
    If multiple postings share a cluster key, the one with the most complete description is kept.
    """
    clusters: Dict[str, Dict[str, Any]] = {}

    for p in postings:
        c_key = p.get("cluster_key") or compute_cluster_key(
            company_name=p.get("company_name", ""),
            title=p.get("title", ""),
            city=p.get("city"),
        )
        p["cluster_key"] = c_key

        if c_key not in clusters:
            clusters[c_key] = p
        else:
            # Keep whichever posting has longer description / details
            existing_desc = len(clusters[c_key].get("description", ""))
            curr_desc = len(p.get("description", ""))
            if curr_desc > existing_desc:
                clusters[c_key] = p

    return list(clusters.values())
