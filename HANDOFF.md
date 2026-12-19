# Handoff: entrant account actions still required

The build rules for this session say: **do not push, deploy, publish, sign up for services or send anything anywhere**. Everything judge-facing was built, tested and committed locally inside this directory. The following external actions need the entrant's accounts and sign-off.

## What is ready locally

- Fresh local git repository initialized in this directory (no prior work reused). See `git log` for the local commit history.
- `README.md` one-command path: `python3 server.py`, `python3 -m bingate.report`, `python3 validate.py` (13/13 pass, 0 network socket attempts).
- `screenshots/01-basket-comparison.png`, `02-pla-abstain.png`, `03-question-resolution.png`, `04-budget-change.png`, `05-gate-off.png` (plus optional extras in `screenshots/extra/`).
- `demo/bingate-demo.mp4` (~2.8 minutes / 172.5 s, real local UI with locally generated narration).
- `DESCRIPTION.md` project write-up ready to paste into Devpost.
- `DEMO_SCRIPT.md` storyboard.

## External actions (not performed by the agent)

1. **Create fresh public GitHub repository** (e.g. `bingate`) under the entrant's account, push this local repository, and confirm a logged-out browser can open the repository and README.
2. **Confirm the repository already contains no secrets**: checked locally; only Python/JSON/JS/CSS/Markdown/PNG/MP4 files, no `.env`, tokens or private dependencies.
3. **Open Devpost draft / submission** for Arbiter Hacks V1 (`https://arbiter-hacks-v1.devpost.com/`) before 21 Dec 2026 05:00 UTC:
   - Repository URL: _to be added after step 1_
   - Written description: paste `DESCRIPTION.md`
   - Screenshots: upload `screenshots/01`–`05`
   - Demo video: upload `demo/bingate-demo.mp4` (2–3 min; or upload to a video host and link)
   - Themes/tags where offered: Beginner Friendly, Machine Learning/AI, Open Ended
4. **Read the official Devpost submission form rules at submission time** and confirm the fields match these artifacts (official rules page was unreadable during planning).
5. After publishing, record the public repository URL and Devpost submission URL here and mark F6 in `FEATURES.json` if the entrant wants the tracking file updated.

## Sign-off checklist

- [ ] Public repository created and linked here: ______________________
- [ ] Logged-out browser opens repository, README and video
- [ ] Devpost draft/submission completed with repo, description, screenshots, video, themes
- [ ] Submission confirmed before 2026-12-21T05:00:00Z
