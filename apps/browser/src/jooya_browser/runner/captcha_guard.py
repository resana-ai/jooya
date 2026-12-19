"""
CAPTCHA & Login Wall Guard with Assisted Apply Routing — T086 [US9]

Enforces FR-038:
  "System MUST detect CAPTCHAs and third-party login walls, converting tasks
   immediately to Assisted Apply and strictly refusing CAPTCHA bypass attempts."

Detects bot challenges (reCAPTCHA, Cloudflare Turnstile, hCaptcha, Persian visual challenges)
and third-party OAuth/SSO login barriers.
Strictly refuses to bypass anti-bot mechanisms, immediately converting the task
into a candidate-facing Assisted Apply package.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional

from py_common.logging import get_logger

logger = get_logger("jooya_browser.runner.captcha_guard")

# Signatures for known CAPTCHA challenges
CAPTCHA_SIGNATURES = {
    "Google reCAPTCHA": [
        r"g-recaptcha",
        r"recaptcha/api\.js",
        r"google\.com/recaptcha",
        r"grecaptcha",
    ],
    "Cloudflare Turnstile": [
        r"cf-turnstile",
        r"challenges\.cloudflare\.com",
        r"turnstile/v0/api\.js",
        r"cf_chl_prog",
    ],
    "hCaptcha": [
        r"h-captcha",
        r"hcaptcha\.com",
        r"js\.hcaptcha\.com",
    ],
    "Persian Textual CAPTCHA": [
        r"کد\s*امنیتی",
        r"کپچا",
        r"تصویر\s*امنیتی",
        r"حروف\s*تصویر",
        r"حروف\s*داخل\s*عکس",
    ],
}

# Signatures for third-party OAuth and proprietary login walls
LOGIN_WALL_SIGNATURES = {
    "LinkedIn Sign-In Wall": [
        r"linkedin\.com/(?:checkpoint|login|uas/login)",
        r"auth/linkedin",
        r"sign\s*in\s*to\s*apply",
        r"linkedin\s*login",
    ],
    "Google Sign-In Wall": [
        r"accounts\.google\.com/(?:o/oauth2|signin)",
        r"apis\.google\.com/js/platform\.js",
    ],
    "Enterprise SSO Wall": [
        r"okta\.com",
        r"auth0\.com",
        r"onelogin\.com",
        r"login\.microsoftonline\.com",
    ],
}


@dataclass
class ObstacleDetectionResult:
    """Result of inspecting page HTML or DOM for security barriers."""
    obstacle_detected: bool
    obstacle_type: str = "none"  # 'captcha', 'login_wall', 'none'
    obstacle_name: Optional[str] = None
    refusal_reason: Optional[str] = None
    route_to_assisted: bool = False
    instructions_fa: List[str] = field(default_factory=list)
    instructions_en: List[str] = field(default_factory=list)


class CaptchaGuard:
    """
    Guards browser automation against CAPTCHAs and mandatory authentication barriers.
    """

    @classmethod
    def inspect_page_content(
        cls,
        html_or_text: str,
        current_url: str = "",
    ) -> ObstacleDetectionResult:
        """
        Scan page HTML, text, and current URL for CAPTCHAs or login barriers.
        """
        combined = f"{html_or_text} {current_url}".lower()

        # 1. Scan for CAPTCHA challenges
        for name, patterns in CAPTCHA_SIGNATURES.items():
            for pat in patterns:
                if re.search(pat, combined, re.IGNORECASE):
                    logger.warning("CAPTCHA challenge detected", captcha=name, url=current_url)
                    return cls._build_captcha_conversion(name, current_url)

        # 2. Scan for mandatory third-party login walls
        for name, patterns in LOGIN_WALL_SIGNATURES.items():
            for pat in patterns:
                if re.search(pat, combined, re.IGNORECASE):
                    logger.warning("Login wall detected", wall=name, url=current_url)
                    return cls._build_login_wall_conversion(name, current_url)

        return ObstacleDetectionResult(obstacle_detected=False)

    @classmethod
    def _build_captcha_conversion(cls, captcha_name: str, url: str) -> ObstacleDetectionResult:
        """Convert CAPTCHA barrier to Assisted Apply package (FR-038)."""
        reason = (
            f"سایت کارفرما کد امنیتی ({captcha_name}) دارد. "
            f"جویا کد امنیتی را دور نمی‌زند و باید خودتان این درخواست را بفرستید."
        )

        instructions_fa = [
            f"۱. صفحهٔ استخدام کارفرما کد امنیتی ({captcha_name}) دارد.",
            f"۲. این صفحه را باز کنید: {url}",
            "۳. رزومه و مشخصات شما آماده است. فرم را خودتان پر کنید و بفرستید.",
            "جویا هیچ‌وقت کد امنیتی سایت‌ها را دور نمی‌زند.",
        ]

        instructions_en = [
            f"1. A bot challenge ({captcha_name}) was detected on the employer portal.",
            f"2. Open the application link directly: {url}",
            "3. Your verified facts and tailored résumé are ready to copy/attach manually.",
            "⚠️ Note: Jooya strictly refuses automated CAPTCHA bypass per platform safety policy.",
        ]

        return ObstacleDetectionResult(
            obstacle_detected=True,
            obstacle_type="captcha",
            obstacle_name=captcha_name,
            refusal_reason=reason,
            route_to_assisted=True,
            instructions_fa=instructions_fa,
            instructions_en=instructions_en,
        )

    @classmethod
    def _build_login_wall_conversion(cls, wall_name: str, url: str) -> ObstacleDetectionResult:
        """Convert Login Wall barrier to Assisted Apply package."""
        reason = (
            f"برای این فرم باید وارد حساب {wall_name} شوید. جویا رمز عبور شما را نمی‌خواهد، "
            f"پس این درخواست را خودتان بفرستید."
        )

        instructions_fa = [
            f"۱. این سایت فقط بعد از ورود ({wall_name}) فرم را نشان می‌دهد.",
            f"۲. در {url} وارد حساب خودتان شوید.",
            "۳. فایل رزومه‌تان را پیوست کنید و بفرستید.",
        ]

        instructions_en = [
            f"1. Employer portal requires an authenticated user session ({wall_name}).",
            f"2. Please log into your account directly at: {url}",
            "3. Attach your tailored résumé and submit the application.",
        ]

        return ObstacleDetectionResult(
            obstacle_detected=True,
            obstacle_type="login_wall",
            obstacle_name=wall_name,
            refusal_reason=reason,
            route_to_assisted=True,
            instructions_fa=instructions_fa,
            instructions_en=instructions_en,
        )
