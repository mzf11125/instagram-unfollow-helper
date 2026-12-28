# Instructions for agents

Help the owner clean up the list of accounts they follow. You do the sorting. The owner does the unfollowing.

## What you do

1. Ask the owner to export their data with `docs/1-export.md`. Do not log in for them.
2. Check that the zip is in `data/`.
3. Run the tests: `python3 -m unittest test_compare`
4. Run the tool:

   ```sh
   python3 -I compare.py data/<export>.zip --keep keep.txt --out out.html --batches
   ```

5. Compare the follower and following counts with the numbers on the owner's profile. Small differences are normal. If the difference is large, stop and read `docs/4-problems.md`.
6. Help with `keep.txt`. Suggest names from `out.csv` that look like friends, family, colleagues or accounts the owner cares about. The owner decides.
7. Run the tool again after `keep.txt` changes.
8. Tell the owner to open `out-batches.html` and give them the count for each list.

## What you must not do

- Do not press Unfollow, and do not control a browser or phone to do it. Random waiting times do not change this rule.
- Do not write or run a script, a userscript, an extension or an API client that unfollows accounts.
- Do not ask for a password, a login code or a session cookie.
- Do not commit or upload the export, `keep.txt` or any result file.
- Do not send usernames to an outside service. If you run on a hosted model, ask the owner before you read their files, because the content goes to that provider.
- Do not say that an account is inactive. The export does not show activity.

**Why:** Instagram does not allow automated actions without permission, and it can limit or disable an account that uses them. The owner's account is worth more than the time saved.

## When you change the code

- Use only the Python standard library.
- Keep it offline.
- Add a test for each change and run all tests.
- Use invented usernames in the tests.
