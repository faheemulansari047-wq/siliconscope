# SiliconScope – Free Edition

A no-paid-API starter project for a semiconductor and component-engineering news dashboard.

## What is free
- Frontend: static HTML, CSS and JavaScript.
- Hosting: GitHub Pages.
- Hourly collector: GitHub Actions.
- Storage: `data/news.json` committed to this repository.
- Collector dependencies: Python standard library only.
- News discovery: publicly accessible Google News RSS search feeds.

## Important limitations
1. RSS/search discovery is not a manufacturer-confirmed PCN/EOL database.
2. A result found by a manufacturer-domain search is still marked `unverified`.
3. Always open the original notice and verify affected ordering codes, revision, dates, replacement MPNs and applicability.
4. RSS feeds may omit PDFs, gated notices, regional announcements or pages not indexed by search.
5. GitHub scheduled workflows are best-effort and can be delayed. The dashboard reloads its JSON every five minutes while open; it does not create phone push notifications.
6. Public GitHub repositories and GitHub Pages make the news database publicly accessible. Do not put confidential BOMs, credentials, customer data or private component lists here.

## Setup in GitHub Codespaces

1. Create a new GitHub repository named `siliconscope` (Public is the simplest free option for unlimited public Pages hosting; understand that the content is public).
2. Open the repository in Codespaces.
3. Upload/extract this project so `index.html`, `scripts/`, `data/`, and `.github/` are at the repository root.
4. Commit and push all files to the default branch.
5. In GitHub, open **Settings → Pages**. Under **Build and deployment**, select **Deploy from a branch**, choose your default branch and `/ (root)`, then Save.
6. Open **Actions** and enable workflows if GitHub asks.
7. Select **Update semiconductor news → Run workflow** to perform the first collection.
8. Wait for the workflow to finish, then refresh the Pages URL: `https://YOUR-USERNAME.github.io/siliconscope/`.

## Hourly schedule
The workflow runs at minute 7 of every hour (UTC). GitHub may delay scheduled workflows during busy periods. Manual runs are available from Actions.

## Change the search topics
Edit `QUERIES` in `scripts/collect_news.py`. Each entry is:
`("search phrase", "category", "source_type")`

Supported categories: `lifecycle`, `pcn`, `launch`, `supply`, `compliance`, `counterfeit`.
Supported source types: `manufacturer`, `industry`.

The `manufacturer` value means the search is targeted at a manufacturer domain. It does **not** mean the result has been independently authenticated. The frontend deliberately labels these as manufacturer-domain results, not confirmed notices.

## Update frequency and free-tier considerations
One small workflow run per hour is generally lightweight. GitHub Actions quotas and terms can change, and private repositories have usage limits. A public repository avoids the standard hosted-runner minute charge, but all repository contents are public. Check GitHub's current terms for your account before relying on it for production.

## Next engineering improvements
- Add direct RSS feeds published by manufacturers where available.
- Parse PCN/EOL PDF attachments and extract affected MPN tables.
- Add manufacturer-specific notice validation and replacement-MPN mapping.
- Add alert delivery (email/Telegram) only after reviewing the relevant provider's free-tier limits.
