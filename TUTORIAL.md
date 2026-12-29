# Tutorial: clean up who you follow

This takes you from the export to your first batch. The pages in `docs` have more detail.

> **Warning:** use this at your own risk. We do not condone automated unfollowing, and you are responsible for your own account. Read the [full warning](README.md#warning-use-this-at-your-own-risk) first.

## Step 1: Export your data

1. In Instagram, open **Settings**, **Accounts Center**, **Your information and permissions**, **Export your information**.
2. Press **Create export**, choose your account, then **Export to device**.
3. Under **Customize information**, keep only **Followers and following**.
4. Set **Date range** to **All time** and **Format** to **JSON**.
5. Press **Start export** and wait for the message from Instagram.
6. Download the zip file.

More detail: [docs/1-export.md](docs/1-export.md)

## Step 2: Prepare the folder

Open a terminal in this folder:

```sh
mkdir -p data
mv ~/Downloads/instagram-*.zip data/
cp keep.example.txt keep.txt
```

Open `keep.txt`, remove the example names and write one username on each line for everyone who must stay.

## Step 3: Make the lists

Replace the file name with the name of your zip:

```sh
python3 -I compare.py data/your-export.zip --keep keep.txt --out out.html --batches
```

The tool prints your follower and following counts. Compare them with your profile. If they are very different, make a new export with **All time**.

## Step 4: Open the page

Open `out-batches.html` in the browser where you are logged in to Instagram. You will see three lists:

1. **Pages and brands:** start here, because it is the easiest list.
2. **Could be a person:** look at each profile before you decide.
3. **Check first:** people and topics you probably care about.

## Step 5: Unfollow a small batch

For each account:

1. Press **Open profile**.
2. To unfollow, press **Following**, then **Unfollow** on Instagram. Go back to the page and press **Done**.
3. To keep the account, press **Keep**.
4. If you are not sure, press **Skip**.

Start with 10 accounts and leave about 30 to 60 seconds between them. If Instagram shows **Try again later**, stop for at least one or two days.

## Step 6: Save your progress

Open **Save or move progress**, press **Copy progress** and save the text in a file named `progress.txt`. You can paste it later on the same page or in another browser.

## Step 7: Finish

Delete the zip file and the results when you no longer need them. They contain other people's usernames.

## Use an agent

Open this folder in your agent and write:

> Read AGENTS.md, then help me make the lists from the export in the data folder. Suggest accounts for keep.txt, and tell me when the page is ready.

The agent prepares everything. You press Unfollow yourself, because automated unfollowing can get your account limited or disabled.
