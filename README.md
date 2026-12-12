# tcgcompanion-site

Public hosting for the TCGPartner browser extension's privacy policy. The extension was
named TCGCompanion until 1 November 2026; this repository and its URL keep the old name
on purpose, because the published privacy-policy link depends on them.

TCGPartner is an independent extension and is not affiliated with, endorsed by, or
sponsored by TCGplayer.

**Live URL:** https://flexxu1.github.io/tcgcompanion-site/privacy-policy.html

This repository is public **on purpose** and contains exactly one page. The extension's
source lives in a separate private repository; nothing here exposes it.

Why a separate repo rather than GitHub Pages on the code repo: Pages only serves from
public repositories on the free plan, and the code repo is private. Pointing Pages at the
code repo's `docs/` would also publish the internal shippability audit and release notes.

The page is deliberately self-contained — no external stylesheet, font or script. A privacy
policy that loads third-party assets is making a request on the reader's behalf, which is
the opposite of what this one claims about the product.

Source of truth is `site/privacy-policy.html` in the extension repo. Copy it here; do not
edit this copy directly, or the two will drift and the Chrome Web Store treats any
discrepancy between the policy and actual behaviour as a violation.

## Compliance notes

Notes moved here from a comment in the page (originally written 2026-08-19).

- The page lives in `site/` of the extension repo, not `docs/`, so Pages publishes only this page; `docs/` holds internal release notes and the shippability audit. `site/` is outside `package-release.mjs` includeRoots, so it is not shipped inside the extension.
- Sections tied to published requirements: Limited Use disclosure (Chrome Web Store Program Policies; on the homepage or one click away); effective date (CalOPPA, Cal. Bus. & Prof. Code 22575(b)(4)); notice of changes (22575(b)(3)); Do Not Track response (22575(b)(5), A.B. 370); categories and third parties (22575(b)(1)); children under 13 (COPPA, 15 U.S.C. 6501-6506); retention, security, access and deletion (Chrome Web Store user-data guidance, which asks for them even when storage is local).
- International users (GDPR / UK GDPR, 2026-09-12): the store is worldwide and those laws have no size threshold, so the page states the true position. With Daily prices and Card names off the developer processes nothing. Those two features (2026-11-25, same service, same basis) are on by default since 0.8.0, and the developer's own service then processes IP addresses and product numbers; controller, processor, purpose, basis, transfers and retention are stated. The same section covers US state laws in one sentence.
- The housekeeping list was re-verified on 2026-09-12 against the observed storage shape (`artifacts/e2e-workflow/storage-fields.json` in the extension repo) and the code: the retired 0.3.0 refresh cursor was removed; the repair report, legacy list goals and the session-only dashboard tab id were added.
- Deliberately not claimed: no CCPA/CPRA rights apparatus and no SHIELD Act statement. CCPA thresholds (25M USD revenue, 100k consumers, 50% of revenue from selling data) are not met by a free extension from a sole developer, and NY GBL 899-bb applies to owning or licensing "private information" of a NY resident, which the developer never receives. Asserting compliance programs that do not exist is an FTC Act Section 5 deception risk.
- New York has no comprehensive consumer privacy statute in force: the NY Privacy Act (A00974, 2025-26) died in committee, and the NY Health Information Privacy Act was vetoed 2025-12-19 (health data, which this does not touch).
