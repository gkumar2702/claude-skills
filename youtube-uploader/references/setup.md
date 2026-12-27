# First-time setup

The user does these steps; Claude explains them. Claude must not enter passwords, accept terms or create keys.

## Requirements

- macOS or Linux, and Python 3.9 or later (`python3 --version`)
- `ffprobe`, which comes with ffmpeg (`ffprobe -version`)

## Channel

1. If the Google account has no YouTube channel, create one: https://www.youtube.com/create_channel
2. Verify a phone number: https://www.youtube.com/verify. YouTube requires it for videos over 15 minutes and for custom thumbnails.

## Google key

Each user needs their own key. Never share it or use someone else's.

1. Create a project: https://console.cloud.google.com/projectcreate
2. Enable the YouTube Data API v3 in it: https://console.cloud.google.com/apis/library/youtube.googleapis.com
3. Fill in the consent screen with the audience "External": https://console.cloud.google.com/auth/overview
4. Add the account that owns the channel as a test user: https://console.cloud.google.com/auth/audience. The project can belong to a different Google account.
5. Create a client of type "Desktop app" and download its JSON file: https://console.cloud.google.com/auth/clients
6. Put the file in place, with the exact name of the downloaded file:

```bash
mkdir -p ~/.config/youtube-uploader/projects
chmod 700 ~/.config/youtube-uploader
mv ~/Downloads/client_secret_XXXX.json ~/.config/youtube-uploader/client.json
chmod 600 ~/.config/youtube-uploader/client.json
```

## Sign in

```bash
python3 ~/.claude/skills/youtube-uploader/scripts/youtube_upload.py login
```

The browser opens. Choose the account and channel. Google warns that the app isn't verified, because it is the user's own project. The command prints the channel name; check that it is the right one.

- **"Access blocked", error 403 access_denied:** the account is not a test user yet (step 4).
- While the Google project is in test mode, the sign-in ends after 7 days. Run `login` again.
- To sign out, run `logout`. It withdraws the access at Google and deletes the saved sign-in. The access can also be removed at https://myaccount.google.com/permissions.

## Ask before every change (recommended)

The skill tells Claude to get approval first, but that is an instruction, not a technical block. These rules in `~/.claude/settings.json` make Claude Code ask each time and keep the keys closed:

```json
{
  "permissions": {
    "ask": ["Bash(*youtube_upload.py* --yes*)"],
    "deny": [
      "Read(~/.config/youtube-uploader/client.json)",
      "Read(~/.config/youtube-uploader/token.json)"
    ]
  }
}
```

Bash rules compare the text of a command, so they prevent mistakes but are not a security boundary.

## Limits

- **API quota:** a new Google project has 100 uploads and 10,000 units per day (https://developers.google.com/youtube/v3/determine_quota_cost). Subtitles and thumbnail take about 500 units per video, `publish` about 100, `verify` about 50.
- **Channel:** YouTube has its own daily upload limit per channel, often lower than the API quota.
- **Links in descriptions** are clickable only after the channel has advanced features: https://support.google.com/youtube/answer/9890437
