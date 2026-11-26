# PWDs and Queue-nior Citizens

Local Flask clinic management prototype, version 4.

## Run Version 4 (Windows / VS Code)

Extract into a NEW folder and stop old servers with Ctrl+C. Double-click `START_V4.bat` or open the extracted `QueueNior_V4` folder in VS Code and run:

```bash
python -m pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5054 (not port 5000). The header says Version 4. This archive contains a populated `data/clinic_data.json` with all 15 sample patients. It does not need a manual CSV import. If you copy over an old empty database, the Patient Records and Dashboard pages offer a Load 15 Sample Patients button. That import skips duplicates. On first launch with no database file, the app also imports the sample CSV automatically unless `QUEUE_NIOR_DEMO=0` is set. Visit and claim histories are initially empty because the CSV contains no activity. Serve a patient in the queue to generate a visit log.

### Preserve existing records

Back up your old `data/clinic_data.json` before copying it into the new version. Never overwrite a real database with the included demonstration database. The app reads the copy you supply. To start a new empty prototype, move the included demo database elsewhere and set `QUEUE_NIOR_DEMO=0` before launch.

### Custom logo

Place `logo.png` inside `static/`. JPG, JPEG and WebP are supported too, with PNG taking precedence. The default `logo.svg` remains as a fallback. Refresh the browser after replacing the logo. The sidebar and browser tab use the selected logo.

## Interface

- The top-left sidebar control hides or restores navigation. Desktop preference is remembered in the browser. On small screens the sidebar opens as a drawer.
- Global Find Patient accepts names or IDs. Patient Records supports category filtering, ordering and a Cards/List view switch.
- Click a patient's card or name to view their profile. Overview contains personal details. Visit History shows queue service logs. Benefits shows claims and pending requests. Home Visits shows current scheduled or conflicting requests, not completed visit records.
- Queue, benefit and home-visit request forms support name filtering and retain the selected unique patient ID behind the scenes.

## Internal rules and DSA

Queue: staff records observed condition; the software assigns priority and ties follow arrival order. This is not a clinical triage tool. Benefits: base weight 1, plus 1 for dual category, plus 1 for first-time recipients of an item. Dynamic programming maximizes these sample weights within budget. Costs, eligibility and allocation rules are illustrative and need clinic approval. Existing pending request weights are recalculated when loaded.

Search: ID lookup uses linear search for up to 8 records and binary search above that; names support prefix lookup and linear fragment matching. Sorting uses bubble sort for up to 8 records and merge sort for larger lists. These thresholds are heuristics, not performance guarantees. Home visits use earliest-finish greedy scheduling for a single day/team. Linked list stores visit history, heap manages queue, stack supports undo during the running session. Offline algorithm comparisons remain available with `python analysis.py`; no analysis page is exposed.

## Testing

Run `python -m pytest -q`. Three backend tests passed, including the actual packaged database, persistence, and duplicate-safe import. All eight templates rendered in Jinja. Chromium tests using inline-rendered templates and the actual stylesheet and JS verified 15 cards/list rows, sidebar hide/show on desktop and mobile, main content expansion, profile tabs, and queue name selection. The preview profile contains test activity created in memory only. Flask was not installed in the build environment, so the two Flask integration tests were skipped; run those locally after installing requirements. The preview did not test live Flask routing or browser localStorage persistence across reloads.

## Limitations

Local classroom prototype only. No authentication, access controls, full audit trail or production health-data protections. Do not use actual patient data. JSON storage is intended for single-process use. A queue service log records the staff action, not a medical diagnosis or completed consultation. Home visit requests are current records, not a completed visit history.
