"""
Job URL Parser with Allowlist Domain Validation & ToS Compliance — T065 [US6]

Evaluates external job posting URLs:
  1. Validates URL against approved portal/ATS allowlist (SSRF-safe).
  2. Enforces platform Terms of Service (ToS) compliance.
  3. Extracts job posting title, employer, requirements, location, and apply channel within 15 seconds.

Enforces FR-027: Evaluate external job URLs within 15 seconds (p95).
"""

from __future__ import annotations

import asyncio
import html as html_entities
import ipaddress
import re
import urllib.parse
from dataclasses import dataclass
from typing import Optional, Set, Tuple

import httpx
from jooya_api.models.blocked_employer import UNKNOWN_EMPLOYER
from jooya_chat.forwarding.extractor import KNOWN_TECH_KEYWORDS, ParsedJobPosting
from py_common.logging import get_logger

logger = get_logger("jooya_agent.hunt.url_parser")

# Pre-approved Iranian and global hiring domains
ALLOWLISTED_DOMAINS: Set[str] = {
    "jobinja.ir",
    "jobvision.ir",
    "karboom.net",
    "quera.org",
    "quera.ir",
    "linkedin.com",
    "resana.ai",
    "resana.ir",
    "digikala.com",
    "snapp.ir",
    "snapp.cab",
    "divar.ir",
    "cafebazaar.ir",
    "tapsi.ir",
    "github.com",
}

# What job boards call themselves in og:site_name: the board, not the employer.
PORTAL_NAMES = {
    "jobinja", "جابینجا", "jobvision", "جاب ویژن", "جاب‌ویژن", "karboom", "کاربوم",
    "quera", "کوئرا", "linkedin", "لینکدین", "github", "resana", "رسانا",
}

MAX_REDIRECTS = 3
MAX_PAGE_BYTES = 2_000_000

# Sites whose terms forbid automated reading: Jooya never fetches them, the person pastes the text.
RESTRICTED_TOS_DOMAINS: Set[str] = {
    "linkedin.com",
}


@dataclass
class UrlValidationResult:
    """Result of domain allowlist and security validation."""
    is_valid: bool
    domain: str = ""
    error_reason: Optional[str] = None
    tos_restricted: bool = False
    requires_assisted_apply: bool = False
    unreachable: bool = False  # the address is fine, but its site did not answer


