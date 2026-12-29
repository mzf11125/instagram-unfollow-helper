# 2. Make and check the lists

```sh
python3 -I compare.py data/your-export.zip --keep keep.txt --out out.html --batches
```

On Windows, write `py` in place of `python3` and `data\your-export.zip` in place of `data/your-export.zip`.

| Option | Meaning |
|---|---|
| `--keep keep.txt` | Puts the usernames in this file in **Check first** |
| `--out out.html` | Where to save the results |
| `--batches` | Also makes `out-batches.html`, the page for small batches |
| `--force` | Skips the check for an export that looks incomplete. Use it only if you are sure that you chose All time |

## Results

| File | Use |
|---|---|
| `out-batches.html` | The page you work with |
| `out.html` | The full list on one page |
| `out.csv` | The same list for a spreadsheet |

## The three lists

| List | What is in it |
|---|---|
| **Pages and brands** | Names that look like shops, media or companies. Start here. |
| **Could be a person** | All other names |
| **Check first** | Your keep list, your close friends and names with words you care about |

The tool only looks at names, so it makes mistakes. Always look before you unfollow. It also leaves out accounts you unfollowed recently and private accounts that have not accepted your request.

## Change the words

`CHECK_FIRST_WORDS`, `TOPIC_WORDS` and `PAGE_WORDS` are near the top of `compare.py`. Edit them, run the tests, then run the tool again.
