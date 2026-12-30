import re
import sys
import time
import shutil
import zipfile
import threading
import questionary
from tqdm import tqdm
from pathlib import Path
from PIL import Image
from prompt_toolkit import Application
from prompt_toolkit.application.current import get_app
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.keys import Keys
from prompt_toolkit.layout import FormattedTextControl, Layout, Window
from prompt_toolkit.styles import Style

try:
    from . import __version__
except ImportError:
    __version__ = "0.1.0"

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")

# ════════════════════════════════════════════════════════════════════════
#                                 Helpers
# ════════════════════════════════════════════════════════════════════════

def natural_sort_key(s):
    return [
        int(text) if text.isdigit() else text.lower()
        for text in re.split(r"(\d+)", s)
    ]


# ════════════════════════════════════════════════════════════════════════
#                                  Backup
# ════════════════════════════════════════════════════════════════════════

def backup_folder(folder, temp_root):
    backup_path = temp_root / folder.name

    if backup_path.exists():
        shutil.rmtree(backup_path)

    shutil.copytree(folder, backup_path)


# ════════════════════════════════════════════════════════════════════════
#                             Image Conversion
# ════════════════════════════════════════════════════════════════════════

def convert_image(path, grayscale=False):
    webp = path.with_suffix(".webp")

    with Image.open(path) as img:
        if grayscale:
            img = img.convert("L")
        else:
            img = img.convert("RGB")

        img.save(webp, "WEBP", quality=100)

    if path != webp:
        path.unlink()


# ════════════════════════════════════════════════════════════════════════
#                               File Rename
# ════════════════════════════════════════════════════════════════════════

def rename_images(folder):
    images = sorted(folder.glob("*.webp"), key=lambda f: natural_sort_key(f.name))

    temp_files = []

    for i, img in enumerate(images):
        temp = folder / f"__tmp_{i:05d}.webp"
        img.rename(temp)
        temp_files.append(temp)

    for i, img in enumerate(temp_files, start=1):
        img.rename(folder / f"{i:03d}.webp")


# ════════════════════════════════════════════════════════════════════════
#                              CBZ Create
# ════════════════════════════════════════════════════════════════════════

def create_cbz(folder):
    cbz_path = folder.parent / f"{folder.name}.cbz"

    with zipfile.ZipFile(cbz_path, "w", zipfile.ZIP_DEFLATED) as cbz:
        for img in sorted(folder.glob("*.webp"), key=lambda f: natural_sort_key(f.name)):
            cbz.write(img, arcname=img.name)

    return cbz_path


# ════════════════════════════════════════════════════════════════════════
#                             CBZ Processing
# ════════════════════════════════════════════════════════════════════════

def process_cbz_folders(root_dir, grayscale, progress_callback=None):
    temp_root = root_dir / ".temp"
    temp_root.mkdir(exist_ok=True)

    subdirs = [
        d
        for d in root_dir.iterdir()
        if d.is_dir() and d.name != ".temp"
    ]

    if not subdirs:
        if progress_callback is None:
            print("✗ No subdirectories found.")
            return 0
        raise RuntimeError("No subdirectories found.")

    folder_total = len(subdirs)
    created = 0
    if progress_callback is not None:
        progress_callback("start", 0, folder_total, "")

    for folder_idx, subdir in enumerate(subdirs, 1):
        backup_folder(subdir, temp_root)

        image_files = [
            f
            for f in subdir.iterdir()
            if f.suffix.lower() in IMAGE_EXTENSIONS
        ]

        if not image_files:
            if progress_callback is None:
                print(f"✗ No images found in {subdir.name}")
            else:
                progress_callback(
                    "warning", folder_idx, folder_total,
                    f"No images found in {subdir.name}"
                )
            continue

        if progress_callback is None:
            print(f"✦ Processing: {subdir.name}")

            with tqdm(
                total=len(image_files),
                desc=subdir.name,
                unit="Image",
                bar_format="{l_bar}{bar} {n_fmt}/{total_fmt} {unit}",
            ) as pbar:

                for img in image_files:

                    try:
                        if img.suffix.lower() != ".webp" or grayscale:
                            convert_image(img, grayscale)

                    except Exception as e:
                        print(f"✗ {img.name}: {e}")

                    pbar.update(1)
        else:
            progress_callback("folder", folder_idx, folder_total, subdir.name)
            total_images = len(image_files)
            for img_idx, img in enumerate(image_files, 1):
                try:
                    if img.suffix.lower() != ".webp" or grayscale:
                        convert_image(img, grayscale)
                except Exception as e:
                    progress_callback(
                        "warning", img_idx, total_images,
                        f"{img.name}: {e}"
                    )
                progress_callback("image", img_idx, total_images, subdir.name)

        webps = list(subdir.glob("*.webp"))

        if len(webps) != len(image_files):
            if progress_callback is None:
                print(f"✗ Skipping {subdir.name}: conversion incomplete.")
            else:
                progress_callback(
                    "warning", folder_idx, folder_total,
                    f"Skipping {subdir.name}: conversion incomplete."
                )
            continue

        rename_images(subdir)
        create_cbz(subdir)

        shutil.rmtree(subdir)
        created += 1

        if progress_callback is None:
            print(f"✔ {subdir.name}")

    if progress_callback is None:
        print("\n✔ Job's Done")
    else:
        progress_callback("done", folder_total, folder_total, str(root_dir))
    return created


