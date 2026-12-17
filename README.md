# VideoFetch

VideoFetch is a simple Linux CLI video downloader built with Python and [yt-dlp](https://github.com/yt-dlp/yt-dlp).

Designed for Arch Linux (works on other Linux distros too).

## Quick start

```bash
./install.sh
vfetch setup
vfetch "https://www.youtube.com/watch?v=..."
```

That's it. After install, the `vfetch` command is available (symlinked to `~/.local/bin/vfetch`).

## Features

- Simple CLI (easy commands, URL shorthand)
- One-command install (`install.sh`) with symlink setup
- Cookie auth configured once, reused automatically
- Browser cookie extraction via yt-dlp (`cookiesfrombrowser`) — no custom decryption
- Manual `cookies.txt` (Netscape) import
- Real-time terminal progress (percent, size, speed, ETA)
- Download history
- Configurable format/resolution/download directory
- Clear error messages (including 403/auth hints)

## Requirements

- Python 3.11+
- Linux
- `ffmpeg` (recommended for merges/subtitles/thumbnails)

### Arch Linux

```bash
sudo pacman -S python python-pip ffmpeg
```

## Installation

```bash
./install.sh
```

What `install.sh` does:
- creates `.venv` (if missing) and installs Python deps
- makes the `vfetch` launcher executable
- symlinks `~/.local/bin/vfetch -> <repo>/vfetch`
- installs bash tab-completion (autofill) for `vfetch`
- warns if `~/.local/bin` is not in `PATH`

If needed, add to your shell config:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

## Commands (easy mode)

### Download

```bash
vfetch "https://www.youtube.com/watch?v=..."
```

Explicit form (same result):

```bash
vfetch download "https://www.youtube.com/watch?v=..."
```

Useful one-off options:

```bash
vfetch "https://..." -r 1080 -f mp4
vfetch "https://..." -o . --subs --thumbnail
```

### Setup authentication (once)

Interactive setup (recommended):

```bash
vfetch setup
```

Or directly:

```bash
vfetch auth browsers
vfetch auth browser brave Default
```

Import cookies file (Netscape `cookies.txt`):

```bash
vfetch auth import /path/to/cookies.txt
```

Check/clear auth:

```bash
vfetch auth
vfetch auth show
vfetch auth check "https://www.youtube.com/watch?v=..."
vfetch auth clear
```

### Status / config

```bash
vfetch status
vfetch config
vfetch config show
vfetch config path
vfetch config set --download-dir ~/Videos/VideoFetch --format mp4 --max-resolution 1080
```

### History

```bash
vfetch history
vfetch history -n 50
vfetch history --clear
```

### Help

```bash
vfetch --help
vfetch help
vfetch help cookies
```

## Cookie notes

- Best option: `vfetch setup` (uses browser cookies via yt-dlp).
- If browser extraction fails, close the browser and retry.
- Fallback: export cookies with **Get cookies.txt LOCALLY** (Netscape format), then `vfetch auth import ...`
- If a site starts failing later, cookies may be expired. Run `vfetch setup` again.

## Security

- Cookies can grant access to your accounts. **Never share `cookies.txt`** or upload it anywhere.
- Config/cookies are stored locally in `~/.config/videofetch/`
- Sensitive files are created with restrictive permissions (`0600` when possible)
- Cookie contents are not printed by the app

## Data locations

```text
~/.config/videofetch/
├── config.toml      # settings + auth selection (no cookie contents)
├── cookies.txt      # only when manual import is used
└── history.json     # download history (no cookies)
```

Default download directory:

```text
.  (the current folder where you run vfetch)
```

## Troubleshooting

### HTTP 403 / "Access was denied"
This is common on YouTube when yt-dlp is outdated or cookies are missing/expired.

```bash
./.venv/bin/pip install -U yt-dlp
vfetch setup
vfetch "https://..."
```

If needed, import a fresh `cookies.txt`:

```bash
vfetch auth import /path/to/cookies.txt
```

### FFmpeg missing
Install FFmpeg (needed for merges/subtitles/thumbnails):

```bash
sudo pacman -S ffmpeg
```

## Development

### Project structure

```text
vfetch                  # launcher script (symlink target)
install.sh              # installs ~/.local/bin/vfetch symlink
videofetch/
├── main.py             # CLI
├── config/
└── core/
```

### Run tests

```bash
python -m unittest discover -s tests -v
```

## Notes

- Uses the yt-dlp **Python API** (not shell command construction).
- On auth failures, VideoFetch reports the error and does **not** silently retry without authentication.
