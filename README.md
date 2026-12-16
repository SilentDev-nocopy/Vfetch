# VideoFetch

VideoFetch is a Linux command-line video downloader built with Python and [yt-dlp](https://github.com/yt-dlp/yt-dlp).

It is designed for Arch Linux-based systems (and works on other Linux distros too), with a simple workflow:

- configure cookies once,
- run `vfetch <video_url>`.

## Features

- Simple CLI interface (no TUI)
- One-command install via `install.sh` (symlink to `~/.local/bin/vfetch`)
- Browser cookie extraction via yt-dlp (`cookiesfrombrowser`) (no custom cookie decryption)
- Manual `cookies.txt` (Netscape format) import
- Secure local config storage in `~/.config/videofetch/`
- Real-time terminal progress (percent, speed, ETA, size)
- Configurable download directory and format/resolution options
- Optional subtitle and thumbnail embedding
- Download history with clear/reset commands
- Clear, user-friendly error messages for common yt-dlp failures

## Requirements

- Python 3.11+
- Linux (Arch Linux recommended)
- `ffmpeg` (recommended/required for merging formats and embedding)

### Arch Linux dependencies

```bash
sudo pacman -S python python-pip ffmpeg
```

## Installation

From the project directory:

```bash
./install.sh
```

What it does:
- creates `.venv` (if missing) and installs Python dependencies from `requirements.txt`
- creates a symlink: `~/.local/bin/vfetch -> <repo>/vfetch`
- warns if `~/.local/bin` is not on your `PATH`

After install:

```bash
vfetch --help
vfetch "https://www.youtube.com/watch?v=..."
```

If `~/.local/bin` is not on your `PATH`, add this to your shell config:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

### Manual (without install.sh)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m videofetch --help
```

## Usage

Show help:

```bash
vfetch --help
```

### 1) Configure authentication (once)

List detected browsers/profiles:

```bash
vfetch auth browsers
```

Use browser cookies (recommended):

```bash
vfetch auth setup-browser --browser brave --profile Default
```

Or import a Netscape `cookies.txt` file:

```bash
vfetch auth import-cookies /path/to/cookies.txt
```

Check auth status:

```bash
vfetch auth show
```

Clear auth:

```bash
vfetch auth clear
```

### 2) Download a video

```bash
vfetch download "https://www.youtube.com/watch?v=..."
```

Shorthand (URL as the first argument) also works:

```bash
vfetch "https://www.youtube.com/watch?v=..."
```

### 3) Settings

Show current settings:

```bash
vfetch config show
```

Update settings:

```bash
vfetch config set --download-dir ~/Videos/VideoFetch --format mp4 --max-resolution 1080
vfetch config set --embed-subtitles --embed-thumbnail
vfetch config set --no-download-playlist
```

### 4) History

Show recent downloads:

```bash
vfetch history --limit 20
```

Clear history:

```bash
vfetch history --clear
```

### 5) Cookie help

```bash
vfetch help-cookies
```

## Cookie setup notes

- Recommended: browser cookie extraction via yt-dlp (`cookiesfrombrowser`).
- Manual fallback: export cookies with a browser extension like **Get cookies.txt LOCALLY** in **Netscape cookies.txt** format, then import.
- If a download fails due to expired/invalid cookies, refresh login in the browser or import a fresh `cookies.txt`.

## Security notes

- Cookies can grant access to your accounts. **Never share your `cookies.txt` file** or upload it anywhere.
- VideoFetch stores config/cookies locally under `~/.config/videofetch/`.
- Sensitive files are created with restrictive permissions (`0600` where possible).
- Cookie contents are not printed by the app.

## Configuration & data locations

```text
~/.config/videofetch/
├── config.toml      # settings + auth selection (no cookie contents)
├── cookies.txt      # only when manual import is used
└── history.json     # download history (no cookies)
```

Default download directory:

```text
~/Videos/VideoFetch/
```

## Troubleshooting

### "Authentication failed / cookies may be expired"
- Re-open the site in your browser and confirm you are logged in.
- Refresh cookies by watching a page/video in that browser profile.
- Re-run `vfetch auth setup-browser ...` with the correct profile.
- If browser extraction fails, import a fresh `cookies.txt`.

### "FFmpeg is required..."
Install FFmpeg:

```bash
sudo pacman -S ffmpeg
```

### Browser cookie extraction issues
- Close the browser before retrying (cookie DB may be locked).
- Make sure you selected the correct profile.
- Use manual `cookies.txt` import as a fallback.

## Development

### Project structure

```text
vfetch/                  # launcher script (symlink target)
install.sh               # installs ~/.local/bin/vfetch symlink
videofetch/
├── main.py
├── config/
│   └── settings.py
└── core/
    ├── authentication.py
    ├── browser_detection.py
    ├── config_manager.py
    ├── cookie_manager.py
    ├── downloader.py
    └── history.py
```

### Run tests

```bash
python -m unittest discover -s tests -v
```

## Notes

- VideoFetch uses the yt-dlp **Python API** (not shell command construction).
- Authentication is optional, but some videos/sites require valid cookies.
- If an authenticated download fails, VideoFetch reports the error and does **not** silently retry without authentication.