class JobUrlParser:
    """
    Validates and extracts job information from allowlisted URLs.
    """

    def __init__(
        self,
        timeout_seconds: float = 8.0,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ):
        self.timeout_seconds = timeout_seconds
        self._transport = transport

    @classmethod
    def validate_url(cls, url: str) -> UrlValidationResult:
        """
        Validate URL against domain allowlist and SSRF guards.
        - Must have http or https scheme.
        - Must have a valid hostname.
        - Must not be a private, loopback, or reserved IP address (``_resolves_publicly`` checks
          what a name resolves to before it is fetched).
        - Must belong to ALLOWLISTED_DOMAINS or a valid subdomain of an allowlisted domain.
        """
        if not url or not isinstance(url, str):
            return UrlValidationResult(is_valid=False, error_reason="URL is empty or invalid.")

        try:
            parsed = urllib.parse.urlparse(url.strip())
        except Exception:
            return UrlValidationResult(is_valid=False, error_reason="Malformed URL syntax.")

        if parsed.scheme.lower() not in {"http", "https"}:
            return UrlValidationResult(is_valid=False, error_reason="Only HTTP and HTTPS URLs are supported.")

        hostname = parsed.hostname
        if not hostname:
            return UrlValidationResult(is_valid=False, error_reason="Missing hostname in URL.")

        hostname = hostname.lower()

        # SSRF Guard: reject raw IP addresses in private/loopback ranges
        try:
            ip = ipaddress.ip_address(hostname)
            if ip.is_private or ip.is_loopback or ip.is_reserved or ip.is_link_local:
                return UrlValidationResult(
                    is_valid=False,
                    domain=hostname,
                    error_reason="Access to private or local network addresses is strictly prohibited.",
                )
        except ValueError:
            # Hostname is a domain name, not a raw IP address
            pass

        # Reject localhost explicitly
        if hostname in {"localhost", "localhost.localdomain"}:
            return UrlValidationResult(
                is_valid=False,
                domain=hostname,
                error_reason="Access to local loopback is prohibited.",
            )

        # Allowlist matching: check exact domain or valid subdomain
        matched_domain = None
        for allowed in ALLOWLISTED_DOMAINS:
            if hostname == allowed or hostname.endswith(f".{allowed}"):
                matched_domain = allowed
                break

        if not matched_domain:
            return UrlValidationResult(
                is_valid=False,
                domain=hostname,
                error_reason=f"Domain '{hostname}' is not in the approved job portal allowlist.",
            )

        tos_restricted = matched_domain in RESTRICTED_TOS_DOMAINS

        return UrlValidationResult(
            is_valid=True,
            domain=matched_domain,
            tos_restricted=tos_restricted,
            requires_assisted_apply=tos_restricted,
        )

    async def parse_url(
        self,
        url: str,
        html_content: Optional[str] = None,
    ) -> Tuple[Optional[ParsedJobPosting], UrlValidationResult]:
        """
        Validate URL and extract job details.
        ``html_content`` is a page the caller already has. Otherwise the page is fetched (<= 8s in
        all). When it cannot be read there is no posting, only the reason.
        """
        val_res = self.validate_url(url)
        if not val_res.is_valid:
            logger.warning("URL validation failed", domain=val_res.domain, reason=val_res.error_reason)
            return None, val_res

        if html_content is None:
            if val_res.tos_restricted:
                return None, UrlValidationResult(
                    is_valid=False,
                    domain=val_res.domain,
                    error_reason=f"{val_res.domain} does not allow automated reading. "
                    "Paste the text of the posting instead.",
                    tos_restricted=True,
                    requires_assisted_apply=True,
                )
            try:
                async with asyncio.timeout(self.timeout_seconds):
                    html_content, failure = await self._fetch(url.strip())
            except (httpx.HTTPError, TimeoutError, OSError) as exc:
                logger.warning(
                    "External job page unreachable", domain=val_res.domain, error=type(exc).__name__
                )
                html_content, failure = None, UrlValidationResult(
                    is_valid=False,
                    domain=val_res.domain,
                    error_reason=f"{val_res.domain} did not answer. Try again later.",
                    unreachable=True,
                )
            if html_content is None:
                return None, failure or val_res

        posting = self._extract_from_html(html_content, url.strip(), val_res.domain)
        if posting is None:
            return None, UrlValidationResult(
                is_valid=False,
                domain=val_res.domain,
                error_reason="No job posting could be read from this page. Paste its text instead.",
            )
        return posting, val_res

    async def _fetch(self, url: str) -> Tuple[Optional[str], Optional[UrlValidationResult]]:
        """Follow redirects by hand, so that every hop passes the allowlist and the address check."""
        headers = {"User-Agent": "Jooya-Agent/1.0 (Job Opportunity Evaluator; +https://jooya.resana.ai)"}
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds, follow_redirects=False, transport=self._transport
        ) as client:
            for _ in range(MAX_REDIRECTS + 1):
                hop = self.validate_url(url)
                if not hop.is_valid or hop.tos_restricted:
                    return None, UrlValidationResult(
                        is_valid=False,
                        domain=hop.domain,
                        error_reason=hop.error_reason or "The page redirects to a site Jooya may not read.",
                    )
                if not await self._resolves_publicly(httpx.URL(url).host):
                    return None, UrlValidationResult(
                        is_valid=False,
                        domain=hop.domain,
                        error_reason="Access to private or local network addresses is strictly prohibited.",
                    )
                async with client.stream("GET", url, headers=headers) as resp:
                    if resp.is_redirect:
                        url = str(resp.url.join(resp.headers["location"]))
                        continue
                    if resp.status_code != 200:
                        return None, UrlValidationResult(
                            is_valid=False,
                            domain=hop.domain,
                            error_reason=f"External portal returned HTTP {resp.status_code}.",
                            unreachable=resp.status_code >= 500,
                        )
                    body = bytearray()
                    async for chunk in resp.aiter_bytes():
                        body += chunk
                        if len(body) > MAX_PAGE_BYTES:
                            break
                    encoding = resp.charset_encoding or "utf-8"
                    try:
                        return bytes(body).decode(encoding, errors="replace"), None
                    except LookupError:
                        return bytes(body).decode("utf-8", errors="replace"), None
        return None, UrlValidationResult(is_valid=False, error_reason="Too many redirects.")

    async def _resolves_publicly(self, host: str) -> bool:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None)
        return bool(infos) and all(ipaddress.ip_address(info[4][0]).is_global for info in infos)

    def _extract_from_html(self, html: str, url: str, domain: str) -> Optional[ParsedJobPosting]:
        """Extract structured fields from HTML content. ``None`` when the page names no job."""
        title = ""
        company = ""
        description = ""

        # 1. OpenGraph meta tags
        og_title_m = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', html, re.I)
        if not og_title_m:
            og_title_m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:title["\']', html, re.I)
        if og_title_m:
            title = og_title_m.group(1).strip()

        og_desc_m = re.search(r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\']([^"\']+)["\']', html, re.I)
        if not og_desc_m:
            og_desc_m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:description["\']', html, re.I)
        if og_desc_m:
            description = og_desc_m.group(1).strip()

        og_site_m = re.search(r'<meta[^>]+property=["\']og:site_name["\'][^>]+content=["\']([^"\']+)["\']', html, re.I)
        if og_site_m and og_site_m.group(1).strip().lower() not in PORTAL_NAMES:
            company = og_site_m.group(1).strip()

        # 2. HTML <title> tag fallback
        if not title:
            title_tag_m = re.search(r'<title[^>]*>([^<]+)</title>', html, re.I)
            if title_tag_m:
                raw_title = title_tag_m.group(1).strip()
                # Frequently titles are "Job Title | Company Name" or "Job Title - Portal"
                parts = re.split(r"\s+[-–—•|]\s+|\|", raw_title)
                title = parts[0].strip()
                if len(parts) > 1 and not company:
                    company = parts[1].strip()

        # Clean title & company
        if " - " in title and not company:
            parts = title.split(" - ")
            title = parts[0].strip()
            company = parts[1].strip()

        title, company, description = (
            html_entities.unescape(text).strip() for text in (title, company, description)
        )
        if not title:
            return None
        if not company:
            company = UNKNOWN_EMPLOYER

        # 3. Requirements extraction from description & text
        body = re.sub(r"<(script|style)\b.*?</\1\s*>", " ", html, flags=re.I | re.S)
        full_text = f"{title} {description} {re.sub(r'<[^>]+>', ' ', body)}"
        requirements: Set[str] = set()
        for kw in KNOWN_TECH_KEYWORDS:
            if re.search(r"(?<![A-Za-z0-9_])" + re.escape(kw) + r"(?![A-Za-z0-9_])", full_text, re.I):
                requirements.add(kw)

        # 4. Location and remote type
        remote_type = "any"
        if any(w in full_text.lower() for w in ["دورکاری", "remote"]):
            remote_type = "remote"
        elif any(w in full_text.lower() for w in ["هیبرید", "hybrid"]):
            remote_type = "hybrid"
        elif any(w in full_text.lower() for w in ["حضوری", "on-site"]):
            remote_type = "on_site"

        city = "تهران" if "تهران" in full_text else None

        return ParsedJobPosting(
            title=title,
            company_name=company,
            requirements=sorted(list(requirements)),
            contacts=[url],
            salary_amount=None,
            salary_currency="IRR",
            city=city,
            remote_type=remote_type,
            raw_text=description or title,
            source=f"url_import:{domain}",
            channel_source=domain,
            description=description,
        )
