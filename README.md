# Instagram Unfollow Helper

This tool finds the accounts you follow that do not follow you back. It works offline from the official Instagram export. It needs only Python 3.

It sorts the accounts and gives you a page to work through. **You press Unfollow yourself.** The tool does not log in to Instagram, open pages for you or unfollow anyone.

## Warning: use this at your own risk

- **We do not condone automated unfollowing.** Do not use this tool with bots, scripts, browser extensions or AI agents that press Unfollow for you. Instagram does not allow it.
- **You are responsible for your own account.** Instagram can limit, lock or disable an account, even when you unfollow by hand. We cannot restore it, and we accept no responsibility for any loss.
- **Go slowly.** When you unfollow by hand, look at each profile and leave about 30 to 60 seconds between accounts. Start with 10 accounts and then take a break.
- **Stop at the first warning.** If Instagram shows "Try again later" or any other message, stop for at least one or two days.
- **A slow pace is not a guarantee.** Instagram does not publish its exact limits, and they can change.

This project is not connected to, approved by or supported by Instagram or Meta.

## Quick start

New here? Follow [TUTORIAL.md](TUTORIAL.md) from start to finish.

1. Export your data. See [docs/1-export.md](docs/1-export.md).
2. Put the zip file in a folder named `data`.
3. Copy the example keep list, then write one username on each line for everyone who must stay:

   ```sh
   cp keep.example.txt keep.txt
   ```

4. Make the lists (Windows commands are in the [tutorial](TUTORIAL.md)):

   ```sh
   python3 -I compare.py data/your-export.zip --keep keep.txt --out out.html --batches
   ```

5. Open `out-batches.html` in your browser and follow [docs/3-unfollow.md](docs/3-unfollow.md).

## Files

| File | What it is |
|---|---|
| `TUTORIAL.md` | The whole process on one page |
| `AGENTS.md` | Instructions for an AI agent that helps you |
| `docs/1-export.md` | How to get your data from Instagram |
| `docs/2-sort.md` | How to make and check the lists |
| `docs/3-unfollow.md` | How to unfollow by hand in small batches |
| `docs/4-problems.md` | Common problems and fixes |
| `compare.py` | The sorting tool |
| `test_compare.py` | Tests, run with `python3 -m unittest test_compare` |

## Privacy

Your export contains other people's usernames. Git ignores the `data` folder, the keep list and all results, so they stay on your computer. Do not commit them, even to a private repository.

## Licence

[MIT](LICENSE). You can use, change and share it, and it comes without any warranty.
