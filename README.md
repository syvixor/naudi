## 🗡️ Naudi

A command-line tool that converts image folders (e.g. manga or comic chapters) into `.cbz` files.

> Simple. Fast. Automatic.

### 🪐 Features

- Full-screen TUI with path input and live progress.
- Converts `.jpg`, `.jpeg`, `.png` → `.webp`
- Renames images sequentially (`001.webp`, `002.webp`, …)
- Creates a `.cbz` archive per folder
- Optional grayscale conversion

### 🧩 Requirements

- Python `3.11` or higher
- [uv](https://docs.astral.sh/uv/)

Dependencies are automatically installed with `uv`:

- `pillow`
- `prompt_toolkit`
- `questionary`
- `tqdm`

### 🚀 Installation

Install with uv:

```bash
uv tool install naudi
```

Or install from a local clone:

```bash
git clone https://github.com/syvixor/naudi.git
cd naudi
uv sync
uv run naudi
```

### ✨ Usage

Once installed, run:

```bash
naudi
```

You’ll enter the full-screen TUI and select a directory containing subfolders of images. Each subfolder is converted into a `.cbz` archive.

You can also run the module directly:

```bash
python -m src
```

### ⌨️ TUI Controls

| Key | Action |
|-----|--------|
| `←` / `→` or `h` / `l` | Choose Yes or No |
| `Enter` | Confirm / accept input / confirm Continue |
| `Backspace` | Delete a character from input |
| `Esc` | Go back / cancel |
| `Ctrl+C` / `Ctrl+Q` | Quit |

After completion, choose **Yes** to continue from the directory input or **No** to exit.

### 🖊️ Notes

- Each subfolder becomes one `.cbz` file.
- Original folders are deleted after conversion.
- `.cbz` files are saved in the same parent directory.
- Backups are kept in `.temp` inside the selected directory during CBZ conversion.

### 📜 License

This project is available under the [GPL-3.0 License](LICENSE).