# ════════════════════════════════════════════════════════════════════════
#                              TUI Styling
# ════════════════════════════════════════════════════════════════════════

TUI_STYLE = Style.from_dict({
    "title": "bold #7dd3fc",
    "separator": "#4b5563",
    "heading": "bold #a5b4fc",
    "option": "#d1d5db",
    "selected": "bold reverse #ffffff",
    "muted": "#9ca3af",
    "value": "#e5e7eb",
    "label": "bold #e5e7eb",
    "input": "bold #facc15",
    "input-border": "#6b7280",
    "hint": "#9ca3af",
    "success": "bold #4ade80",
    "warning": "bold #fbbf24",
    "error": "bold #f87171",
    "progress": "#38bdf8",
})


def _truncate(text, width):
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    if width == 1:
        return "…"
    return text[:width - 1] + "…"


def run_legacy():
    answer = questionary.path("Directory:").ask()
    if not answer:
        return

    root_dir = Path(answer.strip('"'))

    if not root_dir.exists() or not root_dir.is_dir():
        print("✗ Invalid Directory!")
        return

    grayscale = questionary.confirm(
        "Do you want to grayscale images?"
    ).ask()

    process_cbz_folders(root_dir, grayscale)


def run_tui():
    state = {
        "stage": "directory",
        "path_input": "",
        "grayscale_index": 0,
        "root_dir": None,
        "form_error": "",
        "error": "",
        "progress_stage": "",
        "progress_current": 0,
        "progress_total": 0,
        "progress_label": "",
        "folder_index": 0,
        "folder_total": 0,
        "warnings": [],
        "saved_path": "",
        "done_message": "",
        "created_count": 0,
        "continue_choice": 0,
    }
    spinner_frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]

    def get_terminal_size():
        try:
            size = get_app().output.get_size()
            return max(20, size.columns - 1), max(12, size.rows)
        except Exception:
            size = shutil.get_terminal_size((80, 24))
            return max(20, size.columns - 1), max(12, size.lines)

    def reset_all(event=None):
        state.update({
            "stage": "directory",
            "path_input": "",
            "grayscale_index": 0,
            "root_dir": None,
            "form_error": "",
            "error": "",
            "progress_stage": "",
            "progress_current": 0,
            "progress_total": 0,
            "progress_label": "",
            "folder_index": 0,
            "folder_total": 0,
            "warnings": [],
            "saved_path": "",
            "done_message": "",
            "created_count": 0,
            "continue_choice": 0,
        })
        if event is not None:
            event.app.invalidate()

    def active_input_key():
        if state["stage"] == "directory":
            return "path_input"
        return None

    def render():
        content_width, _ = get_terminal_size()
        stage = state["stage"]
        out = []

        def add_parts(parts, max_width=None):
            remaining = content_width if max_width is None else max_width
            for style, text in parts:
                if remaining <= 0:
                    break
                text = _truncate(text, remaining)
                if text:
                    out.append((style, text))
                    remaining -= len(text)
            out.append(("", "\n"))

        def add_line(style, text=""):
            add_parts([(style, text)])

        def add_input_box(value):
            display = (value + "█") if value else "█"
            add_parts([
                ("class:label", "  "),
                ("class:input-border", "["),
                ("class:input", display),
                ("class:input-border", "]"),
            ])

        add_line("class:title", f" ✦ Naudi v{__version__}")
        add_line("class:separator", "─" * content_width)
        add_parts([
            ("class:label", " Tool: "),
            ("class:value", "CBZ Creator"),
        ])
        add_line("class:separator", "─" * content_width)

        if stage == "directory":
            add_line("class:heading", " Directory:")
            add_input_box(state["path_input"])
            add_line("class:hint", "  Type or paste a folder path, then press Enter.")
            if state["form_error"]:
                add_parts([
                    ("class:label", " Status: "),
                    ("class:error", f"✗ {state['form_error']}"),
                ])

        elif stage == "grayscale":
            add_line("class:heading", " Do you want to grayscale images?")
            yes_selected = state["grayscale_index"] == 0
            no_selected = state["grayscale_index"] == 1
            add_parts([
                ("class:label", "  "),
                ("class:selected" if yes_selected else "class:option", " Yes "),
                ("", "   "),
                ("class:selected" if no_selected else "class:option", " No "),
            ])
            add_line("")
            add_line("class:hint", " Yes converts images to black & white before saving as .webp.")
            add_line("class:hint", " No keeps images in color (default in the legacy prompt is Yes).")

        elif stage == "working":
            frame = spinner_frames[int(time.monotonic() * 10) % len(spinner_frames)]
            progress_stage = state["progress_stage"]

            if progress_stage in ("image", "folder") and state["progress_total"] > 0:
                total = state["progress_total"]
                current = state["progress_current"]
                percent = min(100, int(current * 100 / total))
                label = state["progress_label"]
                if progress_stage == "folder":
                    status_text = (
                        f"{frame} Processing folder [{current}/{total}]: {label}"
                    )
                else:
                    folder_prefix = ""
                    if state["folder_total"] > 0:
                        folder_prefix = f"[{state['folder_index']}/{state['folder_total']}] "
                    status_text = (
                        f"{frame} {folder_prefix}Processing {label} — image {current}/{total}..."
                    )
                add_parts([
                    ("class:label", " Status: "),
                    ("class:progress", status_text),
                ])
                bar_width = max(10, min(40, content_width - 16))
                filled = int(bar_width * current / total)
                bar = "█" * filled + "░" * (bar_width - filled)
                add_parts([
                    ("", " "),
                    ("class:progress", bar),
                    ("class:value", f" {percent}%"),
                ])
            else:
                add_parts([
                    ("class:label", " Status: "),
                    ("class:progress", f"{frame} Preparing folders..."),
                ])
                add_line("")

            if state["warnings"]:
                add_line("class:warning", f" ⚠ {state['warnings'][-1]}")

        elif stage == "done":
            add_parts([
                ("class:label", " Status: "),
                ("class:success", f"✓ {state['done_message']}"),
            ])
            add_parts([
                ("class:label", " Created: "),
                ("class:value", f"{state['created_count']} archive(s)"),
            ])
            add_parts([
                ("class:label", " Output:  "),
                ("class:value", state["saved_path"] or "(unknown)"),
            ])
            if state["warnings"]:
                add_parts([
                    ("class:label", " Warnings:"),
                    ("class:warning", f" {len(state['warnings'])}"),
                ])
            yes_selected = state["continue_choice"] == 0
            add_parts([
                ("class:label", " Continue?  "),
                ("class:selected" if yes_selected else "class:option", " Yes "),
                ("", "   "),
                ("class:selected" if not yes_selected else "class:option", " No "),
            ])

        else:
            add_parts([
                ("class:label", " Status: "),
                ("class:error", "✗ Error"),
            ])
            add_line("class:error", f"  {state['error'] or 'Unknown error'}")
            add_line("class:hint", " Press Enter or Esc to return to directory input.")

        add_line("class:separator", "─" * content_width)
        if stage == "directory":
            footer = " Type/paste path · Backspace delete · Enter confirm · Esc/Ctrl+C quit"
        elif stage == "grayscale":
            footer = " ←/→ or h/l choose Yes/No · Enter confirm · Esc back · Ctrl+C quit"
        elif stage == "working":
            footer = " Working... · Ctrl+C quit"
        elif stage == "done":
            footer = " ←/→ or h/l choose Yes/No · Enter confirm · Esc exit"
        else:
            footer = " Enter/Esc return to directory input · Ctrl+C quit"
        add_line("class:hint", footer)
        return out

    kb = KeyBindings()

    def set_choice_index(value):
        if state["stage"] == "grayscale":
            state["grayscale_index"] = value
        elif state["stage"] == "done":
            state["continue_choice"] = value

    def start_cbz_worker(event):
        root_dir = state["root_dir"]
        grayscale = state["grayscale_index"] == 0
        state["stage"] = "working"
        state["progress_stage"] = "start"
        state["progress_current"] = 0
        state["progress_total"] = 0
        state["progress_label"] = ""
        state["folder_index"] = 0
        state["folder_total"] = 0
        state["warnings"] = []
        state["saved_path"] = ""
        state["done_message"] = ""
        state["created_count"] = 0
        state["error"] = ""
        state["form_error"] = ""
        event.app.invalidate()

        def on_progress(progress_stage, current, total, label=""):
            if progress_stage == "warning":
                state["warnings"].append(label)
                app.invalidate()
                return
            if progress_stage == "folder":
                state["folder_index"] = current
                state["folder_total"] = total
            state["progress_stage"] = progress_stage
            state["progress_current"] = current
            state["progress_total"] = total
            if label:
                state["progress_label"] = label
            app.invalidate()

        def worker():
            try:
                created = process_cbz_folders(
                    root_dir, grayscale, progress_callback=on_progress
                )
                state["created_count"] = created
                state["saved_path"] = str(root_dir)
                state["done_message"] = "Job's Done"
                state["stage"] = "done"
                state["continue_choice"] = 0
            except Exception as e:
                state["error"] = str(e)
                state["stage"] = "error"
            finally:
                app.invalidate()

        threading.Thread(target=worker, daemon=True).start()

    @kb.add("up")
    def _(event):
        stage = state["stage"]
        if stage == "grayscale":
            set_choice_index((state["grayscale_index"] - 1) % 2)
            event.app.invalidate()
        elif stage == "done":
            set_choice_index((state["continue_choice"] - 1) % 2)
            event.app.invalidate()

    @kb.add("down")
    def _(event):
        stage = state["stage"]
        if stage == "grayscale":
            set_choice_index((state["grayscale_index"] + 1) % 2)
            event.app.invalidate()
        elif stage == "done":
            set_choice_index((state["continue_choice"] + 1) % 2)
            event.app.invalidate()

    @kb.add("left")
    def _(event):
        if state["stage"] in ("grayscale", "done"):
            if state["stage"] == "grayscale":
                set_choice_index((state["grayscale_index"] - 1) % 2)
            else:
                set_choice_index((state["continue_choice"] - 1) % 2)
            event.app.invalidate()

    @kb.add("right")
    def _(event):
        if state["stage"] in ("grayscale", "done"):
            if state["stage"] == "grayscale":
                set_choice_index((state["grayscale_index"] + 1) % 2)
            else:
                set_choice_index((state["continue_choice"] + 1) % 2)
            event.app.invalidate()

    @kb.add("backspace")
    def _(event):
        field = active_input_key()
        if field is not None:
            state[field] = state[field][:-1]
            state["form_error"] = ""
            event.app.invalidate()

    @kb.add("enter")
    def _(event):
        stage = state["stage"]
        if stage == "directory":
            raw = state["path_input"].strip().strip('"')
            root_dir = Path(raw) if raw else None
            if root_dir is None or not root_dir.exists() or not root_dir.is_dir():
                state["form_error"] = "Invalid Directory!"
                event.app.invalidate()
                return
            state["path_input"] = raw
            state["root_dir"] = root_dir
            state["form_error"] = ""
            state["grayscale_index"] = 0
            state["stage"] = "grayscale"
            event.app.invalidate()
        elif stage == "grayscale":
            start_cbz_worker(event)
        elif stage == "done":
            if state["continue_choice"] == 0:
                reset_all(event)
            else:
                event.app.exit(result=state)
        elif stage == "error":
            reset_all(event)

    @kb.add("escape")
    def _(event):
        stage = state["stage"]
        if stage == "directory":
            event.app.exit(result=state)
        elif stage == "grayscale":
            state["stage"] = "directory"
            state["form_error"] = ""
            event.app.invalidate()
        elif stage == "done":
            event.app.exit(result=state)
        elif stage == "error":
            reset_all(event)

    @kb.add("c-c")
    @kb.add("c-q")
    def _(event):
        event.app.exit(result=state)

    @kb.add(Keys.Any)
    def _(event):
        stage = state["stage"]
        data = event.data
        if not data:
            return

        field = active_input_key()
        if field is not None:
            if data.isprintable():
                state[field] += data
                state["form_error"] = ""
                event.app.invalidate()
            return

        if stage == "grayscale":
            if data in ("h", "k"):
                set_choice_index(0)
                event.app.invalidate()
            elif data in ("l", "j"):
                set_choice_index(1)
                event.app.invalidate()
        elif stage == "done":
            if data in ("h", "k"):
                set_choice_index(0)
                event.app.invalidate()
            elif data in ("l", "j"):
                set_choice_index(1)
                event.app.invalidate()

    app = Application(
        layout=Layout(Window(
            content=FormattedTextControl(render),
            always_hide_cursor=True,
        )),
        key_bindings=kb,
        style=TUI_STYLE,
        full_screen=True,
        mouse_support=False,
        refresh_interval=0.2,
    )
    return app.run()


# ════════════════════════════════════════════════════════════════════════
#                                  Main
# ════════════════════════════════════════════════════════════════════════

def main():
    if sys.stdin.isatty() and sys.stdout.isatty():
        run_tui()
        print("✦ Goodbye!")
        return
    run_legacy()


if __name__ == "__main__":
    main()
