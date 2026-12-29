# Tutorial: clean up who you follow

This takes you from the export to your first batch. The pages in `docs` have more detail.

> **Warning:** use this at your own risk. We do not condone automated unfollowing, and you are responsible for your own account. Read the [full warning](README.md#warning-use-this-at-your-own-risk) first.

## Step 0: Get the tool

1. Install Python 3 from [python.org](https://www.python.org/downloads/). Many Mac and Linux computers already have it. To check, open a terminal and run `python3 --version`, or `py --version` on Windows.
2. Open the [project page](https://github.com/mzf11125/instagram-unfollow-helper), press **Code**, then **Download ZIP**.
3. Unzip the file.
4. Open a terminal in the unzipped folder, where you can see `compare.py`:
   - **Windows:** open the folder in File Explorer, type `powershell` in the address bar and press Enter.
   - **Mac:** open Terminal, type `cd ` with a space after it, drag the folder into the window and press Enter.
   - **Linux:** right click inside the folder and choose the option to open a terminal.

You do not need to install anything else.

## Step 1: Export your data

1. In Instagram, open **Settings**, **Accounts Center**, **Your information and permissions**, **Export your information**.
2. Press **Create export**, choose your account, then **Export to device**.
3. Under **Customize information**, keep only **Followers and following**.
4. Set **Date range** to **All time** and **Format** to **JSON**.
5. Press **Start export** and wait for the message from Instagram.
6. Download the zip file.

More detail: [docs/1-export.md](docs/1-export.md)

## Step 2: Prepare the folder

In the terminal from Step 0, run the commands for your computer.

Mac and Linux:

```sh
mkdir -p data
mv ~/Downloads/instagram-*.zip data/
cp keep.example.txt keep.txt
```

Windows (PowerShell):

```powershell
mkdir data
Move-Item $HOME\Downloads\instagram-*.zip data\
Copy-Item keep.example.txt keep.txt
```

If the zip has a different name, move it into the `data` folder yourself.

Open `keep.txt`, remove the example names and write one username on each line for everyone who must stay.

## Step 3: Make the lists

Replace `your-export.zip` with the name of your zip.

Mac and Linux:

```sh
python3 -I compare.py data/your-export.zip --keep keep.txt --out out.html --batches
```

Windows (PowerShell):

```powershell
py -I compare.py data\your-export.zip --keep keep.txt --out out.html --batches
```

The tool prints your follower and following counts. Compare them with your profile. If they are very different, make a new export with **All time**.

## Step 4: Open the page

Open `out-batches.html` in the browser where you are logged in to Instagram. You will see three lists:

1. **Pages and brands:** start here, because it is the easiest list.
2. **Could be a person:** look at each profile before you decide.
3. **Check first:** people and topics you probably care about.

### Use it on your phone

1. Send `out-batches.html` to yourself, for example through your own cloud storage. Do not share it, because it lists other people's usernames.
2. Save the file on your phone, then open it in a browser. A preview inside a chat or file app may not run the buttons.
3. Test it first: mark one account, close the page and open it again. If the mark is gone, your phone does not keep progress for this file. Press **Copy progress** before you close the page, or use a computer.
4. **Open profile** may open the Instagram app. Go back to the browser when you finish with the account.

Progress on your phone and your computer is separate. Use **Copy progress** and **Paste progress** to move it.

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
